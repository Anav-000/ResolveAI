# Collection Management Sandbox (Fictional Target System)

This directory contains the isolated fictional collection management application used by ResolveAI (**implemented in Phase 2**). All autonomous bug investigation, reproduction, test execution, and sandboxed patching operate strictly on **per-case copies** of this directory under `backend/workspaces/`, never against production or ResolveAI's own control-plane code.

## Directory Structure

- `collection_app/`
  - `config.py` — Timezone (`Asia/Kolkata`), calling hours (`08:00`–`19:00`), and `RESOLVEAI_EVAL_FAULT_INJECTION` reader (disabled by default).
  - `models.py` — SQLAlchemy 2.x models (`CustomerAccount`, `PaymentRecord`) using integer minor currency units (`amount_paise`) and `Decimal` INR helpers.
  - `database.py` — Deterministic synthetic seed (`SYNTHETIC_ACCOUNTS`, `SYNTHETIC_PAYMENTS` for `2026-12-11` and `2026-12-10`) and isolated `sandbox.db` initialization.
  - `logger.py` — Real structured JSON logger (`data/sandbox_app.log`).
  - `services/dashboard.py` — Collection dashboard summary (**contains intentional Bug A**: `included_statuses = ("settled", "reversed")` yielding INR `14,50,000.00` instead of INR `12,10,000.00`).
  - `services/payments.py` — Payment ledger listing with date/status/method filters.
  - `services/calling.py` — Fictional organizational outbound calling eligibility service (`08:00 <= local_time < 19:00` IST).
  - `services/reports.py` — Role-restricted collection reconciliation report (**contains intentional Bug B**: includes `pending` in `gross_settled_paise` and omits subtracting `refunded_paise` from `net_reconciled_paise`).
  - `api.py` — FastAPI sandbox sub-application (`/health`, `/dashboard/summary`, `/payments`, `/calling/eligibility`, `/reports/collection`, `/logs`, `/reset`).
- `tests/`
  - `test_payments.py` — Passes on baseline (verifies minor-unit totals: `121,000,000` settled, `24,000,000` reversed, `15,000,000` pending, `3,500,000` refunded paise).
  - `test_calling.py` — Passes on baseline (verifies `07:59`, `08:00`, `18:59`, `19:00`, `19:30` boundaries and role eligibility).
  - `test_dashboard.py` — Reproduces **Bug A** (`145000000 != 121000000` paise on baseline; passes once fixed).
  - `test_reports.py` — Reproduces **Bug B** (`1360000.00 != 1210000.00` gross and `1360000.00 != 1175000.00` net) plus `test_evaluation_only_fault_injection_gate` (skipped by default; fails with `[EVALUATION_ONLY_FAULT_INJECTION]` when `RESOLVEAI_EVAL_FAULT_INJECTION=true` is enabled for Scenario 5).

## Running Baseline Sandbox Tests Independently

```powershell
Set-Location sandbox
..\backend\.venv\Scripts\pytest.exe
```

Expected baseline result: `11 passed, 3 failed (Bug A + Bug B), 1 skipped (fault-injection gate)`.
