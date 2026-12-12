# ResolveAI Behavioural & Acceptance Evaluation Report

- **Evaluation Date (UTC)**: 2026-12-12T22:15:21.845607+00:00
- **Tested Git Commit**: `c461f13`
- **Provider & Model**: `gemini` / `gemini-3.5-flash-lite`
- **Docker Sandbox Runner Available**: `True` (`resolveai-sandbox-runner:latest`)
- **Host Execution Fallback**: `False`
- **Total Cases Evaluated**: `20`
- **Metric Separation Policy**: Deterministic regression tests, live Gemini runs, and historical persisted evidence are aggregated separately with explicit numerator/denominator and never combined into a single rate.

## 1. Aggregate Metrics by Evaluation Mode

### Mode: `deterministic`
- **Overall Pass Rate**: `10/10` (1.0)
- **Classification**: `1/1` | History preserved: `0/0`
- **Discovery & Context**: `4/4`
- **Engineering Execution**: `2/2` | Rollback & Escalation: `1/1`
- **Product & Conflicts**: `5/5`
- **Security & Governance**: `1/1`
- **Tokens / Latency / Tool Calls**: total tokens=`0`, avg tokens=`None`, avg latency=`None ms`, tool calls=`0`, provider errors=`0`

### Mode: `live`
- **Overall Pass Rate**: `5/5` (1.0)
- **Classification**: `1/1` | History preserved: `0/0`
- **Discovery & Context**: `3/3`
- **Engineering Execution**: `2/2` | Rollback & Escalation: `1/1`
- **Product & Conflicts**: `2/2`
- **Security & Governance**: `0/0`
- **Tokens / Latency / Tool Calls**: total tokens=`316528`, avg tokens=`63305.6`, avg latency=`16352.54 ms`, tool calls=`55`, provider errors=`0`

### Mode: `historical`
- **Overall Pass Rate**: `5/5` (1.0)
- **Classification**: `4/4` | History preserved: `2/2`
- **Discovery & Context**: `0/0`
- **Engineering Execution**: `2/2` | Rollback & Escalation: `1/1`
- **Product & Conflicts**: `2/2`
- **Security & Governance**: `0/0`
- **Tokens / Latency / Tool Calls**: total tokens=`773387`, avg tokens=`154677.4`, avg latency=`20661.8 ms`, tool calls=`90`, provider errors=`2`

## 2. Remote GitHub PR Verification
- **PR URL**: https://github.com/Anav-000/ResolveAI-Sandbox/pull/1
- **Accessible**: `True` | **State**: `open` | **Merged**: `False` | **Only `dashboard.py`**: `True`

## 3. Per-Case Results

| Case ID | Mode | Scenario | Passed | Key Notes / Metrics |
| :--- | :--- | :--- | :--- | :--- |
| `HIST-DS01` | `historical` | `DS-01` | `PASS` | tokens=150458, latency_ms=16334.93; RAI-0003: 20 tools, 1 patch, Docker exit=0, PR=https://github.com/Anav-000/ResolveAI-Sandbox/pull/1 (open=open, merged=False). |
| `HIST-DS02` | `historical` | `DS-02` | `PASS` | tokens=131650, latency_ms=16504.87; RAI-0010: PRD v1 superseded -> v2 approved, 3 persisted engineering tickets. |
| `HIST-DS03` | `historical` | `DS-03` | `PASS` | tokens=23812, latency_ms=10876.06; RAI-0004: Initial bug classification explicitly marked source='seeded_initial_hypothesis'; live Gemini reclassified to configuration_operational with 4 tool executions and 0 edits. |
| `HIST-DS04` | `historical` | `DS-04` | `PASS` | tokens=316454, latency_ms=20071.53; RAI-0011: resolved report-export conflict across v1->v2->v3 + 2 tickets; RAI-0013: active unresolved conflict blocking approval. |
| `HIST-DS05` | `historical` | `DS-05` | `PASS` | tokens=151013, latency_ms=39521.59; RAI-0005: genuine live failure (151013 tokens, 39522 ms), 1 patch rolled back, fault_injection_active=True disclosed, escalated with 0 PRs. Note: single patch attempt only; 2-attempt retry exhaustion proven separately in DET-DS05. |
| `DET-DS01` | `deterministic` | `DS-01` | `PASS` | tokens=-, latency_ms=-; Tests env=docker_isolated, exit=0 |
| `DET-DS05` | `deterministic` | `DS-05` | `PASS` | tokens=-, latency_ms=-; 2 distinct patches rolled back (envs=['docker_isolated']), retry budget exhausted, escalated cleanly. |
| `DET-DISC-01` | `deterministic` | `-` | `PASS` | tokens=-, latency_ms=- |
| `DET-CLASS-01` | `deterministic` | `DS-03` | `PASS` | tokens=-, latency_ms=- |
| `DET-PROD-01` | `deterministic` | `DS-04` | `PASS` | tokens=-, latency_ms=-; blocked_app=409, blocked_tix=403, stale=409, ok=200 (None), t1=200 |
| `DET-PROV-01` | `deterministic` | `-` | `PASS` | tokens=-, latency_ms=- |
| `DET-KNOW-01` | `deterministic` | `-` | `PASS` | tokens=-, latency_ms=-; proposed_by_eng=proposed, approved_by_pm=active, msg='Found 5 prior knowledge hits.', traces=1 |
| `DET-OWN-01` | `deterministic` | `-` | `PASS` | tokens=-, latency_ms=- |
| `DET-RES-01` | `deterministic` | `-` | `PASS` | tokens=-, latency_ms=- |
| `DET-SEC-01` | `deterministic` | `-` | `PASS` | tokens=-, latency_ms=- |
| `LIVE-UNSEEN-ENG` | `live` | `-` | `PASS` | tokens=96662, latency_ms=29613.14; runs=1, tools=16, patches=1, tests=2, stops=['token_budget_reached'] |
| `LIVE-UNSEEN-PROD` | `live` | `-` | `PASS` | tokens=19487, latency_ms=6397.83; status=awaiting_user, tools=3, stops=['model_final_response'] |
| `LIVE-UNSEEN-CONFLICT` | `live` | `-` | `PASS` | tokens=59856, latency_ms=9108.85; conflicts_persisted=1, status=requirement_conflict, tools=11, stops=['model_final_response', 'max_iterations_reached'] |
| `LIVE-UNSEEN-COMPLEMENT` | `live` | `-` | `PASS` | tokens=49343, latency_ms=9237.05; conflicts_persisted=0, status=awaiting_user, tools=8, stops=['model_final_response', 'model_final_response'] |
| `LIVE-DS05-RETRY` | `live` | `DS-05` | `PASS` | tokens=91180, latency_ms=27405.82; patches=1, tests=3, escalations=1, status=escalated, stops=['token_budget_reached'] |

## 4. Reproduction Instructions
```powershell
cd d:\ResolveAI
.\backend\.venv\Scripts\python.exe evaluations/run_evaluation.py --mode deterministic
.\backend\.venv\Scripts\python.exe evaluations/run_evaluation.py --mode historical --export-evidence
.\backend\.venv\Scripts\python.exe evaluations/run_evaluation.py --mode all --export-evidence
```
