"""Domain enumerations for Phase 1 cases, classification, evidence, and agent runs."""

from enum import Enum


class CaseClassification(str, Enum):
    """Supported assignment-level request classifications."""

    UNCLASSIFIED = "unclassified"
    BUG = "bug"
    NEW_FEATURE = "new_feature"
    ENHANCEMENT = "enhancement"
    CONFIGURATION_OPERATIONAL = "configuration_operational"
    DUPLICATE = "duplicate"


class CaseStatus(str, Enum):
    """Validated workflow state machine statuses."""

    SUBMITTED = "submitted"
    GATHERING_CONTEXT = "gathering_context"
    CLASSIFIED = "classified"
    READY_FOR_INVESTIGATION = "ready_for_investigation"
    READY_FOR_PRODUCT_PLANNING = "ready_for_product_planning"
    INVESTIGATING = "investigating"
    REPRODUCED = "reproduced"
    PATCH_PROPOSED = "patch_proposed"
    TESTING = "testing"
    TEST_FAILED = "test_failed"
    RETRYING = "retrying"
    AWAITING_USER = "awaiting_user"
    AWAITING_HUMAN_REVIEW = "awaiting_human_review"
    AWAITING_ENGINEERING_REVIEW = "awaiting_engineering_review"
    PR_CREATED = "pr_created"
    PRODUCT_DISCOVERY = "product_discovery"
    PRD_DRAFTED = "prd_drafted"
    REQUIREMENT_CONFLICT = "requirement_conflict"
    AWAITING_STAKEHOLDER_APPROVAL = "awaiting_stakeholder_approval"
    PRD_APPROVED = "prd_approved"
    TICKETS_CREATED = "tickets_created"
    CHANGES_REQUESTED = "changes_requested"
    AWAITING_RESOLUTION_VALIDATION = "awaiting_resolution_validation"
    BLOCKED = "blocked"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    REOPENED = "reopened"


class TicketStatus(str, Enum):
    """Validated engineering ticket lifecycle statuses."""

    OPEN = "open"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    IN_REVIEW = "in_review"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    REOPENED = "reopened"


class FollowUpStatus(str, Enum):
    """Lifecycle status of persistent ownership follow-ups."""

    PENDING = "pending"
    REMINDED = "reminded"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    ESCALATED = "escalated"


class KnowledgeStatus(str, Enum):
    """Lifecycle status of a knowledge record or version."""

    ACTIVE = "active"
    OUTDATED = "outdated"
    SUPERSEDED = "superseded"
    DISPUTED = "disputed"
    PROPOSED = "proposed"


class CasePriority(str, Enum):
    """Justified case priority levels."""

    UNSET = "unset"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class MessageRole(str, Enum):
    """Conversation message roles."""

    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"
    SYSTEM = "system"


class EvidenceType(str, Enum):
    """Categorization of recorded case evidence."""

    USER_REPORT = "user_report"
    KNOWLEDGE_POLICY = "knowledge_policy"
    HISTORICAL_CASE = "historical_case"
    TOOL_OBSERVATION = "tool_observation"
    AGENT_INFERENCE = "agent_inference"
    HUMAN_REVIEW = "human_review"


class VerificationStatus(str, Enum):
    """Distinguishes unverified user assertions from tool/policy-verified facts."""

    UNVERIFIED_USER_CLAIM = "unverified_user_claim"
    TOOL_VERIFIED = "tool_verified"
    POLICY_VERIFIED = "policy_verified"
    HUMAN_VERIFIED = "human_verified"
    CONTRADICTED = "contradicted"


class AgentRunStatus(str, Enum):
    """Lifecycle status of an agent orchestration run."""

    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    MAX_ITERATIONS_REACHED = "max_iterations_reached"
    AWAITING_USER = "awaiting_user"
    AWAITING_HUMAN_REVIEW = "awaiting_human_review"


class KnowledgeCategory(str, Enum):
    """Persistent knowledge record categories."""

    BUSINESS_POLICY = "business_policy"
    PRODUCT_DOC = "product_doc"
    HISTORICAL_CASE = "historical_case"
    APPROVED_PRD = "approved_prd"
    HUMAN_FEEDBACK = "human_feedback"
    OPERATIONAL_DECISION = "operational_decision"
