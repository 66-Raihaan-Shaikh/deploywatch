# Lifecycle evidence matrix

| Stage | Concrete evidence | Boundary |
| --- | --- | --- |
| Understand | Initial Task 01 requirements; README problem statement and AGENTS.md scope | A prompt is not proof of execution. |
| Plan | Task 03–04 security/schema requirements; docs/architecture.md | Original design rationale is not always recorded. |
| Build | Earlier implementation commits and `6207d24` read-only synthetic cloud demo | Local commits alone do not prove a deployment. |
| Test | Task 08 reported 99/33 tests; later cloud implementation reported 103 backend and 34 frontend tests, image build and isolated migration/seed tests | Historical reports; not rerun for this evidence update. |
| Review | Task 02B health fix; Task 04A socket review; Task 05C notification review; read-only demo restrictions | Not a formal audit or pull-request review. |
| Document | README.md, AGENTS.md, architecture and submission docs; af2ab70 | Not proof of contest-rule compliance. |
| Ship | Compose local deployment; Render demo at `https://deploywatch-demo-qr8e.onrender.com`; public readiness response observed in this evidence update | Owner supplied deployment commit and hosting details; no independent dashboard or write test. |
| Automate | Scheduler, retention, incident transitions, CI workflow and startup migrations; hosted monitoring and scheduling reported disabled | Project automation is not evidence of scheduled Codex automation or a completed remote CI run. |

## Judging criteria mapping

The following criteria and weights were supplied by the project owner; the official form has not been independently verified.

| Criterion | Evidence | Status |
| --- | --- | --- |
| Lifecycle coverage and depth (30) | Eight stages above and evidence pack | Documented |
| Codex capability use and fit (25) | Evidence pack capabilities and conversation export | Documented |
| Model and reasoning-effort discipline (20) | Session index and recorded context table | Partial; rationale and per-message attribution unavailable |
| Working result and engineering craft (15) | Historical 103/34 reports, local smoke tests and public readiness observation | Partial; cloud write checks and platform settings owner-reported |
| Problem worth solving and originality (10) | README problem statement and submission brief | Documented; no unsupported uniqueness claim |
