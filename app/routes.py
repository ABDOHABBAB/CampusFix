from collections import Counter
from datetime import date, datetime, timedelta
from functools import wraps
from io import BytesIO

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.models import (
    Activity, Attachment, Building, CommandRecord, Incident, Notification, Room, Setting, Specialization,
    TechnicianProfile, User, db, now,
)
from app.patterns.command import (
    AssignTechnicianCommand, ChangePriorityCommand, CommandManager, ReassignTechnicianCommand, UpdateRequestStatusCommand,
)
from app.patterns.factory_method import CATEGORIES, CREATORS, choice, number, required
from app.patterns.strategy import (
    ACTIVE, ASSIGNMENT_POLICIES, PRIORITIES, PRIORITY_POLICIES, TERMINAL, RequestPrioritizer, TechnicianAssignmentContext,
)
from app.services import ADMIN_TRANSITIONS, can_view, possible_duplicates, setting

web = Blueprint("web", __name__)
STATUSES = ("Submitted", "Under Review", "Assigned", "In Progress", "Resolved", "Closed", "Reopened", "Rejected", "Duplicate")
FIELDS = {category: creator.factory_method().fields for category, creator in CREATORS.items()}


def roles(*allowed):
    def decorate(view):
        @wraps(view)
        @login_required
        def guarded(*args, **kwargs):
            if current_user.role not in allowed:
                abort(403)
            return view(*args, **kwargs)
        return guarded
    return decorate


def service():
    return current_app.extensions["maintenance"]


def mutate(operation, destination, failure=None):
    try:
        result = operation()
        db.session.commit()
    except PermissionError:
        db.session.rollback()
        abort(403)
    except (ValueError, IntegrityError, StaleDataError) as error:
        db.session.rollback()
        flash(str(error) if isinstance(error, ValueError) else "The data changed or already exists. Review it and try again.", "error")
        return failure() if failure else redirect(destination)
    flash("Changes saved.", "success")
    return redirect(destination(result) if callable(destination) else destination)


@web.app_context_processor
def constants():
    unread = 0
    if current_user.is_authenticated:
        unread = db.session.scalar(select(func.count(Notification.id)).where(
            Notification.user_id == current_user.id, Notification.read_at.is_(None)))
    return dict(categories=CATEGORIES, statuses=STATUSES, priorities=PRIORITIES, category_fields=FIELDS,
                active_statuses=ACTIVE, unread_notifications=unread)


@web.get("/")
def landing():
    return render_template("landing.html")


@web.get("/about")
def about():
    return render_template("landing.html", about=True)


@web.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("web.dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = db.session.scalar(select(User).where(User.email == email))
        if user and len(password) <= 128 and user.verifies(password):
            login_user(user)
            return redirect(url_for("web.dashboard"))
        flash("Check your email and password.", "error")
    return render_template("auth.html", register=False)


def credentials(form, role):
    email = required(form, "email", "Email", 254).lower()
    left, separator, domain = email.partition("@")
    if not separator or not left or "." not in domain or "@" in domain or any(c.isspace() for c in email):
        raise ValueError("Enter a valid email address.")
    password = form.get("password", "")
    if not 8 <= len(password) <= 128:
        raise ValueError("Use a password between 8 and 128 characters.")
    user = User(name=required(form, "name", "Name", 100), email=email, role=role)
    user.set_password(password)
    return user


@web.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("web.dashboard"))
    if request.method == "POST":
        return mutate(lambda: db.session.add(credentials(request.form, "reporter")), url_for("web.login"),
                      lambda: (render_template("auth.html", register=True), 400))
    return render_template("auth.html", register=True)


