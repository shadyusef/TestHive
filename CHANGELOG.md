# Changelog

Versions follow `MAJOR.MINOR.PATCH`. The current version is in `VERSION`.

## 0.25.1 (2026-12-26)
Found by a full trial, from the requirements to the final report, on a made-up shop with a planted bug:
- `cycle check` names the environment when a result is missing (`run the web tests with --env uat`).
- `test-cases/links.csv` can only be changed by `publish-cases`; the README no longer says the publisher's script is missing.
- README, QUICKSTART and the diagram describe TestHive alone, without the separate Studio; the diagram shows every agent.
- The self-test also passes in a folder that has a `.env`.

## 0.25.0 (2026-12-26)
- `publish-cases`: approved cases to Azure Test Plans, Jira with Xray Cloud or Zephyr Scale Cloud. A preview first, then sending with the preview's code and the name of who approved it; each case is read back. Cases changed there are conflicts, nothing is overwritten or deleted, and a stop half way makes no copies. Or a file to import (`--export`), and `--link` to learn the new IDs.
- `send-bugs`: open bugs to Azure Boards or Jira, with their evidence and links to the published cases; the same preview and approval, or a file.
- Accounts are in `.env` (`AZURE_*`, `JIRA_*`, `XRAY_*`, `ZEPHYR_*`) and are not passed to tests. Claude Code asks before every real sending.
- Tested against pretend servers built from the tools' documentation, not yet against a real Azure or Jira: start with one case and one bug.

## 0.24.0 (2026-12-26)
- `report <MODULE>` builds three interactive HTML files: a Manual and an Automated Allure report (steps, screenshots, requests, earlier attempts) and one Final report in the same style. The type is in the title, and the totals of the first two add up to the final one. `report manual|automated <MODULE>` works while the cycle is still running.
- The Final report has tabs for cases, bugs, requirements, what was not tested and the risks, and the details; cases can be filtered by result, priority and text.
- Allure's own page calls Google Analytics; TestHive removes that, and the reports may load nothing from the network.
- `cycle start --version "<build>"`. `setup` installs Allure (it needs Node 22.18 or newer).
- TestHive Studio needs the new script hash of the Final report to show its tabs and filters.

## 0.23.0 (2026-12-26)
- Manual cases can be run step by step by `test-executor` on web (`step-web`: a real browser that stays open between actions), API (`step-api`) and Android (`step-android`), on the environment of the test cycle, with a screenshot or the request and response of each step. Passwords and tokens are used by name and never shown.
- `manual-result`: what is left to run, the results proposed with their evidence, and a person's `confirm` or `reject` of each. A Passed needs evidence for every expected result; a Failed needs two runs.
- Bugs keep the version, data and frequency, may point to the evidence of a manual run, and may be found outside the cases (`--no-case`).
- `explore-android` can `scroll` and `open` an app without clearing its data.

## 0.22.0 (2026-12-26)
- One data file per environment, `test-data/<env>.csv`, with the same `DATA-NNN` rows in each. Web, API and mobile tests read it, so one test runs on every environment without a change. Dates and unique values are worked out per run. `check-data` checks the files together.
- An account per role: `TEST_<ROLE>_USER`, `_PASSWORD`, `_TOKEN`.
- **Changed:** a run on `.env.<name>` no longer borrows addresses, app IDs or `TEST_*` values from `.env`: a missing one stops the run and is named. An environment without its file stops too.
- Production is blocked by the run scripts: a run needs `--asked-by`, and only cases tagged `prod-safe`, or approved with `prod-approve` in the last 24 hours, run. Contract tests, `stable` and `prove-fail` never run there.
- New `check-env <MODULE> --env <name>`: settings, addresses, app version, accounts and the data the cases need. `run-mobile` takes `--ids`, `retest` takes `mobile`, `explore-web` takes `--env`.
- Existing projects: delete `web/fixtures/testhive.ts` and run `scaffold` again to get `data.get`.

