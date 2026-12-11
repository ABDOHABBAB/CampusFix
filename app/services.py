from datetime import timedelta
from difflib import SequenceMatcher
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select

from app.models import Attachment, Feedback, Incident, Room, Setting, User, db, now
from app.patterns.factory_method import CREATORS, choice, number, required
from app.patterns.observer import MaintenanceEvent, Subject
from app.patterns.strategy import ACTIVE, PRIORITIES, PRIORITY_POLICIES, TERMINAL, RequestPrioritizer

ADMIN_TRANSITIONS = {
    "Submitted": ("Under Review", "Rejected"),
    "Under Review": ("Rejected",),
    "Reopened": ("Under Review", "Rejected"),
}


def setting(key, default):
    item = db.session.get(Setting, key)
    return item.value if item else default


def can_view(user, incident):
    if user.role == "admin":
        return True
    if user.role == "technician":
        return incident.technician_id == user.id
    return incident.reporter_id == user.id or any(item.reporter_id == user.id for item in incident.duplicates)


def image_attachment(upload, actor):
    if not upload or not upload.filename:
        return None
    raw = upload.stream.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        raise ValueError("Photographs must be 5 MB or smaller.")
    try:
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > 20_000_000:
                raise ValueError("Photographs must have at most 20 megapixels.")
            cleaned = ImageOps.exif_transpose(image).convert("RGB")
            cleaned.thumbnail((2000, 2000))
            output = BytesIO()
            cleaned.save(output, "JPEG", quality=85)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValueError("Upload a valid JPEG, PNG, or WebP photograph.") from None
    return Attachment(uploader_id=actor.id, image=output.getvalue())


