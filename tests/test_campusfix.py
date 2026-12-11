from datetime import timedelta
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app import create_app
from app.models import Activity, CommandRecord, Incident, Notification, Room, User, db, now
from app.patterns.factory_method import CREATORS
from app.patterns.observer import MaintenanceEventPublisher, Observer
from app.patterns.strategy import ASSIGNMENT_POLICIES, PRIORITY_POLICIES, RequestPrioritizer, TechnicianAssignmentContext


@pytest.fixture
def app(tmp_path):
    result = create_app(dict(TESTING=True, SECRET_KEY="test", WTF_CSRF_ENABLED=False,
                             SQLALCHEMY_DATABASE_URI=f"sqlite:///{tmp_path.as_posix()}/campusfix-demo.sqlite3"))
    seed = result.test_cli_runner().invoke(args=["seed-demo"])
    assert seed.exit_code == 0, seed.exception
    return result


def sign_in(client, username, password):
    client.post("/logout")
    response = client.post("/login", data={"email": f"{username}@campusfix.demo", "password": password})
    assert response.location.endswith("/dashboard")


def submit(client, app, photo=None):
    with app.app_context():
        room = db.session.scalar(select(Room.id).where(Room.name == "Lecture Hall 101"))
    data = dict(title="Test projector issue", description="Projector does not display an HDMI signal.",
                room=str(room), category="it", device="Projector", failure="Equipment", users="40", teaching="yes")
    if photo:
        data["photo"] = photo
    return client.post("/requests/new", data=data)


def admin_action(client, url, action, **fields):
    return client.post(url + "/manage", data=dict(action=action, **fields), follow_redirects=True)


def user_action(client, url, action, **fields):
    return client.post(url + "/action", data=dict(action=action, **fields), follow_redirects=True)


def test_complete_lifecycle(app):
    client = app.test_client()
    sign_in(client, "student", "Student123!")
    url = submit(client, app).location
    assert url
    request_id = int(url.rsplit("/", 1)[-1])
    assert client.post(url + "/manage", data={"action": "status"}).status_code == 403
    assert b"That action is unavailable" in user_action(client, url, "close").data
    sign_in(client, "admin", "Admin123!")
    for page in ("/dashboard", "/requests?sort=recommendation", "/technicians", "/campus", "/duplicates",
                 "/analytics", "/notifications", "/activity", "/settings", "/profile", url):
        assert client.get(page).status_code == 200, page
    assert b"Test projector issue" in client.get("/notifications").data
    assert b"Under Review" in admin_action(client, url, "status", status="Under Review").data
    with app.app_context():
        assigned = db.session.scalar(select(User.id).where(User.email == "technician@campusfix.demo"))
        alternate = db.session.scalar(select(User.id).where(User.email == "lina@campusfix.demo"))
    assert b"Request Assigned" in admin_action(client, url, "assign", tech=assigned).data
    with app.app_context():
        record_id = db.session.scalar(select(CommandRecord.id).where(CommandRecord.incident_id == request_id)
                                      .order_by(CommandRecord.id.desc()))
        event_id = db.session.scalar(select(Activity.id).where(Activity.incident_id == request_id,
                                                                 Activity.event == "RequestAssigned"))
        assert db.session.scalar(select(func.count(Notification.id)).where(Notification.activity_id == event_id)) == 2
    assert b"Command undone" in admin_action(client, url, "undo", command=record_id).data
    admin_action(client, url, "assign", tech=alternate)
    admin_action(client, url, "reassign", tech=assigned)
    assert b"can no longer be safely undone" in admin_action(client, url, "undo", command=record_id).data
    sign_in(client, "lina", "Tech123!")
    assert client.get(url).status_code == 403
    sign_in(client, "technician", "Tech123!")
    user_action(client, url, "accept")
    user_action(client, url, "start")
    user_action(client, url, "comment", note="Testing the HDMI connection.")
    assert b"Replaced HDMI cable" in user_action(client, url, "resolve", note="Replaced HDMI cable").data
    sign_in(client, "student", "Student123!")
    assert b"RequestResolved" in client.get("/notifications").data
    assert b"Request Closed" in user_action(client, url, "close").data
    user_action(client, url, "feedback", rating=5, note="Working again.")
    with app.app_context():
        item = db.session.get(Incident, request_id)
        assert item.status == "Closed" and item.feedback.rating == 5
        assert item.details.values["users"] == 40
    sign_in(client, "admin", "Admin123!")
    assert b"Replaced HDMI cable" in client.get("/activity").data
    assert b"Average time to resolution" in client.get("/analytics").data


def test_duplicates_and_reopening(app):
    client = app.test_client()
    with app.app_context():
        incidents = db.session.scalars(select(Incident).where(Incident.title.startswith("Projector shows"))
                                        .order_by(Incident.id)).all()
        primary, duplicate = [item.id for item in incidents]
        resolved = db.session.scalar(select(Incident.id).where(Incident.status == "Resolved"))
    sign_in(client, "admin", "Admin123!")
    page = f"/requests/{duplicate}"
    assert b"text similarity" in client.get(page).data
    admin_action(client, page, "duplicate", primary=primary, note="Same projector and fault.")
    admin_action(client, f"/requests/{primary}", "status", status="Under Review")
    sign_in(client, "omar", "Student123!")
    assert b"Consolidated into" in client.get(page).data
    response = client.get(f"/requests/{primary}")
    assert response.status_code == 200 and b"primary request linked" in response.data
    assert b"RequestReviewed" in client.get("/notifications").data
    sign_in(client, "student", "Student123!")
    assert b"Request Reopened" in user_action(client, f"/requests/{resolved}", "reopen", note="The desk still moves.").data