## 0.21.0 (2026-12-25)
- New `prove-fail web|api|mobile <MODULE>`: reverses each check of a written test in a temporary copy and expects a failure. `check-automation --for-approval` needs this proof for web, API and mobile tests, next to the 3 stable runs. It shows that a check runs and can fail, not that it checks the right thing. Fixed: `explore-android snap` failed in Git Bash on Windows.

## 0.20.2 (2026-12-25)
- `test-designer` rates risk per case (so fewer cases come out P0), writes cases that stand alone, adds only the cases a review asks for and always reports the P0 share.
- `check-design` warns about a case that refers to another case, and when P0 is over 30%.
- `run-web`, `run-api`, `run-mobile` and `stable` take `--env <name>` (and `stable` takes `--tag`), so agents no longer put variables before a command, which asked for permission every time.
- Agents run one `bash scripts/...` command at a time and write no programs of their own; `test-executor` always writes its list of cases; `testhive-lead` runs agents in the foreground.

## 0.20.1 (2026-12-25)
- `business-analyst` writes no programs of its own, explores in more than one session and asks one thing per question.
- `explore-web` takes `--values <file.json>` to try chosen values, and reports values in the address only when it saw them there (a form without a method is no longer called GET).
- `check-analysis` refuses a module known only from the product with fewer than two recorded sessions, and warns about questions that ask two things.

## 0.20.0 (2026-12-25)
- All 11 agents have reviewed descriptions. New: `test-executor` (runs approved manual cases with evidence and proposes results a person confirms) and `test-case-publisher` (Azure DevOps and Jira), with `/th-execute` and `/th-publish`.
- `manual-tester` is now `test-designer`, and `/th-manual` is `/th-design` (`th manual` is `th design`). In an existing project, copy the new agents and commands and delete `manual-tester.md` and `th-manual.md`. Old agent runs still count in the report's cost.
- Not available yet, and named so in the agents: publishing cases and sending bugs to Azure or Jira, shared data files per environment, the environment check, web and API steps for test-executor, and separate Manual and Automated reports in the Allure style.
- New tag `prod-safe` for cases that only read data or log in. Agents test on a test environment; production only when a person asks for that run, and only these cases. This is a rule for the agents: the run scripts do not check it yet.
- The Lead has clear steps per stage, sends failed work back once and then asks you, and starts one agent for a small task. The reviewer also checks requirements, manual results, data, bugs and reports.
- TestHive Studio still uses the old agent name and tags: update its copy before using it with this version.

## 0.19.0 (2026-12-25)
- The demos are gone: `demo/`, the `/rerecord-demo` skill and their steps in the selftest and CI. TestHive holds only the tool itself.
- The made-up sample files the selftest reads moved to `tests/fixtures/`.
- No automated check runs real Playwright, Newman or BrowserStack tests any more: check a change there on a real project. `score-analysis` and `score-design` stay; you bring your own key.

## 0.18.0 (2026-12-25)
- Studio is separate: the page, its server and program, its demos (phase 2b, 2c, 2d, 7), its security reviewer and `.\hive studio` moved to TestHive Studio's own folder, with the full history and its own copy of the stage rules. A rule changed here must be copied there too.
- TestHive runs without it: everything is done with the scripts, the agents and the Excel workbooks, on the same files as before. Projects need no change.
- The automation, targets, execution and reporting demos and unit tests now check through the scripts what they checked through Studio (`--check`).
- `intake.py` only creates a project's files (`init-project`); uploads and the document history were Studio's.

## 0.17.1 (2026-10-24)
- Studio has one mode: Review mode is gone. The Run and Explore buttons always show; when Claude Code or Git Bash is missing, a note at the top names it with the install command and **Check again**, and Run is refused with the same words.
- Fix: the Studio program, double-clicked, opened in Review mode on PCs with Git installed, because Windows' PATH has `Git\cmd` but not `bash`. Studio now finds Git Bash as `hive.cmd` does (next to `git.exe`, then `Program Files\Git`, then `LocalAppData\Programs\Git`) and passes it to the agents' hooks (`TH_BASH`).
- Fix: a module with only a web address or APK showed "Analyse the documents" in the job list while its button said "Analyse the built product"; both now say "Analyse the built product".

