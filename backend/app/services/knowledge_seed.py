"""Idempotent seeding for initial fictional sandbox knowledge and historical sample cases."""

import json
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.models import (
    Case,
    ClassificationHistory,
    Conversation,
    Evidence,
    KnowledgeRecord,
    KnowledgeVersion,
    Message,
    Role,
    User,
)
from app.models.enums import (
    CaseClassification,
    CasePriority,
    CaseStatus,
    EvidenceType,
    KnowledgeCategory,
    KnowledgeStatus,
    MessageRole,
    VerificationStatus,
)

SAMPLE_KNOWLEDGE_RECORDS: list[dict[str, object]] = [
    {
        "slug": "collection-dashboard-definitions",
        "title": "Collection Dashboard Business Definitions (Sample Sandbox)",
        "category": KnowledgeCategory.PRODUCT_DOC.value,
        "source_provenance": "sample_sandbox_doc:collection_dashboard_v1",
        "tags": ["collection", "dashboard", "kpi", "metrics", "payments", "reconciliation"],
        "content": (
            "[SAMPLE SANDBOX DOCUMENTATION] Collection Dashboard KPI Definitions:\n"
            "1. Daily Collected Amount: Sum of SETTLED payments posted within the selected calendar day "
            "in the portfolio reporting timezone (UTC+05:30 IST). PENDING, REVERSED, and REFUNDED "
            "transactions must be excluded from net collected totals.\n"
            "2. Recovery Rate: (Net Settled Collections / Total Delinquent Principal Due) * 100.\n"
            "3. Active Promises-to-Pay (PTP): Count of unique accounts with an open promise date >= today.\n"
            "4. Known Data Hygiene Rule: Payment reversals are recorded as negative ledger entries or "
            "status='reversed'; double-counting occurs if joins against installment schedules are not deduplicated."
        ),
    },
    {
        "slug": "payment-status-definitions",
        "title": "Payment Status & Settlement Lifecycle (Sample Sandbox)",
        "category": KnowledgeCategory.PRODUCT_DOC.value,
        "source_provenance": "sample_sandbox_doc:payment_lifecycle_v1",
        "tags": ["payment", "status", "settled", "pending", "reversed", "refunded", "numbers"],
        "content": (
            "[SAMPLE SANDBOX DOCUMENTATION] Payment Status Definitions:\n"
            "- PENDING: Payment initiated via gateway but clearing confirmation not yet received.\n"
            "- SETTLED: Funds cleared and confirmed; included in net collected metrics and account balance reduction.\n"
            "- REVERSED: Chargeback, bounce, or ACH return after initiation; excluded from net collection totals.\n"
            "- REFUNDED: Confirmed return of funds to customer; must reduce net collection totals."
        ),
    },
    {
        "slug": "agent-productivity-workflow",
        "title": "Collection Agent Productivity & Call Workflow (Sample Sandbox)",
        "category": KnowledgeCategory.PRODUCT_DOC.value,
        "source_provenance": "sample_sandbox_doc:agent_workflow_v1",
        "tags": ["agent", "productivity", "workflow", "ai", "wrap-up", "aht", "notes"],
        "content": (
            "[SAMPLE SANDBOX DOCUMENTATION] Current Collection Agent Workflow:\n"
            "- Agents handle inbound/outbound customer calls, verify identity, review overdue balance, "
            "negotiate Promise-to-Pay (PTP) schedules, and manually write call wrap-up notes.\n"
            "- Tracked Operational Metrics: Average Handle Time (AHT), After-Call Work (ACW) duration, "
            "PTP conversion rate, First-Contact Resolution, and QA compliance score.\n"
            "- Pain points reported in prior ops reviews: manual CRM note-taking (90-140s ACW) and "
            "switching across 3 screens to check payment history."
        ),
    },
    {
        "slug": "outbound-calling-hours-policy",
        "title": "Outbound Customer Calling Hours Policy — 7 PM Cutoff (Sample Sandbox Policy)",
        "category": KnowledgeCategory.BUSINESS_POLICY.value,
        "source_provenance": "sample_sandbox_policy:outbound_calling_v1",
        "tags": ["outbound", "calling", "7 pm", "19:00", "policy", "compliance", "restriction", "hours"],
        "content": (
            "[SAMPLE SANDBOX POLICY — FICTIONAL ORG RULE] Outbound Customer Calling Hours Policy:\n"
            "- Permitted outbound collection calling window: 08:00 to 19:00 (7:00 PM) in the customer's "
            "local timezone.\n"
            "- System enforcement: Dialer automatically blocks outbound call initiation at or after 19:00 (7:00 PM) "
            "and before 08:00. This is an INTENTIONAL organizational compliance policy, NOT a software bug.\n"
            "- Exception process: Any request to alter calling hours requires Compliance Officer and Operations "
            "Director approval through configuration governance."
        ),
    },
    {
        "slug": "report-export-access-policy",
        "title": "Report Export & Data Download Policy (Sample Sandbox Policy)",
        "category": KnowledgeCategory.BUSINESS_POLICY.value,
        "source_provenance": "sample_sandbox_policy:report_export_v1",
        "tags": ["report", "export", "download", "csv", "pii", "masking", "access"],
        "content": (
            "[SAMPLE SANDBOX POLICY] Report Export Access Policy:\n"
            "- Only Supervisor, Operations Manager, and Finance Analyst roles may export bulk collection reports.\n"
            "- Exports containing customer phone numbers or account identifiers must mask sensitive PII columns "
            "unless explicit audit-logged justification is provided.\n"
            "- Supported formats in roadmap: CSV and JSON with maximum 50,000 rows per synchronous export."
        ),
    },
    {
        "slug": "crm-and-calling-capabilities",
        "title": "Existing CRM, Call Logging & Dialer Capabilities (Sample Sandbox)",
        "category": KnowledgeCategory.PRODUCT_DOC.value,
        "source_provenance": "sample_sandbox_capability:crm_dialer_v1",
        "tags": ["crm", "capabilities", "call notes", "dialer", "productivity", "ai", "agent", "after-call"],
        "content": (
            "[SAMPLE SANDBOX CAPABILITY INVENTORY] Existing Collection App & CRM Capabilities:\n"
            "- CRM Call Notes: Existing CRM already stores structured call disposition, PTP date, and free-text wrap-up notes.\n"
            "- Dialer & Compliance: `sandbox/collection_app/services/calling.py` enforces 08:00-19:00 outbound calling hours.\n"
            "- Missing Today: No automated call summarization, no one-click CRM wrap-up draft, and no human-in-the-loop review gate before saving AI text."
        ),
    },
    {
        "slug": "sandbox-report-export-capabilities",
        "title": "Existing Report Export Endpoint & Security Capabilities (Sample Sandbox)",
        "category": KnowledgeCategory.PRODUCT_DOC.value,
        "source_provenance": "sample_sandbox_capability:reports_api_v1",
        "tags": ["report", "export", "download", "capabilities", "endpoint", "role", "access"],
        "content": (
            "[SAMPLE SANDBOX CAPABILITY INVENTORY] Existing Report Capabilities:\n"
            "- Endpoint `GET /reports/collection` returns JSON summary totals by date in `sandbox/collection_app/services/reports.py`.\n"
            "- Existing gap: No CSV download streaming, no row-level masking toggle, and RBAC currently lives at coarse service role check (`supervisor`, `finance_analyst`, `operations_manager`)."
        ),
    },
]

