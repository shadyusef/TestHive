# Roadmap

Goal: hand TestHive a product's business requirements early, and get back, with a human approval at every step:
analysis and gaps -> approved requirements -> reviewed test cases (Excel) -> tool advice -> a maintainable automation
project (API, web, mobile) -> executed runs with evidence -> bug and test reports in interactive HTML, readable by managers.

Each phase ends with selftest coverage.

| Phase | Content | Status |
|---|---|---|
| 0 | Stage gates and approval log, common run format, masking (text + screenshots, Arabic + English), Windows launcher | Done (v0.2.0) |
| 1 | Business analysis: read text, PDF, Word, Excel, images, Swagger; explore a built web app (URL) or Android app (APK); `business-analyst` agent; requirements and gap registers; Excel Q&A loop; approval gate and baselines; benchmark with planted gaps | Done (v0.3.0) |
| 1b | Jira / Azure DevOps / Figma connectors (read, then write-back) | When access is provided; samples only until then |
| 2 | Test design: cases traced to the approved requirements, design techniques, risk-based priority, tags, AI pre-review, Excel review and re-import, cases added by hand or on request, stage reopen and change impact; benchmark with 46 expert conditions | Done (v0.4.0) |
| 2b | TestHive Studio lite: local web page to see stage status, answer gaps, approve stages, open the workbooks (for people who do not use a terminal) | Done (v0.5.0) |
| 2c | Studio setup and intake: first-opening project setup, new module, document and APK upload, masking review, read the documents, sources with versions, readiness for automation | Done (v0.6.0) |
| 2d | Run the agents from Studio: Run buttons, live job panel, Stop, Activity log, one job per module, web exploration button; recorded stand-in for free demos and CI | Done (v0.7.0) |
| 2e | Hardening before phase 3: view, remove and restore documents with a change history; archive and restore modules; approved design read-only; changes after approval shown in Next; page addresses and requirement links; demos clean up; unit tests; browser click-throughs in CI | Done (v0.8.0) |
| 2f | Studio design for the two stages: sidebar with every module, module header with the next step and a stage track, requirements and test-case screens with summary rows, review switch, phone layout, dark theme, fonts kept offline; answers read-only after the analysis approval | Done (v0.9.0) |
| 2g | Studio on its own for colleagues: a single Studio program (Windows) built by CI, review mode without Claude Code, a hand-off guide; projects shared through a git repository, Excel review packs for reviewers who install nothing | Done (v0.10.0) |
| 3 | Tool advice for functional tests: decision matrix per test type (Web UI, API, Android, iOS) from the approved design, weights and team skills, the human's choice with a reason, approval and baseline; Tools tab in Studio; Windows only from here on | Done (v0.11.0) |
| 3b | Tool advice for non-functional tests: accessibility, security, performance | Not planned (owner decision, 2026-10-24) |
| 4a | Automation: test project for the approved tools (Playwright, Postman + Newman, Maestro), one placeholder per case with its steps and tags, run by tag and environment, unique test data, engineers from Studio, stability proof, gate and baseline; Automation tab | Done (v0.12.0) |
| 4b | Contract tests from the OpenAPI spec; E2E journeys across web and API with shared steps | Done (v0.13.0) |
| 5a | Execution: test cycles per environment, results by hand and from the runs, run picker (type, suite, environment), video, screenshots and traces, API request/response logs, retest after a fix, flaky quarantine, gate and baseline; Execution tab | Done (v0.14.0) |
| 5b | Run targets: local browsers and Android devices, BrowserStack browsers (Playwright) and real devices (Maestro), picked per run and recorded with it | Done (v0.15.0) |
| 5c | BrowserStack Local (a tunnel to test environments that are not on the internet), several targets in one run | Not planned (owner decision, 2026-10-24) |
| 6a | Reporting: bug register, one HTML test report (management summary with a Go / No-go suggestion, results, requirements covered, trends, cost per stage), the signed decision, gate and baseline; Reports tab | Done (v0.16.0) |
| 6b | Write-back to Jira / Azure DevOps: bugs become issues, their status comes back | Replaced by 9f (owner decision, 2026-12-25) |
| 7 | More Studio: the agents' questions answered in the browser (Allow once / Deny, signed; through Claude Code's permission prompt tool), Android exploration from Studio with the screens shown | Done (v0.17.0) |
| 7b | Studio split off into its own folder with its own copy of the stage rules; TestHive runs without it | Done (v0.18.0) |
| 9a | The 11 reviewed agents live: `test-executor` and `test-case-publisher` added, `test-designer` renamed, `prod-safe` tag | Done (v0.20.0) |
| 9b | Shared data file per environment, an account per role, environment check, production block | Done (v0.22.0) |
| 9c | Manual execution on web, API and Android with step evidence; a person confirms each result | Done (v0.23.0) |
| 9d | Manual, Automated and Final reports in the Allure style | Done (v0.24.0) |
| 9e | Test cases to Azure DevOps or Jira: export, then direct sending | Done (v0.25.0), against pretend servers; first real import to be confirmed |
| 9f | Bugs to Azure DevOps or Jira: export, then direct sending (replaces 6b) | Done (v0.25.0), the same |
| 8 | Scale: scheduled CI runs, team roles, notifications, device farms, iOS on a Mac | Not planned (owner decision, 2026-10-24) |

Owner decisions that shape the design: all input types plus a "no tools, one folder" mode; Excel export with human
edits before approval; one user now, team later; Arabic in scope, masking optional; template stays public (projects
made from it should be private); real devices and BrowserStack.
