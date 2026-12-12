# Architecture Decision Log

## ADR-001: Modular Monolith over Microservices
- **Status**: Accepted (Phase 0)
- **Context**: ResolveAI requires coordinated persistence across conversations, agent runs, PRDs, approvals, and sandbox investigations, with a tight delivery timeline and local/Docker reproducibility.
- **Alternatives Considered**:
  1. Separate microservices (Auth, Agent Runner, PRD Service, Sandbox Runner).
  2. Modular monolith with strict package boundaries (`api/`, `services/`, `agent/`, `tools/`, `repositories/`).
- **Selected Approach**: Modular monolith in FastAPI.
- **Rejected & Reasoning**: Microservices introduce distributed transaction headaches, network serialization overhead, and multi-container debugging complexity unnecessary for MVP scale. Package boundaries keep future extraction straightforward.

## ADR-002: SQLite + SQLAlchemy 2.x + Alembic for MVP Persistence
- **Status**: Accepted (Phase 0)
- **Context**: Needed zero-config relational persistence with strict foreign keys, migrations, and easy switchability to PostgreSQL later.
- **Alternatives Considered**:
  1. In-memory dictionaries / JSON files.
  2. PostgreSQL-only container setup.
  3. SQLite with SQLAlchemy 2.x ORM and Alembic (`render_as_batch=True`).
- **Selected Approach**: SQLite with WAL mode and `PRAGMA foreign_keys=ON`, managed via Alembic.
- **Rejected & Reasoning**: In-memory/JSON lacks transactional integrity and schema migrations; requiring PostgreSQL upfront adds friction to fast local testing while SQLAlchemy 2.x + Alembic preserves a clean upgrade path.

## ADR-003: Custom Lightweight Tool-Calling Agent Loop over Heavy Agent Frameworks
- **Status**: Accepted (Phase 0, implemented in Phase 1)
- **Context**: Need deterministic loop bounds, transparent token/latency tracking, strict RBAC/approval checks, and zero opaque prompt magic.
- **Alternatives Considered**:
  1. LangChain / CrewAI / AutoGen abstractions.
  2. Custom Python orchestrator wrapping a configurable Gemini provider interface with Pydantic-validated tool schemas.
- **Selected Approach**: Custom lightweight orchestrator.
- **Rejected & Reasoning**: Heavy frameworks obscure control flow, complicate deterministic safety enforcement, and create brittle dependency surfaces.

## ADR-004: Standardized API Envelope and Real Readiness Probe
- **Status**: Accepted (Phase 0)
- **Context**: Frontend and automated evaluators must clearly distinguish live backend readiness, database outages, and validation errors.
- **Selected Approach**: Uniform `ApiResponse` (`status`, `data`, `error`, `meta`) with `X-Request-ID` propagation and `/api/v1/health/ready` running `SELECT 1` (returning `503` on failure).
- **Rejected & Reasoning**: Returning static `200 OK` from readiness endpoints masks database or migration failures.

## ADR-005: Explicit Unimplemented Module Labeling in Frontend
- **Status**: Accepted (Phase 0)
- **Context**: Phase 0 establishes the frontend shell before workflow endpoints exist.
- **Selected Approach**: Navigation tabs for Phases 1–6 remain visible with explicit `Planned (Phase X)` badges and informational placeholders rather than mocked chats or fake metrics.
- **Rejected & Reasoning**: Hardcoded demo widgets violate integrity guidelines and blur actual execution results vs. stubs.