@web.post("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("web.landing"))


def visible_query():
    query = select(Incident)
    if current_user.role == "reporter":
        query = query.where(Incident.reporter_id == current_user.id)
    if current_user.role == "technician":
        query = query.where(Incident.technician_id == current_user.id)
    return query


def filter_query(query):
    q = request.args.get("q", "").strip()
    if q:
        query = query.where(or_(Incident.title.contains(q, autoescape=True), Incident.tracking.contains(q, autoescape=True)))
    for key, values, column in (("category", CATEGORIES, Incident.category), ("status", STATUSES, Incident.status)):
        value = request.args.get(key)
        if value in values:
            query = query.where(column == value)
    building = request.args.get("building", type=int)
    if building:
        query = query.where(Incident.room.has(Room.building_id == building))
    for key in ("from", "to"):
        try:
            value = datetime.combine(date.fromisoformat(request.args.get(key, "")), datetime.min.time())
            query = query.where(Incident.created >= value if key == "from" else
                                Incident.created < value + timedelta(days=1))
        except (ValueError, OverflowError):
            continue
    return query


def prioritizer():
    return RequestPrioritizer(PRIORITY_POLICIES[setting("priority_policy", "Safety first")])


@web.get("/dashboard")
@login_required
def dashboard():
    records = db.session.scalars(visible_query().order_by(Incident.created.desc())).all()
    summary = {
        "Total requests": len(records), "Open requests": sum(i.status not in TERMINAL for i in records),
        "In progress": sum(i.status == "In Progress" for i in records),
        "Closed": sum(i.status == "Closed" for i in records),
    }
    return render_template("dashboard.html", records=records[:6], summary=summary)


@web.get("/requests")
@login_required
def requests():
    records = db.session.scalars(filter_query(visible_query()).order_by(Incident.created.desc(), Incident.id.desc())).all()
    if current_user.role == "admin" and request.args.get("sort") == "recommendation":
        records = prioritizer().rank(records)
    page = max(1, min(request.args.get("page", 1, type=int), max(1, (len(records) + 11) // 12)))
    query = request.args.to_dict()
    query.pop("page", None)
    return render_template("requests.html", records=records[(page-1)*12:page*12], page=page,
                           has_next=len(records)>page*12, query=query, buildings=db.session.scalars(select(Building)).all(),
                           recommend=prioritizer().recommend)


@web.route("/requests/new", methods=["GET", "POST"])
@roles("reporter")
def submit():
    def form():
        rooms = db.session.scalars(select(Room).join(Building).order_by(Building.name, Room.floor, Room.name)).all()
        return render_template("submit.html", rooms=rooms)

    if request.method == "POST":
        return mutate(lambda: service().submit(current_user, request.form, request.files.get("photo")),
                      lambda incident: url_for("web.detail", incident_id=incident.id), form)
    return form()


def get_incident(incident_id):
    incident = db.get_or_404(Incident, incident_id)
    if not can_view(current_user, incident):
        abort(403)
    return incident


@web.get("/requests/<int:incident_id>")
@login_required
def detail(incident_id):
    incident = get_incident(incident_id)
    candidates, duplicates, commands, primary_options = [], [], [], []
    if current_user.role == "admin":
        algorithm = ASSIGNMENT_POLICIES[setting("assignment_policy", "Least workload")]
        candidates = TechnicianAssignmentContext(algorithm).recommend(incident)
        if incident.status in ADMIN_TRANSITIONS:
            duplicates = possible_duplicates(incident)
            primary_options = db.session.scalars(select(Incident).where(
                Incident.id != incident.id, Incident.category == incident.category, Incident.room_id == incident.room_id,
                Incident.status.not_in((*TERMINAL, "Resolved")),
            ).order_by(Incident.created)).all()
        commands = db.session.scalars(select(CommandRecord).where(CommandRecord.incident_id == incident.id)
                                     .order_by(CommandRecord.id.desc())).all()
    return render_template("detail.html", incident=incident, recommendation=prioritizer().recommend(incident),
                           candidates=candidates, duplicates=duplicates, commands=commands, primary_options=primary_options,
                           transitions=ADMIN_TRANSITIONS.get(incident.status, ()),
                           related=incident.primary if incident.primary and can_view(current_user, incident.primary) else None)


@web.get("/attachments/<int:attachment_id>")
@login_required
def attachment(attachment_id):
    photo = db.get_or_404(Attachment, attachment_id)
    incident = get_incident(photo.incident_id)
    if current_user.role == "reporter" and incident.reporter_id != current_user.id:
        abort(403)
    response = send_file(BytesIO(photo.image), mimetype="image/jpeg", max_age=0)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@web.post("/requests/<int:incident_id>/action")
@login_required
def action(incident_id):
    incident = get_incident(incident_id)
    return mutate(lambda: service().update(incident, current_user, request.form.get("action"), request.form,
                                          request.files.get("photo")), url_for("web.detail", incident_id=incident_id))


@web.post("/requests/<int:incident_id>/manage")
@roles("admin")
def manage(incident_id):
    incident = get_incident(incident_id)
    form = request.form
    operation = form.get("action")
    receiver = service()
    manager = CommandManager()

    def execute():
        notes = form.get("note", "").strip()
        if len(notes) > 4000:
            raise ValueError("Notes must be at most 4000 characters.")
        if operation in ("assign", "reassign"):
            command = ReassignTechnicianCommand if operation == "reassign" else AssignTechnicianCommand
            manager.execute(command(receiver, incident, current_user, number(form, "tech", "Technician", 1, 2**31-1)))
        elif operation == "priority":
            manager.execute(ChangePriorityCommand(receiver, incident, current_user, form.get("priority")))
        elif operation == "status":
            manager.execute(UpdateRequestStatusCommand(receiver, incident, current_user, form.get("status"), notes))
        elif operation == "undo":
            record = db.get_or_404(CommandRecord, number(form, "command", "Command", 1, 2**31-1))
            if record.incident_id != incident.id:
                abort(404)
            manager.undo(receiver, current_user, record)
        elif operation == "classify":
            receiver.classify(incident, current_user, form)
        elif operation == "duplicate":
            primary = db.session.get(Incident, number(form, "primary", "Primary request", 1, 2**31-1))
            receiver.consolidate(incident, current_user, primary, notes)
        else:
            raise ValueError("Choose a valid administrative action.")

    return mutate(execute, url_for("web.detail", incident_id=incident_id))


@web.route("/notifications", methods=["GET", "POST"])
@login_required
def notifications():
    inbox = db.session.scalars(select(Notification).where(Notification.user_id == current_user.id)
                              .order_by(Notification.id.desc())).all()
    if request.method == "POST":
        selected = request.form.get("notification", type=int)
        for message in inbox:
            if not message.read_at and (selected is None or message.id == selected):
                message.read_at = now()
        db.session.commit()
        return redirect(url_for("web.notifications"))
    return render_template("notifications.html", inbox=inbox, can_view=can_view)


@web.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        def update():
            current_user.name = required(request.form, "name", "Name", 100)
            if current_user.role == "technician":
                change_availability(current_user.profile, request.form.get("available") == "yes")
        return mutate(update, url_for("web.profile"))
    return render_template("profile.html")


def change_availability(profile, available):
    if profile.available != available:
        profile.available = available
        profile.available_since = now()


@web.route("/technicians", methods=["GET", "POST"])
@roles("admin")
def technicians():
    if request.method == "POST":
        def update():
            form = request.form
            user_id = form.get("user_id", type=int)
            user = db.get_or_404(User, user_id) if user_id else credentials(form, "technician")
            if user.role != "technician":
                abort(404)
            if not user.profile:
                user.profile = TechnicianProfile(available=True)
            user.name = required(form, "name", "Name", 100)
            selected = set(form.getlist("specialty"))
            if not selected or not selected <= CATEGORIES.keys():
                raise ValueError("Select at least one valid specialization.")
            existing = {specialty.category: specialty for specialty in user.profile.specialties}
            user.profile.specialties = [existing.get(key) or Specialization(category=key) for key in sorted(selected)]
            change_availability(user.profile, form.get("available") == "yes")
            db.session.add(user)
        return mutate(update, url_for("web.technicians"))
    users = db.session.scalars(select(User).where(User.role == "technician").order_by(User.name)).all()
    records = db.session.scalars(select(Incident).where(Incident.technician_id.is_not(None))).all()
    active = Counter(item.technician_id for item in records if item.status in ACTIVE)
    completed = Counter(item.technician_id for item in records if item.status in ("Closed", "Resolved"))
    return render_template("technicians.html", users=users, active=active, completed=completed)


@web.route("/campus", methods=["GET", "POST"])
@roles("admin")
def campus():
    if request.method == "POST":
        def update():
            form = request.form
            name = required(form, "name", "Name", 100)
            if form.get("kind") == "room":
                room_id = form.get("room_id", type=int)
                room = db.get_or_404(Room, room_id) if room_id else Room()
                room.building = db.get_or_404(Building, number(form, "building", "Building", 1, 2**31-1))
                room.floor = required(form, "floor", "Floor", 30)
                room.name = name
                db.session.add(room)
            else:
                building_id = form.get("building", type=int)
                building = db.get_or_404(Building, building_id) if building_id else Building()
                building.name = name
                db.session.add(building)
        return mutate(update, url_for("web.campus"))
    return render_template("campus.html", buildings=db.session.scalars(select(Building).order_by(Building.name)).all())


@web.route("/settings", methods=["GET", "POST"])
@roles("admin")
def settings():
    if request.method == "POST":
        def update():
            form = request.form
            for key, value in {
                "priority_policy": choice(form, "priority_policy", "Prioritization strategy", PRIORITY_POLICIES),
                "assignment_policy": choice(form, "assignment_policy", "Assignment strategy", ASSIGNMENT_POLICIES),
                **{f"target_{priority}": str(number(form, f"target_{priority}", f"{priority} target", 1, 8760))
                   for priority in PRIORITIES},
            }.items():
                db.session.merge(Setting(key=key, value=value))
        return mutate(update, url_for("web.settings"))
    return render_template("settings.html", priority_policies=PRIORITY_POLICIES, assignment_policies=ASSIGNMENT_POLICIES,
                           selected_priority=setting("priority_policy", "Safety first"),
                           selected_assignment=setting("assignment_policy", "Least workload"), targets=targets())


def targets():
    return {key: int(setting(f"target_{key}", str(default)))
            for key, default in zip(PRIORITIES, (168, 72, 24, 4))}


@web.get("/analytics")
@roles("admin")
def analytics():
    items = db.session.scalars(filter_query(select(Incident))).all()
    hours = [(item.resolved_at - item.created).total_seconds()/3600 for item in items if item.resolved_at]
    goals = targets()
    overdue = [item for item in items if item.status not in (*TERMINAL, "Resolved")
               and now() > item.created + timedelta(hours=goals[item.priority])]
    fixes = Counter(item.technician.name for item in items if item.resolved_at and item.technician)
    workload = Counter(item.technician.name for item in items if item.status in ACTIVE and item.technician)
    repeats = Counter(f"{item.room.building.name} / {item.room.name} / {CATEGORIES[item.category]}" for item in items)
    summary = {"Reports in range": len(items), "Open requests": sum(i.status not in TERMINAL for i in items),
               "Critical requests": sum(i.priority == "Critical" for i in items),
               "Assigned": sum(i.status == "Assigned" for i in items),
               "In progress": sum(i.status == "In Progress" for i in items), "Resolved or closed": len(hours),
               "Average time to resolution": f"{sum(hours)/len(hours):.1f} h" if hours else "—", "Overdue": len(overdue)}
    recent = db.session.scalars(select(Activity).where(Activity.incident_id.in_([item.id for item in items]))
                               .order_by(Activity.id.desc()).limit(5)).all()
    return render_template("analytics.html", summary=summary, overdue=overdue, fixes=fixes, workload=workload, recent=recent,
                           by_status=Counter(item.status for item in items), by_category=Counter(CATEGORIES[i.category] for i in items),
                           by_building=Counter(i.room.building.name for i in items), by_priority=Counter(i.priority for i in items),
                           repeats={key: value for key, value in repeats.items() if value > 1},
                           buildings=db.session.scalars(select(Building)).all())


@web.get("/activity")
@roles("admin")
def activity():
    page = db.paginate(select(Activity).order_by(Activity.id.desc()), per_page=20)
    commands = db.session.scalars(select(CommandRecord).order_by(CommandRecord.id.desc()).limit(20)).all()
    return render_template("activity.html", page=page, commands=commands)


@web.get("/duplicates")
@roles("admin")
def duplicates():
    items = db.session.scalars(select(Incident).where(Incident.status.in_(ADMIN_TRANSITIONS))
                              .order_by(Incident.created.desc())).all()
    groups = [(item, candidates) for item in items if (candidates := possible_duplicates(item))]
    return render_template("duplicates.html", groups=groups)