@pytest.mark.parametrize("category,product,fields", [
    ("electrical", "ElectricalRequest", dict(equipment="Outlet", hazard="Yes", multiple="No")),
    ("it", "ITRequest", dict(device="Switch", failure="Connectivity", users="2")),
    ("hvac", "HVACRequest", dict(unit="AC", symptom="Heating", usable="No")),
    ("plumbing", "PlumbingRequest", dict(fault="Leak", severity="Major", damage="Yes")),
    ("facilities", "FacilitiesRequest", dict(fixture="Chair", damage_detail="Loose leg", prevents_use="Yes")),
])
def test_creator(category, product, fields):
    creator = CREATORS[category]
    assert type(creator.factory_method()).__name__ == product
    item = creator.create(dict(title="Fault", description="Fault details", **fields), None, None)
    assert item.category == category and item.details.values
    with pytest.raises(ValueError):
        creator.create(dict(title="Fault", description="Fault details"), None, None)


def test_strategies(app):
    with app.app_context():
        items = db.session.scalars(select(Incident)).all()
        orders = []
        for policy in PRIORITY_POLICIES.values():
            context = RequestPrioritizer(policy)
            ordered = context.rank(items)
            assert ordered[0].safety and context.recommend(ordered[0])[0] == "Critical"
            orders.append(tuple(item.id for item in ordered))
        assert len(set(orders)) >= 2
        projector = next(item for item in items if item.category == "it")
        recommendations = [TechnicianAssignmentContext(policy).recommend(projector) for policy in ASSIGNMENT_POLICIES.values()]
        assert recommendations[0][0][0].user.name == "Lina Farid"
        assert recommendations[1][0][0].user.name == "Samir Ali"
        assert all({candidate.user.name for candidate, _ in options} == {"Samir Ali", "Lina Farid"}
                   for options in recommendations)
    client = app.test_client()
    sign_in(client, "admin", "Admin123!")
    response = client.post("/settings", data={
        "priority_policy": "Teaching impact", "assignment_policy": "Longest available",
        "target_Low": 168, "target_Medium": 72, "target_High": 24, "target_Critical": 4,
    }, follow_redirects=True)
    assert b"Changes saved" in response.data and b"Longest available</option>" in response.data


def test_observer_registration_and_rollback(app):
    class Listener(Observer):
        def __init__(self):
            self.names = []

        def update(self, event, activity, session):
            self.names.append(event.name)

    with app.app_context():
        receiver = app.extensions["maintenance"]
        publisher = receiver.publisher
        assert isinstance(publisher, MaintenanceEventPublisher)
        listener = Listener()
        publisher.register_observer(listener)
        publisher.register_observer(listener)
        owner = db.session.scalar(select(User).where(User.role == "reporter"))
        item = db.session.scalar(select(Incident).where(Incident.reporter_id == owner.id))
        count = db.session.scalar(select(func.count(Notification.id)))
        receiver.update(item, owner, "comment", {"note": "Temporary clarification."})
        assert listener.names == ["ClarificationAdded"]
        db.session.rollback()
        assert db.session.scalar(select(func.count(Notification.id))) == count
        publisher.remove_observer(listener)
        receiver.update(item, owner, "comment", {"note": "Second clarification."})
        assert listener.names == ["ClarificationAdded"]
        db.session.rollback()


def test_attachment_and_authentication(app):
    client = app.test_client()
    assert client.get("/requests").status_code == 302
    assert client.post("/register", data=dict(name="New Reporter", email="new@example.edu", password="LabPass123!",
                                              role="admin")).status_code == 302
    assert client.post("/login", data=dict(email="new@example.edu", password="wrong")).status_code == 200
    assert client.post("/login", data=dict(email="new@example.edu", password="LabPass123!")).status_code == 302
    assert client.get("/settings").status_code == 403
    invalid = submit(client, app, (BytesIO(b"<script>"), "photo.png"))
    assert b"Upload a valid" in invalid.data
    photo = BytesIO()
    Image.new("RGB", (5, 5), "blue").save(photo, "PNG")
    photo.seek(0)
    url = submit(client, app, (photo, "photo.png")).location
    with app.app_context():
        item = db.session.get(Incident, int(url.rsplit("/", 1)[-1]))
        photo_url = f"/attachments/{item.attachments[0].id}"
    assert client.get(photo_url).mimetype == "image/jpeg"
    sign_in(client, "student", "Student123!")
    assert client.get(photo_url).status_code == 403


def test_database_foreign_keys(app):
    with app.app_context():
        db.session.add(Room(name="Invalid room", floor="1", building_id=999999))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_conflicting_undo_and_analytics(app):
    client = app.test_client()
    sign_in(client, "admin", "Admin123!")
    with app.app_context():
        item = db.session.scalar(select(Incident).where(Incident.status == "Submitted", Incident.category == "it"))
        item_id = item.id
        item.created = now() - timedelta(days=30)
        db.session.commit()
    url = f"/requests/{item_id}"
    assert b"Priority changed" in admin_action(client, url, "priority", priority="High").data
    with app.app_context():
        cmd = db.session.scalar(select(CommandRecord.id).where(CommandRecord.incident_id == item_id))
    assert b"Command undone" in admin_action(client, url, "undo", command=cmd).data
    admin_action(client, url, "priority", priority="High")
    with app.app_context():
        cmd = db.session.scalar(select(CommandRecord.id).where(CommandRecord.incident_id == item_id)
                                .order_by(CommandRecord.id.desc()))
    admin_action(client, url, "status", status="Under Review")
    assert b"can no longer be safely undone" in admin_action(client, url, "undo", command=cmd).data
    result = client.get("/analytics?category=it")
    assert b"Overdue requests" in result.data and b"Projector" in result.data
