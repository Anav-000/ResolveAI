# Known Limitations (Phase 1)

This document accurately reflects current capabilities and boundaries at the end of **Phase 1**:

1. **Workflow Modules Scheduled for Phases 2–6**:
   - **Engineering Sandbox (`Phase 2`)**: Code inspection, bug reproduction, sandbox patching, real test execution, GitHub PR creation, and engineering escalation are not implemented yet. Bug requests stop at `ready_for_investigation` once sufficient context is gathered.
   - **Product Requirements & Approvals (`Phase 3`)**: Versioned PRDs, stakeholder conflict detection/resolution, approval workflows, and engineering ticket generation are not implemented yet. Product requests stop at `ready_for_product_planning`.
   - **Follow-ups, Full Knowledge Conflict Governance & Auth (`Phase 4`)**: Follow-up scheduling, reopening automation, and knowledge version conflict resolution are scheduled for Phase 4.
   - **Evaluations (`Phase 6`) & Docker (`Phase 7`)**: Formal behavioural dataset runners and Docker deployment files are scheduled for Phases 6–7.

2. **Temporary Authentication & Identity Limitation**:
   - Full user login, JWT/session authentication, and per-user RBAC are scheduled for Phase 4.
   - In Phase 1, the API uses a trusted server-side development actor (`DEV_USER_EMAIL`, `DEV_USER_ROLE` in settings) and enforces `ROLE_PERMISSIONS` at tool boundaries. Client request bodies cannot supply or override actor roles.

3. **MVP Knowledge Retrieval Mechanism**:
   - `search_knowledge` and `search_similar_cases` use SQLite lexical token/tag scoring and phrase bonuses rather than semantic vector embeddings. Queries with zero shared keywords/tags will not match semantically related documents.

4. **Sample Sandbox Knowledge**:
   - Seeded records in `knowledge_records` and historical cases `RAI-0001` / `RAI-0002` are fictional sample sandbox data (flagged `is_sample_sandbox=True`) for demonstration and testing. In particular, the 7 PM outbound calling restriction is an organization-specific sample policy, not a universal legal assertion.

5. **Gemini API Rate Limits**:
   - Rapid bursts of multi-turn tool-calling requests against a free-tier Gemini API key can hit upstream RPM/TPM limits (`PROVIDER_RATE_LIMITED`). ResolveAI handles this safely via bounded retries, preserved case/message state, and explicit UI/API Retry controls.
