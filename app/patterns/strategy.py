from abc import ABC, abstractmethod
from dataclasses import dataclass

from sqlalchemy import func, select

from app.models import Incident, Specialization, TechnicianProfile, User, db, now

ACTIVE = ("Assigned", "In Progress")
TERMINAL = ("Closed", "Rejected", "Duplicate")
PRIORITIES = ("Low", "Medium", "High", "Critical")


class PrioritizationStrategy(ABC):
    @abstractmethod
    def score(self, incident):
        """Return a score and a human-readable explanation."""


class SafetyFirstStrategy(PrioritizationStrategy):
    def score(self, incident):
        return 7 * incident.urgency + 4 * incident.unusable + min(incident.impact, 50) / 10, "Urgency, unusable facilities, and affected people"


class TeachingImpactStrategy(PrioritizationStrategy):
    def score(self, incident):
        return 8 * incident.teaching + 5 * incident.unusable + min(incident.impact, 50) / 10 + incident.urgency, "Teaching disruption, usability, and affected people"


class WaitingTimeStrategy(PrioritizationStrategy):
    def score(self, incident):
        hours = max(0, (now() - incident.created).total_seconds() / 3600)
        return min(hours / 6, 12) + 2 * incident.urgency + incident.unusable, f"Waiting {hours:.0f} hours, adjusted for urgency and usability"


class RequestPrioritizer:
    def __init__(self, strategy: PrioritizationStrategy):
        self.strategy = strategy

    def recommend(self, incident):
        if incident.safety:
            return "Critical", 100, "Suspected hazard requires immediate safety review"
        score, reason = self.strategy.score(incident)
        level = "High" if score >= 7 else "Medium" if score >= 3 else "Low"
        return level, score, reason

    def rank(self, incidents):
        return sorted(incidents, key=lambda item: (-self.recommend(item)[1], item.created, item.id))


@dataclass(frozen=True)
class Candidate:
    user: User
    workload: int
    completed: int
    days_available: float


class AssignmentStrategy(ABC):
    @abstractmethod
    def score(self, candidate):
        """Return an ascending ranking key and an explanation."""


class LeastWorkloadStrategy(AssignmentStrategy):
    def score(self, candidate):
        return candidate.workload, f"{candidate.workload} active jobs"


class LongestAvailableStrategy(AssignmentStrategy):
    def score(self, candidate):
        return -candidate.days_available, f"Available for {candidate.days_available:.1f} days"


class BalancedAssignmentStrategy(AssignmentStrategy):
    def score(self, candidate):
        score = 3 * candidate.workload - min(candidate.days_available, 7)
        return score, f"{candidate.workload} active jobs and {candidate.days_available:.1f} days available (score {score:.1f})"


class TechnicianAssignmentContext:
    def __init__(self, strategy: AssignmentStrategy):
        self.strategy = strategy

    def recommend(self, incident):
        counts = db.session.execute(select(Incident.technician_id, Incident.status, func.count())
                                    .group_by(Incident.technician_id, Incident.status)).all()
        counts = {(user_id, status): count for user_id, status, count in counts}
        eligible = db.session.scalars(select(User).join(TechnicianProfile).join(Specialization)
                                      .where(User.role == "technician", TechnicianProfile.available.is_(True),
                                             Specialization.category == incident.category)).all()
        at = now()
        candidates = [
            Candidate(user, sum(counts.get((user.id, status), 0) for status in ACTIVE),
                      sum(counts.get((user.id, status), 0) for status in ("Resolved", "Closed")),
                      max(0, (at - user.profile.available_since).total_seconds() / 86400))
            for user in eligible
        ]
        ranked = [(self.strategy.score(candidate), candidate) for candidate in candidates]
        ranked.sort(key=lambda item: (item[0][0], item[1].user.id))
        return [(candidate, reason) for (_, reason), candidate in ranked]


PRIORITY_POLICIES = {"Safety first": SafetyFirstStrategy(), "Teaching impact": TeachingImpactStrategy(),
                     "Waiting time": WaitingTimeStrategy()}
ASSIGNMENT_POLICIES = {"Least workload": LeastWorkloadStrategy(), "Longest available": LongestAvailableStrategy(),
                       "Balanced": BalancedAssignmentStrategy()}
