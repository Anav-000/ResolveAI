"""SQLAlchemy model exports for Alembic metadata discovery."""

from app.models.base import Base
from app.models.cases import (
    AgentRun,
    Case,
    ClassificationHistory,
    Conversation,
    Evidence,
    Message,
    ToolExecutionRecord,
)
from app.models.engineering import (
    EngineeringInvestigation,
    EngineeringReview,
    EngineeringWorkspace,
    EscalationRecord,
    PatchAttempt,
    TestExecution,
)
from app.models.foundation import AuditEvent, Role, User
from app.models.knowledge import KnowledgeRecord
from app.models.product import (
    Approval,
    EngineeringTicket,
    PRDVersion,
    ProductRequirement,
    RequirementConflict,
    RequirementDecision,
)

__all__ = [
    "Base",
    "Role",
    "User",
    "AuditEvent",
    "Case",
    "Conversation",
    "Message",
    "ClassificationHistory",
    "Evidence",
    "AgentRun",
    "ToolExecutionRecord",
    "KnowledgeRecord",
    "EngineeringWorkspace",
    "EngineeringInvestigation",
    "PatchAttempt",
    "TestExecution",
    "EngineeringReview",
    "EscalationRecord",
    "ProductRequirement",
    "PRDVersion",
    "RequirementDecision",
    "RequirementConflict",
    "Approval",
    "EngineeringTicket",
]
