from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.models import CommandRecord, db, now


@dataclass
class Command(ABC):
    receiver: object
    incident: object
    actor: object
    value: object
    notes: str = ""

    @abstractmethod
    def execute(self): ...

    def undo(self, before):
        previous, technician = self.incident.status, self.incident.technician_id
        restored = before.get("technician_id")
        if restored is not None and restored != technician:
            self.receiver.eligible(self.incident, restored)
        for field, value in before.items():
            setattr(self.incident, field, value)
        self.receiver.event(self.incident, self.actor, "CommandUndone", previous, technician,
                            f"Reversed {type(self).__name__}.")


class AssignTechnicianCommand(Command):
    def execute(self):
        self.receiver.assign(self.incident, self.actor, self.value)


class ReassignTechnicianCommand(Command):
    def execute(self):
        self.receiver.assign(self.incident, self.actor, self.value, reassign=True)


class ChangePriorityCommand(Command):
    def execute(self):
        self.receiver.change_priority(self.incident, self.actor, self.value)


class UpdateRequestStatusCommand(Command):
    def execute(self):
        self.receiver.admin_status(self.incident, self.actor, self.value, self.notes)


COMMANDS = {
    cls.__name__: cls for cls in (AssignTechnicianCommand, ReassignTechnicianCommand,
                                  ChangePriorityCommand, UpdateRequestStatusCommand)
}


class CommandManager:
    def execute(self, command):
        command.receiver.authorize(command.actor.role == "admin")
        incident = command.incident
        fields = {
            "AssignTechnicianCommand": ("status", "technician_id"),
            "ReassignTechnicianCommand": ("technician_id",),
            "ChangePriorityCommand": ("priority",),
            "UpdateRequestStatusCommand": ("status",),
        }
        operation = type(command).__name__
        before = {field: getattr(incident, field) for field in fields[operation]}
        command.execute()
        db.session.flush()
        record = CommandRecord(incident_id=incident.id, actor_id=command.actor.id, operation=operation, before=before,
                               version=incident.version, reversible=operation != "UpdateRequestStatusCommand"
                               or incident.status == "Under Review")
        db.session.add(record)
        return record

    def undo(self, receiver, actor, record):
        receiver.authorize(actor.role == "admin")
        incident = record.incident
        if record.undone_at or not record.reversible or record.version != incident.version:
            raise ValueError("That operation can no longer be safely undone.")
        COMMANDS[record.operation](receiver, incident, actor, None).undo(record.before)
        record.undone_at, record.undone_by = now(), actor.id