SAMPLE_HISTORICAL_CASES: list[dict[str, object]] = [
    {
        "reference_code": "RAI-0001",
        "title": "Monthly collection export includes pending gateway transactions",
        "original_request": (
            "Our finance reconciliation CSV export for October included pending payments that later failed, "
            "causing the exported total to exceed bank settlement."
        ),
        "classification": CaseClassification.BUG.value,
        "status": CaseStatus.RESOLVED.value,
        "priority": CasePriority.HIGH.value,
        "summary": (
            "Historical resolved bug: export query filtered payment_status != 'reversed' instead of "
            "payment_status = 'settled'. Fixed in legacy report generator; dashboard aggregation uses separate service."
        ),
        "facts": [
            "Affecting finance CSV export only (not the live dashboard widget).",
            "Root cause was missing payment_status = 'settled' predicate.",
        ],
    },
    {
        "reference_code": "RAI-0002",
        "title": "Add supervisor CSV download button for daily delinquency summary",
        "original_request": (
            "Supervisors need a way to download the daily delinquency summary table as a CSV file for weekly reviews."
        ),
        "classification": CaseClassification.NEW_FEATURE.value,
        "status": CaseStatus.READY_FOR_PRODUCT_PLANNING.value,
        "priority": CasePriority.MEDIUM.value,
        "summary": (
            "Historical feature request for supervisor-scoped CSV report download with PII masking."
        ),
        "facts": [
            "Requested by collections supervisors for weekly review packets.",
            "Must follow report_export_access_policy PII masking rules.",
        ],
    },
]


