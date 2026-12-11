from datetime import UTC, datetime

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


def now():
    return datetime.now(UTC).replace(tzinfo=None)


@event.listens_for(Engine, "connect")
def sqlite_foreign_keys(connection, _):
    if connection.__class__.__module__ == "sqlite3":
        connection.execute("PRAGMA foreign_keys = ON")


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(254), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(16), nullable=False)
    profile = db.relationship("TechnicianProfile", uselist=False)
    __table_args__ = (db.CheckConstraint("role in ('reporter','technician','admin')"),)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def verifies(self, password):
        return check_password_hash(self.password_hash, password)


class TechnicianProfile(db.Model):
    user_id = db.Column(db.ForeignKey("user.id"), primary_key=True)
    available = db.Column(db.Boolean, default=True, nullable=False)
    available_since = db.Column(db.DateTime, default=now, nullable=False)
    specialties = db.relationship("Specialization", cascade="all, delete-orphan")


class Specialization(db.Model):
    technician_id = db.Column(db.ForeignKey("technician_profile.user_id"), primary_key=True)
    category = db.Column(db.String(20), primary_key=True)


class Building(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    rooms = db.relationship("Room", back_populates="building")


class Room(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    building_id = db.Column(db.ForeignKey("building.id"), nullable=False)
    floor = db.Column(db.String(30), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    building = db.relationship("Building", back_populates="rooms")
    __table_args__ = (db.UniqueConstraint("building_id", "floor", "name"),)


class Incident(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    tracking = db.Column(db.String(40), nullable=False, unique=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(20), nullable=False, index=True)
    room_id = db.Column(db.ForeignKey("room.id"), nullable=False)
    reporter_id = db.Column(db.ForeignKey("user.id"), nullable=False, index=True)
    technician_id = db.Column(db.ForeignKey("user.id"), index=True)
    primary_id = db.Column(db.ForeignKey("incident.id"), index=True)
    status = db.Column(db.String(20), default="Submitted", nullable=False, index=True)
    priority = db.Column(db.String(10), default="Medium", nullable=False)
    created = db.Column(db.DateTime, default=now, nullable=False, index=True)
    accepted_at = db.Column(db.DateTime)
    resolved_at = db.Column(db.DateTime)
    resolution = db.Column(db.Text)
    safety = db.Column(db.Boolean, default=False, nullable=False)
    impact = db.Column(db.Integer, default=0, nullable=False)
    teaching = db.Column(db.Boolean, default=False, nullable=False)
    unusable = db.Column(db.Boolean, default=False, nullable=False)
    urgency = db.Column(db.Boolean, default=False, nullable=False)
    version = db.Column(db.Integer, default=1, nullable=False)
    __mapper_args__ = {"version_id_col": version}
    room = db.relationship("Room")
    reporter = db.relationship("User", foreign_keys=[reporter_id])
    technician = db.relationship("User", foreign_keys=[technician_id])
    primary = db.relationship("Incident", remote_side=[id], backref="duplicates")
    details = db.relationship("RequestDetails", uselist=False, cascade="all, delete-orphan")
    attachments = db.relationship("Attachment", order_by="Attachment.id")
    history = db.relationship("Activity", order_by="Activity.id.desc()")
    feedback = db.relationship("Feedback", uselist=False)


class RequestDetails(db.Model):
    incident_id = db.Column(db.ForeignKey("incident.id"), primary_key=True)
    values = db.Column(db.JSON, nullable=False)


class Attachment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    incident_id = db.Column(db.ForeignKey("incident.id"), nullable=False, index=True)
    uploader_id = db.Column(db.ForeignKey("user.id"), nullable=False)
    image = db.Column(db.LargeBinary, nullable=False)


class Activity(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    incident_id = db.Column(db.ForeignKey("incident.id"), nullable=False, index=True)
    actor_id = db.Column(db.ForeignKey("user.id"), nullable=False)
    actor = db.relationship("User")
    incident = db.relationship("Incident", overlaps="history")
    event = db.Column(db.String(40), nullable=False)
    previous = db.Column(db.String(20))
    current = db.Column(db.String(20), nullable=False)
    note = db.Column(db.Text, nullable=False)
    created = db.Column(db.DateTime, default=now, nullable=False)


class AssignmentHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    activity_id = db.Column(db.ForeignKey("activity.id"), nullable=False, unique=True)
    previous_id = db.Column(db.ForeignKey("user.id"))
    current_id = db.Column(db.ForeignKey("user.id"))


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("user.id"), nullable=False, index=True)
    activity_id = db.Column(db.ForeignKey("activity.id"), nullable=False)
    activity = db.relationship("Activity")
    read_at = db.Column(db.DateTime)
    __table_args__ = (db.UniqueConstraint("user_id", "activity_id"),)


class CommandRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    incident_id = db.Column(db.ForeignKey("incident.id"), nullable=False, index=True)
    incident = db.relationship("Incident")
    actor_id = db.Column(db.ForeignKey("user.id"), nullable=False)
    actor = db.relationship("User", foreign_keys=[actor_id])
    operation = db.Column(db.String(40), nullable=False)
    before = db.Column(db.JSON, nullable=False)
    version = db.Column(db.Integer, nullable=False)
    reversible = db.Column(db.Boolean, nullable=False)
    created = db.Column(db.DateTime, default=now, nullable=False)
    undone_by = db.Column(db.ForeignKey("user.id"))
    undone_at = db.Column(db.DateTime)
    __mapper_args__ = {"version_id_col": version, "version_id_generator": False}


class Feedback(db.Model):
    incident_id = db.Column(db.ForeignKey("incident.id"), primary_key=True)
    rating = db.Column(db.Integer, nullable=False)
    note = db.Column(db.Text, nullable=False)
    __table_args__ = (db.CheckConstraint("rating between 1 and 5"),)


class Setting(db.Model):
    key = db.Column(db.String(40), primary_key=True)
    value = db.Column(db.String(80), nullable=False)
