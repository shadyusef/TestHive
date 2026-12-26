# TestHive

TestHive is a team of AI QA agents that runs inside [Claude Code](https://claude.com/claude-code). Give it a product module (its documents, the address of the built web app, or an Android APK) and it takes the module through six stages: **analysis, test design, tool choice, automation, execution and reporting**. It automates for **web (Playwright)**, **API (Postman + Newman, contract tests from OpenAPI)** and **mobile (Maestro)**, runs locally or on **BrowserStack**, and ends with an HTML test report and a Go / No-go decision. A named person approves every stage before the next one starts.

Everything lives as plain files in your project folder, so the work is visible, reviewable in git, and does not depend on any one chat or person.

![How TestHive works](docs/testhive-diagram.png)

## What's new (v0.25.1)
- **Cases and bugs go to Azure DevOps or Jira.** Sent directly after you approve a preview, or as a file to import. Nothing is sent twice, and nothing changed there is overwritten.
- **Three interactive reports.** Manual and Automated are real Allure reports; the Final report has the same look and brings both together: totals, bugs, requirements, every case, what was not tested, and Go or No-go.
- **Manual cases are run for you, step by step.** `test-executor` drives a real browser, the API or an Android phone, keeps evidence of each step and proposes a result. Nothing counts until you confirm it.
- **One set of tests, any environment.** Each environment has one settings file and one data file; the same cases and tests run on all of them. `check-env` says whether an environment is ready.
- **Production is blocked by the scripts too.** Only `prod-safe` cases, or cases a person approved by ID, run there, and only when a person asked.
- **Tests are proven able to fail.** `prove-fail` reverses each check of a web, API or mobile test and expects a failure; approval needs the proof.
- **Agents tested and fixed (0.20.1, 0.20.2).** Fewer cases come out P0, agents ask for permission less often, and `run-web`, `run-api`, `run-mobile` and `stable` take `--env <name>`.
- **11 agents.** New: `test-executor` (runs manual cases) and `test-case-publisher` (Azure DevOps and Jira). `manual-tester` is now `test-designer`, and every agent's rules were reviewed.
- **Production is protected by rule.** Agents test on a test environment; production only when you ask, and only cases tagged `prod-safe`.

The whole flow works end to end:
- **Reports and sign-off.** A bug register, Manual, Automated and Final HTML reports of the approved test cycle (results, bugs, requirements covered, trends, failure screenshots, what the agents cost) with TestHive's Go / No-go suggestion, and the decision signed by a person.
- **Test cycles.** Run every case once on one environment: automated tests from the runs, the others recorded by hand; bugs, retests after a fix, flaky tests quarantined, and evidence for every failure (video, trace, request and response).
- **Run anywhere.** Pick where tests run: local Edge or Chrome, an Android device, or BrowserStack browsers and real Android and iOS devices (your keys stay in `.env`).
- **Automation.** One placeholder test per approved case, written by the engineer agents, proven stable (3 runs in a row), plus contract tests built from the OpenAPI spec and end-to-end journeys across web and API.

The full history is in [CHANGELOG.md](CHANGELOG.md); the phases in [docs/ROADMAP.md](docs/ROADMAP.md). TestHive targets Windows (tested on Windows 11; CI runs on Windows); the bash scripts run in Git Bash.

## What you need
| Need | Why | Who provides it |
|---|---|---|
| A Claude account with Claude Code | The agents run in Claude Code | You / your team's Claude plan |
| Git (on Windows it also gives Git Bash) | To get TestHive, and to run its bash scripts; `hive.cmd` finds Git Bash for you | Install it first. Windows: `winget install --id Git.Git -e` |
| Python 3, Node.js, Java 17+, Maestro, adb, Newman | Scripts, mobile and API runs | `setup --install` installs them |
| An Android phone with USB debugging, or an emulator | Mobile tests | You |
| A Mac, or a BrowserStack account (`run-mobile --target bs-iphone15`) | iOS tests; Windows cannot run the iOS Simulator | You |
| Optional: Tesseract OCR | Blacking out personal data in screenshots | `setup --install --ocr` |
| Administrator rights on Windows, or IT help | Several installers (Git, Node.js, Python, Java, Tesseract) install for all users and ask for admin rights. Maestro, adb, Newman and Claude Code do not. | You / IT |

## Start in 10 minutes
Commands are shown for **Windows PowerShell** (`.\hive ...`). In Git Bash type `bash scripts/hive.sh ...` instead of `.\hive ...`.

1. **Get your copy.** On GitHub click **Use this template** to make a **private** repo for your project (your requirements and test evidence should not be public), then clone it and open a terminal in the folder.
2. **Check the tools:** `.\hive setup --check`. Install what is missing with `.\hive setup --install` (add `--ocr` for screenshot masking, `--web` for web tests). Open a **new** terminal afterwards.
3. **Verify TestHive works on your machine:** `.\hive selftest` must end with `SELFTEST PASS`.
4. **Create your project files:** `.\hive init-project "My Project"`.
5. **Describe your app:** fill in `CONTEXT.md` (app name, platforms, environment, quirks) and `.env` (app id, URLs; never committed). Connect the phone and check it: `.\hive check-devices`.
6. **Give it a module:** put the module's documents in `requirements/sources/<MODULE>/` (PDF, Word, Excel, text, OpenAPI, designs), or have a URL or APK of the built product ready.
7. **Start the team:** `claude --agent testhive-lead`, then tell it e.g. *"Module SIGNUP, web and API. The documents are in requirements/sources/SIGNUP/."* It shows a plan and waits for your approval at every stage (below).

Stuck? See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## How work flows
Each module goes through six stages. A stage cannot start until a named person approves the one before it; every decision is logged in `workflow/APPROVALS.md`.

| Stage | TestHive does | You get | You decide |
|---|---|---|---|
| 1. Analysis | Reads the requirements, lists gaps and questions | Gap register | Answer and approve |
| 2. Design | Writes test cases, reviews them | Excel test cases | Add, edit, approve |
| 3. Tools | Compares tools for your product | Decision matrix | Choose |
| 4. Automation | Writes the test project | Scripts, tagged smoke/sanity/regression/E2E | Review |
| 5. Execution | Runs a test cycle on one environment, keeps evidence | Results per case, bugs, retests, videos, API logs | Record results by hand, quarantine, approve |
| 6. Reporting | Keeps the bug register, builds the test report | One HTML report with a Go / No-go suggestion, trends and cost | Decide Go or No-go, sign off |

```
.\hive stage status SIGNUP
.\hive stage approve SIGNUP analysis --by "<your name>" --comment "All High gaps answered"
```

## The team
| Agent | Model | Role |
|---|---|---|
| `testhive-lead` | Sonnet | Runs the pipeline, briefs the others, keeps the board, stops at every approval. Never writes tests. |
| `business-analyst` | Sonnet | Reads documents, API specs and designs, or explores a built web/Android app; writes the requirement and gap registers; re-checks your answers. |
| `test-designer` | Sonnet | Designs test cases from the approved requirements (techniques, risk, tags, exact expected results); handles your review. |
| `test-case-publisher` | Haiku | Puts approved cases in Azure DevOps or Jira, or writes an import file, after you approve a preview. |
| `mobile-automation-engineer` | Sonnet | Maestro flows for Android and iOS. |
| `api-backend-test-engineer` | Sonnet | Postman collections run with Newman. |
| `web-automation-engineer` | Sonnet | Playwright + TypeScript. Writes the web tests from the scaffold placeholders. |
| `test-executor` | Sonnet | Runs approved manual cases step by step with evidence and proposes a result; you confirm every one. |
| `test-data-env-manager` | Haiku | Prepares the data the cases need, checks the environment before a test cycle, cleans up what TestHive created. |
| `defect-triage` | Sonnet | Finds the cause of each failure (test, environment, data or real bug), writes real bugs to the register (reports/bugs.csv) and builds the test report. |
| `qa-reviewer` | Opus | Checks every agent's work before you are asked to approve it; Sonnet in between, Opus at module sign-off. |

Call one agent directly inside Claude Code with `/th-lead`, `/th-analyst`, `/th-design`, `/th-publish`, `/th-execute`, `/th-mobile`, `/th-api`, `/th-web`, `/th-data`, `/th-triage`, `/th-review` followed by the task, or from a terminal with `.\hive th mobile "automate TC-SIGNUP-001"`. `/th-lead` makes the current session act as the Lead (a subagent cannot start other agents); for a full module `claude --agent testhive-lead` is the better start.

Maintainer tools (not part of the QA team): the `docs-consistency-reviewer` agent, and the `/release-phase` skill. See [docs/MAINTAINING.md](docs/MAINTAINING.md).

## Analyse a module (stage 1)
1. Put the module's documents in `requirements/sources/<MODULE>/` (PDF, Word, Excel, text, OpenAPI/Swagger, design images). No documents? Give the analyst a URL or an APK instead: it explores the built product and drafts the requirements as **observed** behaviour for you to confirm. Behind a login? Put a test account in `.env` (`TEST_USER`, `TEST_USER_PASSWORD`): Explore records the login page, logs in, and explores from there without writing the password down.
2. In Claude Code: `/th-analyst SIGNUP` (add e.g. `url=https://staging.example.com, test environment`), or ask the Lead.
3. Open `analysis/SIGNUP-analysis.xlsx`, sheet **Gaps**: answer the questions in the yellow columns (you may add your own questions in a new row). Save.
4. Ask the analyst to re-check (`/th-analyst re-check SIGNUP`). Repeat 3-4 until no High question is open.
5. Approve: `.\hive stage approve SIGNUP analysis --by "<your name>"`. The requirements are frozen as `analysis/baseline/SIGNUP/v1/`.

## Design the tests (stage 2)
1. After the analysis is approved: `/th-design SIGNUP` (or ask the Lead). The test-designer designs cases from `analysis/baseline/SIGNUP/v<latest>/`: every case names the requirements it tests, its technique (equivalence, boundary, decision table, state transition, error guessing, use case, checklist), its risk and its tags (`smoke`, `sanity`, `regression`, `e2e`, and `prod-safe` for cases that only read data). Priority comes from a fixed rule: the requirement's priority times the case's risk.
2. `.\hive check-design SIGNUP` shows the counts and anything missing: a requirement without a case, a P0 rule without a negative case, a limit without a boundary case.
3. The Lead asks the qa-reviewer for a pre-review (`reviews/DESIGN-SIGNUP-1.md`) and has the findings fixed before you see anything.
4. Open `test-cases/SIGNUP-design.xlsx`. Sheet **Cases**: set **Review** to Accepted, Change (say what in Review Comment) or Remove, or edit a case directly; add your own case in an empty row. Sheet **Requests**: ask for more cases ("add cases for pasted mobile numbers"). Sheets **Coverage** and **Assumptions** show what each requirement is tested by and which open questions the cases rely on. Save.
5. Ask the test-designer to re-check (`/th-design re-check SIGNUP`); it imports your review and handles every row. Repeat 4-5 as needed.
6. Approve: `.\hive stage approve SIGNUP design --by "<your name>"`. The cases are frozen as `test-cases/baseline/SIGNUP/v1/`.
7. Requirements changed later? `.\hive stage reopen SIGNUP analysis --by "<name>" --comment "<what>"`, let the analyst update them, approve again, then `.\hive design-impact SIGNUP --apply` marks the affected cases **Needs update** until they are fixed.

## Choose the tools (stage 3)
After the design is approved, TestHive groups the module's functional cases marked for automation (Positive, Negative, Localization; Automation Yes or Candidate) into test types (Web UI, API, Android, iOS; a case on Both counts for Android and iOS) and scores the tools for each on fit, ready-made TestHive support, upkeep, running on Windows, your team's skills, evidence and cost. The best total is recommended; you choose, with a reason when it is not the recommended one. No agent is involved, so it is free and the same every time. Accessibility, security and performance cases are counted; tool advice for them comes later.
```
.\hive tool-advice SIGNUP                                   the decision matrix
.\hive tool-advice settings --skills Java,TypeScript         your team's languages (and --weights fit=3,testhive=3,...)
.\hive stage start SIGNUP tools
.\hive tool-advice choose SIGNUP "Web UI" Playwright --by "<your name>"
.\hive tool-advice choose SIGNUP API "REST Assured" --by "<your name>" --reason "<why>"
.\hive stage submit SIGNUP tools
.\hive stage approve SIGNUP tools --by "<name>"            frozen as tools/baseline/SIGNUP/v1/
```
If the design is approved again later, the choice must be checked and saved again before the tools can be approved.

## Automate (stage 4)
After the tools are approved, `scaffold` sets up the test project for Playwright (`web/`), Postman + Newman (`api/`) and Maestro (`mobile/`): one placeholder test per approved functional case marked Automation Yes (Candidate cases are not scaffolded: set them to Yes in the design first), with the case's steps, expected result and tags (`@smoke`, `@sanity`, `@regression`, `@e2e`). Placeholders are skipped or fail until written. With the API tool and an OpenAPI spec among the module's sources, scaffold also builds the **contract tests**: one request per endpoint that checks the status is one the spec lists and the body matches its schema (no AI, no test data; rebuilt when the spec changes). Cases tagged `@e2e` are **journeys**: Playwright tests that reuse the module's steps and set up or check data through the API with the `api` fixture. The engineers replace the placeholders (smoke first), run them by tag and prove them with 3 runs in a row and with `prove-fail` (each check reversed must fail); the stage can be submitted only when every case has a written test with a real check that is stable and proven. Other approved tools are automated by hand.
```
.\hive scaffold SIGNUP                         placeholders (starts the stage; never overwrites)
.\hive run-web SIGNUP --tag smoke              also run-api, run-mobile; --env uat uses .env.uat and test-data/uat.csv
.\hive prove-fail web SIGNUP                   each check reversed in a copy must fail (also api, mobile)
.\hive stable web SIGNUP                       3 runs in a row (--tag smoke for a subset)
.\hive run-api SIGNUP --contract              the contract tests (contract SIGNUP rebuilds them)
.\hive check-automation SIGNUP --for-approval  what is still missing
.\hive stage submit SIGNUP automation; .\hive stage approve SIGNUP automation --by "<name>"   recorded in automation/baseline/
```
An endpoint that answers differently from the spec blocks the approval until it is reported and listed in `api/collections/<MODULE>.contract-bugs.txt` (`<METHOD> <path> <BUG-ID>` per line), or the spec is fixed.

## Execute (stage 5)
After the automation is approved, a **test cycle** runs every functional case of the approved design once on one environment (for example "1.4 UAT" on `.env.uat`). Every run of the module on that environment after the cycle starts counts in it: the automated cases take their result from the runs, the others are run by hand and recorded with the tester's name. A failure needs a bug ID; a test that both passed and failed with no fix in between is **flaky** and blocks the cycle until it is fixed or **quarantined** with a reason (it still runs). When a bug is marked Fixed (`bug status`) its cases must be retested: `retest` reruns only those. The stage is approved on the cycle's results, recorded in `execution/baseline/`.
```
.\hive cycle start SIGNUP "1.4 UAT" --env uat --version "1.4.2" --by "<name>"    starts the stage; runs on .env.uat count from now on
.\hive run-web SIGNUP; .\hive run-api SIGNUP; .\hive run-api SIGNUP --contract    (add --env uat for another environment)
.\hive manual-result list SIGNUP; .\hive manual-result confirm SIGNUP TC-SIGNUP-040 --by "<name>"   what test-executor proposes, with its evidence
.\hive cycle result SIGNUP TC-SIGNUP-044 Failed --bug BUG-SIGNUP-002 --by "<name>"           cases run by hand: Passed, Failed (with its bug), Blocked (with a note)
.\hive cycle bug SIGNUP TC-SIGNUP-051 BUG-SIGNUP-001 --by "<name>"                          the bug of a failed automated test
.\hive cycle quarantine SIGNUP TC-SIGNUP-098 --reason "<why>" --by "<name>"         a flaky test stops blocking
.\hive bug status SIGNUP BUG-SIGNUP-001 Fixed --by "<name>"; .\hive retest web SIGNUP   the register says Fixed and the cases are retested
.\hive cycle check SIGNUP --for-approval; .\hive stage submit SIGNUP execution; .\hive stage approve SIGNUP execution --by "<name>"
```
Each run keeps its evidence: a failed web test its video, screenshot and Playwright trace (every step), an API test each request and response with Authorization, cookies and secret-looking fields masked.

**Where the tests run (targets).** `targets.json` (copy `templates/targets.json` to change it; no secrets in it) names each target: a local browser (`edge`, `chrome`), an Android device on this PC (`android`), a BrowserStack browser (`bs-win11-chrome`, `bs-mac-safari`) or a BrowserStack device (`bs-pixel7`, `bs-galaxy-s23`, `bs-iphone15`; iOS needs no Mac). `.\hive targets` lists them, the devices adb sees and whether the keys are set. For BrowserStack, put `BROWSERSTACK_USERNAME` and `BROWSERSTACK_ACCESS_KEY` in `.env` yourself (and `APP_FILE` / `IOS_APP_FILE`, the app it installs): the keys go only to BrowserStack, never on a command line, into a run, to an agent or to the page. Web tests connect to BrowserStack's browsers as they are (Playwright), and its session link is kept with each test; Maestro flows are uploaded with the app, run on the device and read back as a normal run with each flow's video link. Every run records its target.
```
.\hive targets
.\hive run-web SIGNUP --tag smoke --target bs-win11-chrome
.\hive run-mobile SIGNUP --target bs-pixel7          (or a local device: --target android <device-id>)
```
Your test environment must be reachable from the internet for BrowserStack (BrowserStack Local, the tunnel, is not set up by TestHive yet).

## Report and sign off (stage 6)
Bugs live in one register, `reports/bugs.csv` (`BUG-<MODULE>-<NNN>`, severity Blocker, Major or Minor, status Open, Fixed, Verified or Won't fix, the cases, where it was found, steps, expected, actual, evidence). A person's report links the bug to the failed tests in the open cycle; marking it Fixed asks for their retest. After the test cycle is approved, `report` builds one HTML file from it: TestHive's Go / No-go suggestion with its reasons (open Blocker bugs, open Major bugs or failures on P0/P1 cases, cases not run) and the risks to accept (quarantined or blocked tests, other open bugs), the results, the bugs, which requirements passed or fail, the pass rate per cycle and per run, and what the agents cost per stage. It opens offline, prints to PDF and embeds small failure screenshots. A named person then decides Go or No-go with the reason (Go is refused while a Blocker is open); the decision goes stale if the bugs or the cycle change. Approval freezes the report, the register and the decision in `reporting/baseline/`.
```
.\hive bug add SIGNUP --title "..." --severity Major --cases TC-SIGNUP-051 --steps "..." --expected "..." --actual "..." --by "<name>"
.\hive bug status SIGNUP BUG-SIGNUP-001 Fixed --note "build 1.0.1" --by "<name>"
.\hive report SIGNUP                                     reports/SIGNUP-report.html (final), SIGNUP-manual-report.html, SIGNUP-automated-report.html
.\hive report manual SIGNUP; .\hive report automated SIGNUP     one of them, also while the cycle is running
.\hive report decide SIGNUP Go --reason "<why>" --by "<name>"; .\hive stage submit SIGNUP reporting; .\hive stage approve SIGNUP reporting --by "<name>"
```

## Everything at a glance
What you do, and the command or file for it:

| To | Use |
|---|---|
| Set up the project, add a module | `.\hive init-project "<name>"`, `.\hive stage init <MODULE>`, documents in `requirements/sources/<MODULE>/`, `.\hive ingest <MODULE>` |
| Run an agent | Claude Code: `/th-lead`, `/th-analyst`, `/th-design`, ... |
| Answer questions, review cases | The Excel workbooks: `analysis-workbook` / `import-answers`, `design-workbook` / `import-review` |
| Choose tools, run cycles, record bugs and decisions | `.\hive tool-advice`, `cycle`, `bug`, `report` |
| Approve, reject, reopen | `.\hive stage approve <MODULE> <stage> --by "<name>"` |
| Archive a module, bring it back | `.\hive stage archive <MODULE> --by "<name>" --comment "<why>"`, `.\hive stage restore <MODULE>-<time> --by "<name>"` |

A review workbook can go to people with Excel only: they fill the yellow columns and send it back. Only the rows they changed are taken, so a late or second copy never undoes newer answers; a row also changed in TestHive since is refused and listed.

## Scripts
Run `.\hive` with no arguments for the full list with one-line descriptions. The main ones:

| Script | What it does |
|---|---|
| `setup` | Checks and installs the tools. `--check` (default), `--install`, `--web`, `--ocr` |
| `selftest` | Proves TestHive works on this machine |
| `init-project` | Creates the project files from `templates/` |
| `stage` | Stage gates and approvals; `archive` / `restore` move a module out of the project and back (nothing is deleted) |
| `ingest` | Turns a module's documents (text, PDF, Word, Excel, OpenAPI, images) into text for the analyst; `--mask` hides personal data first |
| `explore-web` / `explore-android` | Record what a built web app (URL) or Android app (APK) actually does, as observed behaviour; the web one logs in with `TEST_USER` / `TEST_USER_PASSWORD` from `.env` when set; `explore-android ... packages` lists the apps installed on the device, to find the one just installed |
| `check-analysis` | Checks the requirement and gap registers; `--for-approval` checks they are ready to approve |
| `analysis-workbook` / `import-answers` | Excel workbook of questions for the business, and reading the answers back |
| `score-analysis` | Benchmark: how many planted gaps the analyst found |
| `check-design` | Checks a module's test cases against the approved requirements (coverage, negatives, boundaries); `--set-priority`, `--for-approval` |
| `design-workbook` / `import-review` | Excel workbook for reviewing the cases, and reading your decisions, edits, new cases and requests back |
| `design-impact` | Lists (and with `--apply` flags) the cases affected when approved requirements change |
| `score-design` | Benchmark: how many expert test conditions the cases cover |
| `scaffold` / `check-automation` | Stage 4: placeholders for the approved tools, and the automation gate (`--for-approval` needs every test stable and proven able to fail) |
| `contract` | Stage 4: builds the contract tests of a module from its OpenAPI spec (`run-api <MODULE> --contract` runs them) |
| `tool-advice` | Stage 3: the decision matrix per test type, the choice (`choose`), its check (`check`) and the project's weights and team skills (`settings`) |
| `check-private` | Fails if a private name from your git-ignored `.private-names` list is in a file that would be published |
| `check-env` / `check-data` | Say whether an environment is ready for a module, and whether the data files of all environments match |
| `prod-approve` | A person lets a named case that changes data run on production for one day |
| `run-mobile` / `run-api` / `run-web` | Run a module's tests (`--tag smoke`; `--ids` for web and API; `--target <name>` for web and mobile, see `targets`; `run-mobile --app <apk|ipa>` for BrowserStack; `run-api --contract`; `--env <name>` uses `.env.<name>` and `test-data/<name>.csv`); each run is stored in `runs/` with its evidence and target |
| `bug` / `report` | Stage 6: the bug register (add, status, list); the HTML test report, the Go / No-go decision (`decide`) and its check |
| `targets` | Where the tests can run (targets.json), the Android devices adb sees, and whether the BrowserStack keys are set |
| `step-web` / `step-api` / `step-android` | Run a manual case action by action on the cycle's environment, with evidence of each step in `reports/manual/` |
| `manual-result` | The manual cases to run (`todo`), the results an agent proposes, and your `confirm` or `reject` of each |
| `publish-cases` | Approved cases to Azure Test Plans or Jira (Xray, Zephyr): preview, publish, or a file to import, and linking the new IDs |
| `send-bugs` | Open bugs to Azure Boards or Jira with their evidence: preview, send, or a file to import |
| `cycle` / `retest` | Stage 5: the test cycle (start, status, results by hand, bugs, fixed, quarantine, check), and rerunning its failures (`retest` takes `--target`) |
| `th` | Starts one TestHive agent from the terminal (`.\hive th mobile "<task>"`) |
| `prove-fail` | Proves web, API and mobile tests can fail: reverses each check in a copy and expects a failure |
| `stable` | Runs a module 3 times (`--tag`, `--env`); only cases that pass every time count as done |
| `gate` | Definition-of-done check on the case sheet |
| `mask` | Hides personal data in documents and screenshots before Claude sees them (Arabic + English) |
| `collect-run`, `digest-failures`, `check-intake`, `check-devices`, `reset-app`, `gen-user` | Helpers used by the agents and by you |

## Privacy and safety
- `.env` holds your app ids and URLs; it is git-ignored and the agents are blocked from reading it (`.claude/settings.json`).
- Agents cannot `git push`; you publish.
- Two Claude Code hooks (`.claude/settings.json`): every file Claude edits is checked at once (shell, Python, JSON, JavaScript, PowerShell syntax; no Windows line endings where they break things), and Claude cannot edit the approval records (`workflow/APPROVALS.md`, `workflow/state.json`, the baselines, the test cycles in `execution/`, the decisions and baselines in `reporting/`, the bug register): only `stage`, `cycle`, `bug` and `report` write them.
- Before sending business documents to Claude, mask them: `.\hive mask suggest <file>` (find names), `.\hive mask review <file>` (check every match), `.\hive mask mask <file> <out>`. The token map stays on your PC (`.mask-map.json`, git-ignored). `suggest` and `review` show real data, so only you run them.
- Use made-up test data in test environments, so screenshots never show real people.

## Rules the team follows
- Verify on the real app; never assume behaviour.
- Cases: `TC-<MODULE>-<NNN>` (an extra part is allowed, e.g. `TC-SIGNUP-API-001`), atomic steps, exact expected results, independent; priority P0 to P3.
- Real bugs are reported and the test keeps its assertion (tagged `known-bug` with the bug ID). Assertions are never weakened.
- A test is done only when it passes 3 times in a row.
- The case sheet can be edited in Excel: save it as "CSV UTF-8".

## Folder layout
```
hive.cmd             Windows launcher: .\hive <script> ...
CLAUDE.md            rules every Claude session in this folder follows
.claude/agents/      the 12 agent definitions       .claude/commands/  /th-* slash commands
.claude/settings.json  allowed and blocked commands for agents
scripts/             all scripts (lib/ holds their Python code)
templates/           files init-project copies: brief, CONTEXT, intake, board, case sheet, registers, reports, env
docs/                TEAM-GUIDE, FORMATS, TROUBLESHOOTING, MAINTAINING, ROADMAP
mobile/ api/ web/    test code per platform
requirements/sources/  your input documents          analysis/  requirements and gap registers
workflow/            state.json, APPROVALS.md, BOARD.md, intake/     test-cases/  TestCases.csv, requests.csv, baseline/
tools/               choices.csv, settings.json, baseline/ (the approved tool choice per module)
automation/          baseline/ (the approved tests per module: files and their checksums)
reporting/           <MODULE>/decision.json (Go / No-go), baseline/ (the signed-off report and bug register)
execution/           <MODULE>/C<n>/ (a test cycle: cycle.json, log.csv), baseline/ (the approved cycle's results)
runs/                one folder per test run           reports/ reviews/  reports and reviews
skills/testhive/     optional /testhive skill for the Claude app
```

## More documentation
- [QUICKSTART.md](QUICKSTART.md): the same start, with more detail per step.
- [docs/TEAM-GUIDE.md](docs/TEAM-GUIDE.md): handing TestHive to colleagues: who needs what, sharing the project with git, Excel-only reviewers.
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md): common errors and fixes.
- [docs/FORMATS.md](docs/FORMATS.md): every file format (state, registers, runs, masking).
- [docs/MAINTAINING.md](docs/MAINTAINING.md): how TestHive is built, how to change it safely, how to release.
- [docs/ROADMAP.md](docs/ROADMAP.md): what is built and what comes next.
- [CHANGELOG.md](CHANGELOG.md): what changed in each version.

## License
MIT. See [LICENSE](LICENSE).