class MaintenanceService:
    def __init__(self, publisher: Subject):
        self.publisher = publisher

    def event(self, incident, actor, name, previous, old_tech, note):
        self.publisher.notify_observers(
            MaintenanceEvent(incident, actor.id, name, previous, old_tech, note), db.session
        )

    def submit(self, actor, data, upload=None):
        self.authorize(actor.role == "reporter")
        category = choice(data, "category", "Category", CREATORS)
        room = db.session.get(Room, number(data, "room", "Room", 1, 2**31 - 1))
        if room is None:
            raise ValueError("Choose a campus location.")
        incident = CREATORS[category].create(data, room, actor)
        attachment = image_attachment(upload, actor)
        if attachment:
            incident.attachments.append(attachment)
        db.session.add(incident)
        db.session.flush()
        strategy = PRIORITY_POLICIES[setting("priority_policy", "Safety first")]
        incident.priority = RequestPrioritizer(strategy).recommend(incident)[0]
        self.event(incident, actor, "RequestSubmitted", None, None, "Maintenance report submitted.")
        return incident

    @staticmethod
    def authorize(allowed):
        if not allowed:
            raise PermissionError("You do not have permission to perform this action.")

    def eligible(self, incident, technician_id):
        user = db.session.get(User, technician_id)
        if (not user or user.role != "technician" or not user.profile or not user.profile.available
                or incident.category not in {item.category for item in user.profile.specialties}):
            raise ValueError("Choose an available technician with the required specialization.")
        return user

    def assign(self, incident, actor, technician_id, reassign=False):
        self.authorize(actor.role == "admin")
        allowed = ("Assigned",) if reassign else ("Under Review", "Reopened")
        if incident.status not in allowed or incident.accepted_at:
            raise ValueError("Assignments can change only before a technician accepts the job.")
        technician = self.eligible(incident, technician_id)
        previous, old_tech = incident.status, incident.technician_id
        if old_tech == technician.id and reassign:
            raise ValueError("Select a different technician.")
        incident.technician_id = technician.id
        incident.accepted_at = None
        incident.status = "Assigned"
        self.event(incident, actor, "RequestReassigned" if reassign else "RequestAssigned",
                   previous, old_tech, f"Assigned to {technician.name}.")

    def change_priority(self, incident, actor, priority):
        self.authorize(actor.role == "admin")
        if incident.status in TERMINAL or priority not in PRIORITIES or priority == incident.priority:
            raise ValueError("Select a different priority on an open request.")
        old = incident.priority
        incident.priority = priority
        self.event(incident, actor, "PriorityChanged", incident.status, incident.technician_id, f"Priority changed from {old} to {priority}.")

    def classify(self, incident, actor, data):
        self.authorize(actor.role == "admin")
        if incident.status not in ("Submitted", "Under Review", "Reopened"):
            raise ValueError("Classification can change only before assignment.")
        category = choice(data, "category", "Category", CREATORS)
        product = CREATORS[category].factory_method()
        details = product.validate(data)
        factors = product.incident_factors(details)
        old = incident.category
        incident.category = category
        incident.details.values = details
        incident.impact = factors.get("impact", 0)
        incident.unusable = factors.get("unusable", False)
        incident.safety = factors.get("safety", False)
        incident.urgency = factors.get("urgency", False) or incident.urgency
        incident.version += 1
        self.event(incident, actor, "ClassificationChanged", incident.status, incident.technician_id,
                   f"Classification verified from {old} to {category}.")

    def admin_status(self, incident, actor, status, notes):
        self.authorize(actor.role == "admin")
        if status not in ADMIN_TRANSITIONS.get(incident.status, ()):
            raise ValueError("That transition is unavailable.")
        if status == "Rejected" and not notes:
            raise ValueError("Enter a reason for rejection.")
        previous = incident.status
        incident.status = status
        self.event(incident, actor, "RequestRejected" if status == "Rejected" else "RequestReviewed",
                   previous, incident.technician_id, notes or "Request opened for review.")

    def update(self, incident, actor, action, data, upload=None):
        notes = data.get("note", "").strip()
        if len(notes) > 4000:
            raise ValueError("Notes must be at most 4000 characters.")
        previous, old_tech = incident.status, incident.technician_id
        owner = actor.role == "reporter" and actor.id == incident.reporter_id
        worker = actor.role == "technician" and actor.id == old_tech
        if action == "comment":
            self.authorize(owner or (worker and previous in ACTIVE))
            notes = required(data, "note", "Update", 4000)
            incident.version += 1
            name = "ProgressUpdated" if worker else "ClarificationAdded"
        elif action == "accept" and worker and previous == "Assigned" and not incident.accepted_at:
            incident.accepted_at = now()
            name, notes = "AssignmentAccepted", "Technician accepted the job."
        elif action == "start" and worker and previous == "Assigned" and incident.accepted_at:
            incident.status = "In Progress"
            name, notes = "RequestStarted", "Maintenance work began."
        elif action == "resolve" and worker and previous == "In Progress":
            notes = required(data, "note", "Repair notes", 4000)
            attachment = image_attachment(upload, actor)
            if attachment:
                incident.attachments.append(attachment)
            incident.status, incident.resolution, incident.resolved_at = "Resolved", notes, now()
            name = "RequestResolved"
        elif action == "close" and owner and previous == "Resolved":
            incident.status = "Closed"
            name, notes = "RequestClosed", "Reporter confirmed the repair."
        elif action == "reopen" and owner and previous == "Resolved":
            notes = required(data, "note", "Reason for reopening", 4000)
            incident.status, incident.technician_id, incident.accepted_at = "Reopened", None, None
            incident.resolution, incident.resolved_at = None, None
            name = "RequestReopened"
        elif action == "feedback" and owner and previous == "Closed" and not incident.feedback:
            incident.feedback = Feedback(rating=number(data, "rating", "Rating", 1, 5), note=notes)
            incident.version += 1
            name = "FeedbackSubmitted"
        else:
            raise ValueError("That action is unavailable for the current request and role.")
        self.event(incident, actor, name, previous, old_tech, notes)

    def consolidate(self, incident, actor, primary, reason):
        self.authorize(actor.role == "admin")
        if (not primary or incident is primary or incident.duplicates or incident.status not in ADMIN_TRANSITIONS
                or primary.status in (*TERMINAL, "Resolved") or primary.room_id != incident.room_id
                or primary.category != incident.category):
            raise ValueError("Select a distinct open primary request in the same category and room.")
        if not reason:
            raise ValueError("Enter a reason for consolidating this report.")
        previous = incident.status
        incident.primary = primary
        incident.status = "Duplicate"
        self.event(incident, actor, "RequestConsolidated", previous, incident.technician_id, reason)


def possible_duplicates(incident):
    candidates = db.session.scalars(select(Incident).where(
        Incident.id != incident.id, Incident.category == incident.category, Incident.room_id == incident.room_id,
        Incident.status.not_in((*TERMINAL, "Resolved")),
        Incident.created.between(incident.created - timedelta(days=14), incident.created + timedelta(days=14)),
    )).all()
    scored = []
    for candidate in candidates:
        title = SequenceMatcher(None, incident.title.casefold(), candidate.title.casefold()).ratio()
        description = SequenceMatcher(None, incident.description.casefold(), candidate.description.casefold()).ratio()
        score = max(title, description)
        if score >= 0.45:
            scored.append((candidate, round(score * 100)))
    return sorted(scored, key=lambda item: (-item[1], item[0].id))
