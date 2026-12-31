# Lifecycle evidence matrix

| Stage | Concrete evidence | Boundary |
| --- | --- | --- |
| Understand | Initial Task 01 requirements; README problem statement and AGENTS.md scope | A prompt is not proof of execution. |
| Plan | Task 03–04 security/schema requirements; docs/architecture.md | Original design rationale is not always recorded. |
| Build | Commits cef0f84, d1b7a62, 9724031, 819f88a, a68b61a, ac7697f, 2bd4ee9, 705f3a5, ed675d4 | Local commits alone do not prove a push. |
| Test | Backend and frontend tests; Task 08 report of 99/33 tests | Automated, mocked and user-reported evidence differ. |
| Review | Task 02B health fix; Task 04A socket review; Task 05C notification review | Not a formal audit or pull-request review. |
| Document | README.md, AGENTS.md, architecture and submission docs; af2ab70 | Not proof of contest-rule compliance. |
| Ship | Compose configuration, migrations, Task 08 local deployment and remote tag lookup | Tags observed at af2ab70; release-page publication and public deployment unverified. |
| Automate | Scheduler, retention, incident transitions, CI workflow and startup migrations | Project automation is not evidence of scheduled Codex automation or a completed remote CI run. |

## Judging criteria mapping

The following criteria and weights were supplied by the project owner; the official form has not been independently verified.

| Criterion | Evidence | Status |
| --- | --- | --- |
| Lifecycle coverage and depth (30) | Eight stages above and evidence pack | Documented |
| Codex capability use and fit (25) | Evidence pack capabilities and conversation export | Documented |
| Model and reasoning-effort discipline (20) | Session index and recorded context table | Partial; rationale and per-message attribution unavailable |
| Working result and engineering craft (15) | Task 08 automated and local verification | Partial; public release page unverified |
| Problem worth solving and originality (10) | README problem statement and submission brief | Documented; no unsupported uniqueness claim |