def ensure_seed_data(db: Session, settings: Settings | None = None) -> dict[str, int]:
    """Idempotently seed sample sandbox knowledge, versioned knowledge, roles/demo accounts, and sample cases."""
    cfg = settings or get_settings()
    created_knowledge = 0
    created_cases = 0

    # Ensure core roles exist
    role_map: dict[str, Role] = {}
    for role_name, desc in (
        ("admin", "Platform administrator"),
        ("engineer", "Engineering contributor"),
        ("product_manager", "Product manager / lead"),
        ("ops_stakeholder", "Operations business stakeholder"),
        ("compliance_stakeholder", "Compliance business stakeholder"),
        ("stakeholder", "Business stakeholder"),
        ("viewer", "Read-only observer"),
    ):
        existing_role = db.query(Role).filter(Role.name == role_name).one_or_none()
        if existing_role is None:
            existing_role = Role(name=role_name, description=desc)
            db.add(existing_role)
            db.flush()
        role_map[role_name] = existing_role

    # Seed explicit synthetic demonstration accounts ONLY when demo mode is enabled outside production
    if cfg.demo_auth_enabled and cfg.environment.lower() != "production":
        demo_pw_hash = hash_password(cfg.demo_account_password)
        for email, display_name, role_key in (
            ("admin@resolveai.local", "Platform Administrator (Demo)", "admin"),
            ("pm-lead@resolveai.local", "Product Lead (Demo)", "product_manager"),
            ("ops-manager@resolveai.local", "Operations Manager (Demo)", "ops_stakeholder"),
            ("compliance-manager@resolveai.local", "Compliance Manager (Demo)", "compliance_stakeholder"),
            ("eng-lead@resolveai.local", "Engineering Lead (Demo)", "engineer"),
            ("viewer@resolveai.local", "Audit Viewer (Demo)", "viewer"),
        ):
            existing_user = db.query(User).filter(User.email == email).one_or_none()
            if existing_user is None:
                db.add(
                    User(
                        email=email,
                        display_name=display_name,
                        role_id=role_map[role_key].id,
                        is_active=True,
                        password_hash=demo_pw_hash,
                        is_demo_account=True,
                    )
                )
            else:
                if existing_user.role_id != role_map[role_key].id:
                    existing_user.role_id = role_map[role_key].id
                if not existing_user.password_hash:
                    existing_user.password_hash = demo_pw_hash
                existing_user.is_demo_account = True

    # Seed sample sandbox knowledge records + immutable KnowledgeVersion v1
    for item in SAMPLE_KNOWLEDGE_RECORDS:
        slug = str(item["slug"])
        rec = db.query(KnowledgeRecord).filter(KnowledgeRecord.slug == slug).one_or_none()
        if rec is None:
            rec = KnowledgeRecord(
                slug=slug,
                title=str(item["title"]),
                category=str(item["category"]),
                content=str(item["content"]),
                source_provenance=str(item["source_provenance"]),
                is_sample_sandbox=True,
                version=1,
                status=KnowledgeStatus.ACTIVE.value,
                verification_status="verified",
                approved_by_identity="system-seed@resolveai.local",
                tags_json=json.dumps(item["tags"]),
            )
            db.add(rec)
            db.flush()
            created_knowledge += 1

        if (
            db.query(KnowledgeVersion)
            .filter(KnowledgeVersion.knowledge_record_id == rec.id)
            .count()
            == 0
        ):
            ver = KnowledgeVersion(
                knowledge_record_id=rec.id,
                version_number=rec.version or 1,
                content=rec.content,
                source_provenance=rec.source_provenance,
                author_identity="system-seed@resolveai.local",
                verification_status="verified",
                status=rec.status,
                change_reason="Initial seeded sandbox reference",
            )
            db.add(ver)
            db.flush()
            rec.current_version_id = ver.id

    # Seed sample historical cases if they do not exist yet
    for hist in SAMPLE_HISTORICAL_CASES:
        ref = str(hist["reference_code"])
        if db.query(Case).filter(Case.reference_code == ref).one_or_none() is None:
            case = Case(
                reference_code=ref,
                title=str(hist["title"]),
                original_request=str(hist["original_request"]),
                requester_identity="historical-seed@resolveai.local",
                current_classification=str(hist["classification"]),
                classification_provisional=False,
                status=str(hist["status"]),
                priority=str(hist["priority"]),
                priority_justification="Sample historical reference case",
                context_summary=str(hist["summary"]),
                established_facts_json=json.dumps(hist["facts"]),
                missing_info_json="[]",
            )
            db.add(case)
            db.flush()

            conv = Conversation(
                case_id=case.id,
                title=f"Initial thread for {ref}",
                channel="seed",
                created_by_identity="historical-seed@resolveai.local",
                is_active=False,
            )
            db.add(conv)
            db.flush()

            db.add(
                Message(
                    conversation_id=conv.id,
                    case_id=case.id,
                    sequence_number=1,
                    role=MessageRole.USER.value,
                    author_identity="historical-seed@resolveai.local",
                    content=str(hist["original_request"]),
                )
            )
            db.add(
                Evidence(
                    case_id=case.id,
                    evidence_type=EvidenceType.HISTORICAL_CASE.value,
                    source=f"sample_historical_case:{ref}",
                    content=str(hist["summary"]),
                    provenance="sample_sandbox_seed",
                    verification_status=VerificationStatus.TOOL_VERIFIED.value,
                )
            )
            db.add(
                ClassificationHistory(
                    case_id=case.id,
                    previous_classification=CaseClassification.UNCLASSIFIED.value,
                    new_classification=str(hist["classification"]),
                    rationale=str(hist["summary"]),
                    supporting_evidence_ids_json="[]",
                    is_provisional=False,
                    confidence=0.95,
                    source="sample_sandbox_seed",
                )
            )
            created_cases += 1

    db.commit()
    return {"created_knowledge": created_knowledge, "created_cases": created_cases}
