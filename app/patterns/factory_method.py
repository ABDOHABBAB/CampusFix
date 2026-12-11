from abc import ABC, abstractmethod
from uuid import uuid4

from app.models import Incident, RequestDetails

CATEGORIES = {
    "electrical": "Electrical", "it": "IT and network", "hvac": "HVAC",
    "plumbing": "Plumbing", "facilities": "Furniture and general facilities",
}


def required(data, key, label, limit=120):
    value = data.get(key, "").strip()
    if not value or len(value) > limit:
        raise ValueError(f"{label} is required and must be at most {limit} characters.")
    return value


def number(data, key, label, minimum, maximum):
    try:
        value = int(data.get(key, ""))
    except (ValueError, TypeError):
        raise ValueError(f"{label} must be a whole number.") from None
    if not minimum <= value <= maximum:
        raise ValueError(f"{label} must be between {minimum} and {maximum}.")
    return value


def choice(data, key, label, options):
    value = data.get(key)
    if value not in options:
        raise ValueError(f"Choose a valid {label.lower()}.")
    return value


class MaintenanceRequest(ABC):
    fields = ()
    category = ""

    @abstractmethod
    def validate(self, data):
        """Return the category's validated details."""

    def parse_fields(self, data):
        return {
            key: choice(data, key, label, control) if isinstance(control, tuple)
            else number(data, key, label, 1, 10000) if control == "number"
            else required(data, key, label, 240)
            for key, label, control in self.fields
        }

    def incident_factors(self, details):
        return {}


YES_NO = ("Yes", "No")


class ElectricalRequest(MaintenanceRequest):
    category = "electrical"
    fields = (("equipment", "Electrical equipment", "text"), ("hazard", "Suspected electrical hazard", YES_NO),
              ("multiple", "Multiple rooms affected", YES_NO))

    def validate(self, data):
        return self.parse_fields(data)

    def incident_factors(self, details):
        return {"safety": details["hazard"] == "Yes", "impact": 20 if details["multiple"] == "Yes" else 0}


class ITRequest(MaintenanceRequest):
    category = "it"
    fields = (("device", "Device or network", "text"), ("failure", "Failure type", ("Connectivity", "Equipment", "Software")),
              ("users", "Affected users", "number"))

    def validate(self, data):
        return self.parse_fields(data)

    def incident_factors(self, details):
        return {"impact": details["users"]}


class HVACRequest(MaintenanceRequest):
    category = "hvac"
    fields = (("unit", "HVAC equipment", "text"), ("symptom", "HVAC symptom", ("Cooling", "Heating", "Leakage", "Unusual noise")),
              ("usable", "Room usable", YES_NO))

    def validate(self, data):
        return self.parse_fields(data)

    def incident_factors(self, details):
        return {"unusable": details["usable"] == "No"}


class PlumbingRequest(MaintenanceRequest):
    category = "plumbing"
    fields = (("fault", "Plumbing issue", ("Leak", "Blockage", "Water supply", "Drainage")),
              ("severity", "Leak severity", ("None", "Minor", "Major")), ("damage", "Potential water damage", YES_NO))

    def validate(self, data):
        details = self.parse_fields(data)
        if details["fault"] == "Leak" and details["severity"] == "None":
            raise ValueError("Select a severity for the reported leak.")
        return details

    def incident_factors(self, details):
        return {"urgency": details["severity"] == "Major" or details["damage"] == "Yes"}


class FacilitiesRequest(MaintenanceRequest):
    category = "facilities"
    fields = (("fixture", "Furniture or facility", "text"), ("damage_detail", "Damage details", "text"),
              ("prevents_use", "Prevents normal use", YES_NO))

    def validate(self, data):
        return self.parse_fields(data)

    def incident_factors(self, details):
        return {"unusable": details["prevents_use"] == "Yes"}


class MaintenanceRequestCreator(ABC):
    @abstractmethod
    def factory_method(self) -> MaintenanceRequest:
        """Choose the product that implements category-specific rules."""

    def create(self, data, room, reporter):
        product = self.factory_method()
        details = product.validate(data)
        factors = product.incident_factors(details)
        factors["teaching"] = data.get("teaching") == "yes"
        factors["urgency"] = factors.get("urgency", False) or data.get("urgent") == "yes"
        return Incident(
            tracking=f"CF-{uuid4().hex.upper()}", room=room, reporter=reporter,
            title=required(data, "title", "Title"), description=required(data, "description", "Description", 4000),
            category=product.category, details=RequestDetails(values=details), **factors,
        )


class ElectricalRequestCreator(MaintenanceRequestCreator):
    def factory_method(self):
        return ElectricalRequest()


class ITRequestCreator(MaintenanceRequestCreator):
    def factory_method(self):
        return ITRequest()


class HVACRequestCreator(MaintenanceRequestCreator):
    def factory_method(self):
        return HVACRequest()


class PlumbingRequestCreator(MaintenanceRequestCreator):
    def factory_method(self):
        return PlumbingRequest()


class FacilitiesRequestCreator(MaintenanceRequestCreator):
    def factory_method(self):
        return FacilitiesRequest()


CREATORS = {
    "electrical": ElectricalRequestCreator(), "it": ITRequestCreator(), "hvac": HVACRequestCreator(),
    "plumbing": PlumbingRequestCreator(), "facilities": FacilitiesRequestCreator(),
}
