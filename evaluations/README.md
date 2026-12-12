# ResolveAI Evaluation Suite

This directory provides the executable behavioural, security, governance, and mandatory scenario acceptance harness implemented in **Phase 6**.

## Directory Structure

- `dataset.json` — 20 structured evaluation cases spanning **5 historical persisted demonstrations**, **10 deterministic integration/security regressions**, and **5 live Gemini (`gemini-3.5-flash-lite`) unseen & retry evaluations**. Synthetic data only; never injected into production agent prompts.
- `rubrics.py` — Typed per-case rubrics and strictly separated aggregate metric calculators (`deterministic`, `live`, and `historical` rates are always reported independently with explicit `numerator / denominator`).
- `run_evaluation.py` — CLI evaluation runner interacting directly with FastAPI routes, SQLAlchemy models, the bounded agent orchestrator, and `docker_isolated` sandbox tests.
- `results/` — Generated machine-readable and Markdown evaluation reports:
  - `summary.json` — Non-conflated aggregate metrics, environment posture, and remote GitHub PR `#1` verification.
  - `detailed_results.json` — Per-case checks, token/latency telemetry, and stop reasons.
  - `persisted_demo_evidence.json` — Sanitized historical execution export from `backend/resolveai.db` (`RAI-0003`, `RAI-0004`, `RAI-0005`, `RAI-0010`, `RAI-0011`, `RAI-0013`; zero secrets, passwords, or session tokens).
  - `evaluation_report.md` — Human-readable Phase 6 acceptance evaluation report.

## Running Evaluations

Run from the repository root (`d:\ResolveAI`) using the backend virtual environment:

```powershell
# 1. Deterministic regression & security evaluation (uses DeterministicFakeProvider + isolated Docker when available)
.\backend\.venv\Scripts\python.exe evaluations/run_evaluation.py --mode deterministic

# 2. Audit persisted genuine demonstration cases & export sanitized evidence + verify remote PR #1
.\backend\.venv\Scripts\python.exe evaluations/run_evaluation.py --mode historical --export-evidence

# 3. Live unseen behavioural & Scenario 5 retry evaluation (requires GEMINI_API_KEY in backend/.env)
.\backend\.venv\Scripts\python.exe evaluations/run_evaluation.py --mode live --live-cooldown 20

# 4. Run a single case cleanly
.\backend\.venv\Scripts\python.exe evaluations/run_evaluation.py --case DET-DS05

# 5. Full Phase 6 acceptance run across all 3 modes
.\backend\.venv\Scripts\python.exe evaluations/run_evaluation.py --mode all --export-evidence --live-cooldown 20
```

## Security & Artifact Hygiene

- Evaluation runs execute against isolated temporary SQLite databases (`tempfile.TemporaryDirectory`) and isolated per-case workspace directories; `backend/resolveai.db` is opened read-only solely for `historical` evidence auditing.
- Zero API keys, bearer tokens, signing secrets, or raw passwords are written to `evaluations/results/`.
- Candidate sandbox tests inside Docker run with `--network=none`, `--cap-drop=ALL`, non-root user, and `SANDBOX_ALLOW_HOST_SUBPROCESS_FALLBACK=false` by default.