## 0.17.0 (2026-10-24)
- Phase 7a, the agents' questions in Studio: an agent started from Studio no longer just fails when it wants something its rules do not allow. Claude Code asks TestHive (`--permission-prompt-tool`, served by `scripts/lib/ask.py`, a small MCP server; nothing installed), and the job panel shows the question with the full command or file: **Allow once** or **Deny**, with a note to the agent, signed. No answer in 10 minutes (`TH_ASK_MINUTES`) is a No. Deny rules, the hooks and the blocked commands still apply before any question; agents cannot write the answers (the hook protects `runs/agents/`). Questions and answers are kept in the job's folder and its log.
- Phase 7b, Android exploration from Studio: **Explore the app** in Sources (after uploading the APK) starts the analyst on the Android device you pick from those adb sees; it installs the app (`explore-android.sh ... packages` finds it) and walks its screens. Sources shows the recorded screens and the report.
- New demo `demo/phase7/run.sh` (recorded agents: one asks twice, the person allows and denies; one explores two screens on a stand-in device), in the selftest and CI.
- Roadmap: 3b, 5c, 6b and 8 are not planned (owner decision); the roadmap is complete.

## 0.16.0 (2026-10-24)
- Phase 6a, reporting: one bug register for the project, `reports/bugs.csv` (`bug add | status | list`, or Studio's new **Reports** tab; **Report a bug** on a failed case in the Execution tab fills it in). A person's report links the bug to the failed tests of the open cycle; marking it Fixed asks for their retest. The defect-triage agent writes its bugs there instead of `reports/BUG_REPORT.md`.
- `report <MODULE>`: one self-contained HTML test report of the approved test cycle (opens offline, prints to PDF): TestHive's Go / No-go suggestion with its reasons and the risks to accept, the results, the bugs, the requirements that passed or fail, the pass rate per cycle and per run, small failure screenshots, and the agents' cost per stage. Studio opens it sandboxed.
- The reporting stage: a named person decides Go or No-go with the reason (`report decide`; Go is refused with an open Blocker); the decision goes stale when the bugs or the cycle change; approval freezes the report, the register and the decision in `reporting/baseline/<MODULE>/v<n>/`. Every stage of a module can now be approved.
- New demo `demo/phase6/run.sh`: the phase 5 cycle (its bugs now in the register), then the report (TestHive suggests No-go), a late change that makes it stale, the product owner's Go with the reason, and the sign-off (also in the selftest and CI, where it replaces the phase 5 step).
- `init-project` creates the empty register; the `guard_records` hook protects `reporting/`, `reports/bugs.csv` and the reports (only the scripts write them; the report's checksum is kept in `reporting/<MODULE>/built.json`, and its one script is the only one its CSP allows); `bug add` accepts only cases of the approved design; `cycle fixed` (and Studio's Mark fixed) also marks the register's bug Fixed.

## 0.15.0 (2026-10-24)
- Phase 5b, run targets: `targets.json` (default `templates/targets.json`) names where tests run: local Edge or Chrome, an Android device on this PC, BrowserStack browsers and BrowserStack real Android and iOS devices. `run-web` and `run-mobile` take `--target <name>` (and a local device ID); each run records its target; Studio's Run picker offers the targets and the Android devices adb sees; `targets` lists them.
- BrowserStack web: the Playwright tests connect to BrowserStack's browsers as they are (no SDK, nothing installed); the session link is kept with each test. BrowserStack mobile: `scripts/lib/browserstack.py` uploads the app and the module's flows, starts the build on the device, waits and writes the results as junit with each flow's video link, so cycles and the gate work as before.
- The keys (`BROWSERSTACK_USERNAME`, `BROWSERSTACK_ACCESS_KEY`) stay in `.env`: they go only to BrowserStack (or a local stand-in on 127.0.0.1), never on a command line, into a run or to the page; Studio only says whether they are set. `run-mobile` no longer passes them (or any `BROWSERSTACK_` value) to local Maestro runs.
- New demo `demo/phase5b/run.sh`: the same smoke tests on local Edge and on a remote browser, and two flows on a BrowserStack device, with local stand-ins for BrowserStack and made-up keys (also in the selftest and CI). Not checked against the real BrowserStack service yet.

## 0.14.0 (2026-10-24)
- Phase 5a, execution: once the automation is approved, `cycle start <MODULE> "<name>" --env <name>` (or Studio's new **Execution** tab) starts a test cycle on one environment. Every functional case of the approved design gets its result in it: automated cases from the runs on that environment since the cycle started, the others recorded by hand (Passed, Failed with its bug, Blocked with a note), signed.
- Bugs: a failed automated test is linked to its bug (`cycle bug`); a bug marked fixed (`cycle fixed`) makes its cases due for a retest, and `retest web|api <MODULE>` reruns only those (`run-web` and `run-api` take `--ids`). A test that passed and failed with no fix in between is flaky and blocks the cycle until it is fixed or quarantined with a reason (it keeps running).
- The execution stage is approved on the cycle's results (`cycle check --for-approval`), recorded in `execution/baseline/<MODULE>/v<n>/`; the cycle is frozen while it waits for approval and after it.
- Evidence: a failed web test keeps its video (new), screenshot and trace; every API request keeps a text log of the request, the response and its checks, with Authorization, cookies and secret-looking fields masked. Studio opens them from the run.
- Run picker: Studio's Run (Automation tab) picks the environment from the project's `.env.<name>` files (names only); the cycle's runs use the cycle's environment.
- New demo `demo/phase5/run.sh`: build 1.0 of the stand-in app has a planted bug and a flaky resend; the cycle finds both, the tester records the cases run by hand, build 1.0.1 fixes the bug, the failure is retested and the cycle approved (also in the selftest and CI).
- Fixes: the phase 4b token change had not applied (`TEST_API_TOKEN` was still on Newman's command line); the demos no longer copy your `.env.<name>` files into their temporary folder.

## 0.13.0 (2026-10-24)
- Phase 4b, contract tests: with Postman + Newman approved and an OpenAPI spec among the module's sources, `scaffold` (or `contract <MODULE>`) builds `api/collections/<MODULE>.contract.postman_collection.json`, one request per endpoint that checks the status is one the spec lists and the JSON body matches the spec's schema. No agent and no test data: request values come from the spec's examples. The collection remembers the spec's checksum, so a changed spec makes it stale until it is rebuilt. Run it with `run-api <MODULE> --contract` (bearer-protected endpoints get `TEST_API_TOKEN` from `.env`, passed to Newman in a temporary file, not on the command line). Spec paths that are not plain paths are skipped.
- The gate needs the contract tests current and run since they were built; an endpoint that answers differently from the spec blocks approval until it is listed with its bug ID in `api/collections/<MODULE>.contract-bugs.txt`. Studio's Automation tab shows the contract tests, their state and failing endpoints, and runs them (**Contract tests** in the Run list); the next step points to them.
- E2E journeys: the web fixture gains `api` (requests to `API_BASE_URL`), so a journey sets up or checks data through the API inside a Playwright test, with shared steps in `web/pages/<MODULE>/steps.ts`; placeholders of `@e2e` cases say so.
- Demo `demo/phase4`: the contract tests run against the stand-in (they find two responses the spec does not list), a second app instance (`app.py --break-contract`, environment `.env.broken`) shows a wrong field type caught, and TC-SIGNUP-048 is now a web and API journey.
- Fix: the phase 2b check stopped after the project picker check, before its API walkthrough.

## 0.12.0 (2026-10-24)
- Phase 4a, automation: once the tools are approved, `scaffold <MODULE>` (or Studio) sets up the test project for Playwright, Postman + Newman and Maestro with one placeholder test per approved functional case marked Automation Yes. Each placeholder carries the case's steps, expected result, test data and tags and is skipped or fails until it is written; nothing that exists is overwritten; the case sheet's Automation Spec is filled. Case text is written as comments and string literals, never as code.
- The engineers (Run buttons in Studio, or `/th-web`, `/th-api`, `/th-mobile`) replace the placeholders, smoke first, with page objects and a shared fixture for unique test data (`web/fixtures/testhive.ts`; `getByTestId` reads `data-qa`).
- Run by tag: `run-web|run-api|run-mobile <MODULE> --tag smoke|sanity|regression|e2e` (and `TH_TAG` for `stable.sh`). Environments: `TEST_ENV=<name>` loads `.env.<name>` over `.env` (git-ignored).
- The automation stage: `check-automation` lists what is missing; submit and approval need every case written with a real check and stable (3 runs in a row); approval records the tests and their checksums in `automation/baseline/<MODULE>/v<n>/`. Studio's **Automation** tab shows each case's state, runs the tests by type and tag, and shows the last run with its screenshots, videos and logs; **Submit for approval** in Approvals.
- New demo `demo/phase4/run.sh` with a small local stand-in of the demo app: the recorded engineers' smoke tests (7 web, 4 API) run for real against it and are proven stable; `--check` drives Studio too (selftest and CI; CI installs Newman).

## 0.11.0 (2026-10-23)
- Phase 3, tool advice for functional tests: after the design is approved, `tool-advice <MODULE>` (and Studio's new **Tools** tab) groups the functional cases marked for automation into test types (Web UI, API, Android, iOS) and scores the tools for each (Playwright, Selenium, Cypress; Postman + Newman, REST Assured; Maestro, Appium, Espresso, XCUITest) on fit, ready-made TestHive support, upkeep, running on Windows, team skills, evidence and cost. The best total is recommended; a person chooses, with a reason when it is another tool. Weights and the team's languages are set per project (`tools/settings.json`). No agent runs, so it is free.
- The tools stage is real: it cannot be submitted or approved until every test type has a valid choice made on the current design; approval freezes `tools/baseline/<MODULE>/v<n>/`; a later design approval makes the choice stale until it is checked again. Ready for automation now needs all three approvals. Choices move with a module when it is archived and restored.
- Windows only from now on: CI runs the selftest and every demo (with the browser click-throughs) on Windows, and builds only `testhive-studio-windows.exe`; the docs no longer describe macOS or Linux.
- New demo `demo/phase3/run.sh` (also in the selftest and CI).

## 0.10.0 (2026-10-23)
- Phase 2g, Studio on its own for colleagues: a single Studio program per system (`testhive-studio.exe` on Windows, also macOS and Linux) that needs no Python. `python scripts/build-studio.py` builds it with PyInstaller; the `studio-program` GitHub workflow builds and checks all three and attaches them to a `v*` release. Studio opens any project folder (`--project`, the folder it starts in, the last one opened, or an **Open a project** page with recent projects and **Switch project**).
- Review mode: on a PC without Claude Code or Git Bash the Run buttons are off and the command to hand over is shown; documents, answers, reviews, approvals and Excel all work. Studio itself needs no bash (stage rules in `scripts/lib/stage.py`).
- Excel review packs: each workbook keeps a hidden snapshot, so an upload takes only the rows the reviewer changed (a late workbook, or two copies from two reviewers, never undo newer work; a row changed in both places is refused and listed); the Cover tells reviewers to send the file back. New guide [docs/TEAM-GUIDE.md](docs/TEAM-GUIDE.md): who needs what, the program, sharing the project through git, Excel-only reviewers.
- Explore the built product: always shown (it saves a typed address first), says up front when the web tools are missing, fails clearly when the page cannot be opened, shows progress per page and what it found (**Open the report**), and logs in with a test account from `.env` (`TEST_USER`, `TEST_USER_PASSWORD`; never written down, never typed in Studio). A module with only an address runs **Analyse the built product**.
- Easier to use: module details save as you type; forms mark required fields and show errors next to the field; file pickers look and work like links (keyboard too); the project's address is offered for new modules; placeholders are generic.
- Fixes: on Windows a second Studio could share port 8765 and answer the first one's browser with an empty page (each now owns its port); a second Studio on the same project no longer marks the first one's running agent interrupted; stage commands take a lock so two cannot overwrite `workflow/state.json`; switching project clears the old runs; demos and the selftest leave your recent projects alone.
- Security review fixes: Stop and closing Studio end only the agents that window started (never a process number read from a file); job records must match their folder; Explore types the test password only on the start address's own site over https (or local), writes addresses without their query, and never submits password or logout forms while logged in; the program's `--lib` runs only TestHive's own libraries and `--script` only for the recorded agents; network-share paths are refused as project folders; a folder never opened on this PC needs a one-time confirmation; Explore output (`analysis/exploration/`) is no longer committed; the stage lock holds its process number, so a slow command keeps it; a job's records stay in its project after Switch project; an import says how many rows you did not change it left as they are; releases carry a SHA-256 file per program.

## 0.9.0 (2026-10-22)
- Phase 2f, Studio's new design for the two stages TestHive has today (requirements, then test cases). A sidebar lists the project and every module with what it waits for (and folds into a menu on tablets and phones); each module opens on its title, one sentence saying what to do next with its one button, and a stage track showing who approved what, what comes in later phases and how close the module is to automation.
- Requirements stage: Sources as clear blocks (documents, built product, earlier versions, personal data, archive); Analysis with a summary row and Questions / Requirements tabs. Test-case stage: a summary row (coverage, priority, your review) and an Accept / Change / Remove switch per case, with the comment box only when it is needed. Lists turn into two-line items on a phone; light and dark themes.
- Answers are read-only once the analysis is approved, in Studio and in the Excel import, the same as an approved design: a change starts with a reopen, so the approved baseline always matches the answers it was approved with (0.8.0 kept such answers for the next round).
- Fonts: IBM Plex Sans and Mono are kept in `studio/fonts/` (SIL Open Font License), so Studio works offline. The page is split into `style.css` (every colour and size is a token) and one script per screen in `studio/js/`; Studio serves only those page files.
- The Run buttons say what they do: Analyse the documents, Analyst: check my answers, Design the test cases, Review the cases (QA reviewer), Tester: apply my review, Explore the built product.
- Click-throughs cover answering, the review switch and the read-only analysis, and keep a screenshot of any check that fails.

## 0.8.0 (2026-10-22)
- Phase 2e, Studio housekeeping: open any document or the text TestHive read from it; remove a document and bring back earlier versions or removed ones (kept in `_old/`, never deleted; `_old/history.csv` says who changed what). Reading the documents drops the text of removed ones.
- Archive a module (typed code and a reason) and restore it from the start page; `stage archive` / `stage restore` do the same from a terminal, logged in the approvals log (with a fingerprint of the folder, so a changed or planted archive is refused) and refused for agents started from Studio. Everything goes to `archive/<MODULE>-<time>/`; a file that cannot be moved (a workbook open in Excel) undoes the whole step.
- An approved design is read-only in Studio and in the Excel import (reopen to change it); answers given after the analysis is approved are kept for the next round (read-only from 0.9.0). When a document changes after the analysis approval, Next and the readiness card say so.
- Every module and tab has its own address (refresh and bookmarks work); requirement IDs open the requirement with its questions and cases; confirmations appear in the page (and say when agents are recorded). Studio's page logic is in `studio/app.js` and inline scripts are no longer allowed.
- Security review fixes: the access key leaves the address bar after the page loads; document links send no referrer; a damaged change log or archive entry never stops a module or the start page from opening; names cannot become Excel formulas in the log.
- Fixes: two changes to a document in the same second no longer overwrite the kept version; demos, selftest and `stable.sh` remove their temporary folders (about 650 were left behind), and demo copies never keep `.env`, masking files, `.private-names` or `HANDOVER.md`.
- For maintainers: routes registered with `@api` in `studio.py`; unit tests in `tests/` (standard-library unittest) run in the selftest; CI installs the web tools on Linux so the Studio demos also click through the pages.

## 0.7.1 (2026-10-22)
- Claude Code hooks in `.claude/settings.json` (`scripts/hooks/`): `check_edit` checks every file Claude edits (bash, Python, JSON, JavaScript, PowerShell syntax; no carriage returns where LF is required); `guard_records` refuses direct edits of `workflow/APPROVALS.md`, `workflow/state.json` and the baselines (also with other capitals or `..` on Windows).
- Maintainer tools: skills `/release-phase` and `/rerecord-demo`; agents `studio-security-reviewer` and `docs-consistency-reviewer` (read-only); `check-private` with a git-ignored `.private-names` list.
- `.gitattributes` keeps `.html`, `.mjs`, `.js` on LF; selftest covers the hooks and the private-name check (with a planted name: the first version passed falsely when Git Bash's grep crashed).
- Security fixes from the first studio-security-reviewer run: project fields and module titles cannot add lines to `.env`, the brief or CONTEXT.md; agents started from Studio get only `bash scripts/*` (maestro, adb, newman, npx denied), cannot approve, reject or reopen (`TH_JOB`), and cannot edit `scripts/`, `.claude/`, `templates/`, `.env` or the masking files; a job that hangs silently is stopped by a timer; signer names and comments cannot break the approvals log; safer request parsing, token comparison, temp-file cleanup, write locking, Windows device names, atomic uploads, stricter CSP.

## 0.7.0 (2026-10-22)
- Phase 2d, run the agents from Studio: every step that needs an agent has a Run button under Next (analyst first pass and re-check, manual-tester design, QA pre-review, fixing the findings, re-check of the human review, update after a requirement change), with a confirmation (time, plan usage). A live job panel shows the agent's steps; Stop ends it (the whole process tree); saving on the module pauses while it works; one job per module. Activity tab: every run with status, time, cost and log, saved in `runs/agents/` (git-ignored). Run exploration button for the web address.
- `scripts/lib/jobs.py` (background jobs, Claude Code stream-json); Studio stops running agents when it closes. Agents started from Studio can run only `bash scripts/*` and edit files.
- `demo/phase2d/run.sh`: the whole flow through Run buttons with a recorded stand-in for Claude Code (free; `--live` for real agents; `--check` for CI, with a browser click-through when web tools are installed).

## 0.6.0 (2026-10-22)
- Phase 2c, Studio setup and intake: first opening asks for the project (writes PROJECT_BRIEF, CONTEXT and the non-secret .env values: APP_ID, TEST_ENV, BASE_URL, API_BASE_URL); New module (code, title, URL of the built product and whether it is a test environment, masking choice); Sources tab: drag-and-drop upload of documents (and an APK), earlier versions kept in `_old/`, personal-data check (tick real names, untick false matches), Read the documents (`ingest`), reopen offer when documents change after approval; "Ready for automation" card per module.
- The analyst command shown under Next includes the URL / APK to explore. Upload checks: file types, size (25 MB, APK 300 MB), safe names.
- `ingest.py` importable and skips `_old/`; `mask.py` adds `suggest_names` and `add_lines`; agents may not start Studio (`.claude/settings.json`).
- Demo `demo/phase2c/run.sh` (empty project; `--check` for CI, with a browser click-through when web tools are installed).

## 0.5.0 (2026-10-22)
- Phase 2b, TestHive Studio lite: `.\hive studio` opens a local web page (127.0.0.1, access token per start) to see the stages of every module and what comes next, answer and ask questions, review cases (Accepted / Change / Remove, add cases, request cases), see coverage and open questions, and approve, reject or reopen stages; workbooks can be downloaded and uploaded from it. Python standard library and one HTML page: nothing new to install.
- Studio and the Excel imports share the same code (`analysis.apply_answers`, `design.apply_review`); approvals go through `stage.sh`. A save from an out-of-date page is refused.
- Demo `demo/phase2b/run.sh` (opens Studio on the fictional project; `--check` drives it without a browser and, with web tools, clicks through the screens with `web/studio-smoke.mjs`); selftest and CI cover Studio.

## 0.4.0 (2026-10-22)
- Phase 2, test design: the `manual-tester` designs cases from the approved analysis baseline with named techniques (equivalence, boundary, decision table, state transition, error guessing, use case, checklist), Risk, Tags (smoke, sanity, regression, e2e), requirement links and assumptions on open gaps; `qa-reviewer` adds a design pre-review (on Sonnet) before the human sees the cases.
- `check-design` (coverage of every requirement, negative cases for P0 rules, boundary cases for limits, allowed values, vague results; `--set-priority` applies the risk rule; `--for-approval`), `design-workbook` and `import-review` (Excel review: Accepted / Change / Remove, direct edits, new cases, requests), `design-impact` (cases affected by changed requirements), `score-design`.
- Case sheet: new columns Requirements, Technique, Risk, Tags, Assumption, Origin, Review, Review Comment; Type is now Positive, Negative, Localization, Accessibility, Security or Performance (Functional still read). New `test-cases/requests.csv`. Older sheets stay readable.
- Stage gate: submitting or approving the design runs `check-design --for-approval`; approval freezes `test-cases/baseline/<MODULE>/v<n>/`; a stage can be submitted only while the previous one is approved; new `stage reopen` for requirements that change after approval.
- Demo `demo/phase2/run.sh` (recorded or `--live`), continuing the fictional Nakhla Rewards SIGNUP module; CI runs it. Docs: README design section, FORMATS (case sheet, requests, design workbook, design baselines, condition key), TROUBLESHOOTING, MAINTAINING.

## 0.3.0 (2026-10-22)
- Phase 1, business analysis: `business-analyst` agent and `/th-analyst`; `ingest` (text, PDF, Word, Excel, CSV, OpenAPI/Swagger, images; optional masking); `explore-web` (Playwright with Edge, no browser download) and `explore-android` (adb + UI dumps) record a built product as Observed behaviour; `check-analysis`, `analysis-workbook`, `import-answers`, `score-analysis`.
- Stage gate: submitting or approving the analysis requires every High gap closed and no unreviewed answer; approval freezes the registers as `analysis/baseline/<MODULE>/v<n>/`.
- Benchmark: fictional Nakhla Rewards documents with 23 planted gaps; a recorded analyst run for a free, repeatable demo (`demo/phase1/run.sh`), `--live` to run the agent.
- `requirements.txt` adds pyyaml; `setup --web` uses the installed Edge on Windows instead of downloading Chromium.
- Docs: README analysis section, FORMATS (sources, exploration, workbook, baselines, answer key), TROUBLESHOOTING (folder trust for one-shot runs), MAINTAINING (benchmark, re-recording).

## 0.2.0 (2026-10-21)
- Phase 0 foundations: stage gates and approval log (`stage`), common run format and run history (`collect-run`, `runs/`), masking of personal data in text and screenshots, Arabic and English (`mask`), requirement and gap register templates, `docs/FORMATS.md`, `demo/phase0/`.
- Windows: `hive.cmd` launcher (`.\hive <script>`), `setup` runs `setup.ps1` on Windows, `-Ocr` and `-AddBashToPath`, clear message when an installer needs admin rights.
- Run scripts store every run automatically; `stable` runs are kept as history.
- Hardening: working-Python detection, LF line endings, gate accepts `TC-X-API-001` IDs and Excel's BOM, checks priority and real assertions; `stable.sh`; Lead has the setup check and stage gates; reviewer can write reviews; `.claude/settings.json` allow/deny list; CI on Linux, Windows and macOS.
- Docs: README rewritten for newcomers, `docs/TROUBLESHOOTING.md`, `docs/MAINTAINING.md`, `docs/ROADMAP.md`, `requirements.txt`.

## 0.1.0 (2026-10-08 to 2026-10-10)
- First public version: 8 agents, templates, scripts, diagram, `/testhive` skill; token-saving context, screen cache, failure digest, gate and selftest CI.
