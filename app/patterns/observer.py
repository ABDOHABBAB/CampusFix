from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from sqlalchemy import select

from app.models import Activity, AssignmentHistory, Notification, User


@dataclass
class MaintenanceEvent:
    incident: object
    actor_id: int
    name: str
    previous: str | None
    previous_technician: int | None
    note: str
    notified: set = field(default_factory=set)


class Observer(ABC):
    @abstractmethod
    def update(self, event, activity, session):
        """Stage a reaction in the current transaction."""


class Subject(ABC):
    @abstractmethod
    def register_observer(self, observer): ...

    @abstractmethod
    def remove_observer(self, observer): ...

    @abstractmethod
    def notify_observers(self, event, session): ...


class MaintenanceEventPublisher(Subject):
    def __init__(self):
        self.observers = {}

    def register_observer(self, observer):
        self.observers.setdefault(type(observer), observer)

    def remove_observer(self, observer):
        if self.observers.get(type(observer)) is observer:
            del self.observers[type(observer)]

    def notify_observers(self, event, session):
        activity = Activity(incident=event.incident, actor_id=event.actor_id, event=event.name,
                            previous=event.previous, current=event.incident.status, note=event.note)
        for observer in self.observers.values():
            observer.update(event, activity, session)


def notify(event, activity, session, recipients):
    for user_id in set(recipients) - event.notified - {None}:
        session.add(Notification(user_id=user_id, activity=activity))
        event.notified.add(user_id)


class ReporterNotificationObserver(Observer):
    def update(self, event, activity, session):
        reporters = [event.incident.reporter_id]
        reporters.extend(duplicate.reporter_id for duplicate in event.incident.duplicates)
        notify(event, activity, session, reporters)


class TechnicianNotificationObserver(Observer):
    def update(self, event, activity, session):
        notify(event, activity, session, [event.previous_technician, event.incident.technician_id])


class AdministratorNotificationObserver(Observer):
    def update(self, event, activity, session):
        if event.name in ("RequestSubmitted", "RequestReopened"):
            administrators = session.scalars(select(User.id).where(User.role == "admin"))
            notify(event, activity, session, administrators)


class ActivityHistoryObserver(Observer):
    def update(self, event, activity, session):
        session.add(activity)
        if event.previous_technician != event.incident.technician_id:
            session.flush()
            session.add(AssignmentHistory(activity_id=activity.id, previous_id=event.previous_technician,
                                          current_id=event.incident.technician_id))
