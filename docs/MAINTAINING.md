# Maintaining TestHive

For the person who takes over TestHive: how it is built, how to change it without breaking it, and how to release.
You do not need the original author or any chat history; everything is in this repository.

## Design principles
1. **Files are the source of truth.** Agents, scripts, Excel and (later) the UI all read and write plain files in the project folder. No hidden state, no database. Anything important can be reviewed in git.
2. **Scripts for anything repeatable, agents for judgement.** Scripts are free, fast and give the same result every time; agents cost tokens. Formatting, checking, running, collecting and reporting are scripts. Analysis, test design and triage are agents.
3. **A human approves every stage.** `scripts/stage.sh` enforces it; agents may not approve on their own.
4. **Never weaken a test.** A real bug is reported and the test keeps its assertion.
5. **Nothing personal or secret in the repo.** `.env`, masking files and evidence are git-ignored; agents are blocked from reading them.
6. **Short context for agents.** Agents read `CONTEXT.md` (30 lines) and the board, then only the files of the module in hand.

## Repository map
| Path | What it is | Change it when |
|---|---|---|
| `.claude/agents/*.md` | Agent definitions: frontmatter (`name` = file name, `model`, `tools`) and rules | An agent's role or rules change |
| `.claude/commands/th-*.md` | `/th-*` slash commands, one per agent | An agent is added or renamed |
| `.claude/settings.json` | Commands agents may run (`allow`) and must never run (`deny`); two hooks (`scripts/hooks/`): `check_edit` after every edit (syntax, line endings), `guard_records` before every edit (approval records, baselines, `execution/`, `reporting/`, the bug register and the reports are written only by `stage.sh`, `cycle.sh`, `bug.sh`, `report.sh` and Studio; the agents' run logs and the answers to their questions (`runs/agents/`) only by Studio) | A new script or tool is needed by agents; a new file that only a script may write |
| `.claude/skills/release-phase` | Maintainer skill, started by you (`/release-phase 0.8.0 phase3-tools "..."`): every release step and check in order | The release steps change |
| `.claude/agents/docs-consistency-reviewer.md` | Maintainer reviewer (read-only): documentation against the code | The docs set changes |
| `scripts/check-private.sh`, `.private-names` | Fails if a private name (one per line in the git-ignored `.private-names`) appears in any file git would publish | Never commit `.private-names` |
| `CLAUDE.md` | Rules for every Claude session opened in the folder | Project-wide rules change |
| `hive.cmd`, `scripts/hive.sh` | Launcher: `.\hive <name>` runs `scripts/<name>.sh` | Rarely |
| `scripts/*.sh` | One script per job. Line 2 is its one-line description (shown by `.\hive`); then `# Usage:` lines | Behaviour changes |
| `scripts/_py.sh` | Finds a Python 3 that really runs (Windows `python3` is often a Store stub) | Never, unless Python lookup breaks |
| `scripts/_env.sh` | Sourced by the run scripts: loads one environment's settings and stops when it misses one; recognises production (`prod_cases`, `no_prod`); exports only the addresses and `TEST_*` keys to the tests | Environment loading changes |
| `scripts/lib/data.py`, `scripts/lib/prod.py` | The shared data files (rules, checks, values for each tool, the environment check); what may run on production | A rule or tool is added; keep FORMATS (test data) and the web fixture in `automate.py` in step |
| `scripts/lib/*.py` | Python code too big for a heredoc: `mask.py` (masking), `ingest.py` (documents to text), `analysis.py` (register check, workbook, import, score, baseline), `uiscreen.py` (Android UI dumps), `design.py` (case check, risk priority, design workbook, import, impact, score, design baseline), `modules.py` (archive and restore a module, called by `stage.sh`), `stage.py` (the stage rules behind `stage.sh`; one command at a time through the lock `workflow/state.json.lock`), `pyrun.py` (how libraries start each other) | Behaviour changes |
| `scripts/lib/manual.py`, `scripts/_step.sh`, `web/step.mjs` | Manual execution: runs with evidence, API requests, proposed results and their confirmation; the browser that stays open between commands (own process, 127.0.0.1 with a random key) | A step action or a rule for results changes; keep test-executor's table in step |
| `scripts/lib/allure.py` | The Manual and Automated reports: the cycle's results as Allure results, built by the `allure` tool into one HTML file; removes Allure's Google Analytics script and forbids network access | Allure's result format or page changes |
| `scripts/lib/publish.py`, `scripts/_accounts.sh`, `tests/fake_trackers.py` | Cases and bugs to Azure, Jira, Xray and Zephyr (one class per tool: `found`, `get`, `create`, `update`), previews and their code, import files; the pretend servers of the tests | A tool changes its interface or import format |
| `web/explore.mjs` | Web exploration with Playwright (Edge on Windows) | Exploration behaviour changes |
| `scripts/lib/report.py`, `templates/bugs.csv` | Reporting: the bug register and its rules, the HTML report (`gather`, `build_html`: everything escaped, its own CSP, screenshots up to 300 KB embedded), the Go / No-go suggestion (`HIGH` priorities), the decision, the gate and baseline | The suggestion's rules or the report's sections change; keep FORMATS (reporting) and the README in step |
| `scripts/lib/targets.py`, `scripts/lib/browserstack.py`, `templates/targets.json` | Run targets (validation, the shell settings for run-web and run-mobile, the allowed BrowserStack addresses, adb devices, whether the keys are set); BrowserStack's Maestro REST calls and their junit | BrowserStack changes its API (only `execute` paths and the zip layout are unverified: check them on the first real run) |
| `scripts/lib/execute.py`, `scripts/lib/api_evidence.py` | Execution: test cycles, the result of each case (runs and by hand), flaky, retest, quarantine, the gate and baseline; the API evidence files (masking) | A result rule changes; keep FORMATS (execution) and the README in step |
| `scripts/lib/automate.py`, `scripts/lib/contract.py` | Automation: placeholders per tool (`KIND`), states, the gate, baseline; contract tests from the OpenAPI spec (schema conversion for Postman's check, request values, staleness, known bugs) | A tool gets a TestHive setup, or the placeholder format changes; keep the engineers' rules and FORMATS (automation) in step |
| `scripts/lib/tools.py` | Tool advice: the catalogue of tools with their scores (`CATALOG`), criteria and default weights, the matrix, choices, check and baseline | A tool or criterion is added, or a score changes; keep FORMATS (tool advice) in step |
| `scripts/lib/intake.py` | Creates the project files from `templates/` (`init-project`) | A project file is added |
| `tests/test_libs.py` | Unit tests (standard-library `unittest`) of the libraries, each in a temporary project; run by the selftest | Every change to a library: add a test |
| `.claude/agents/business-analyst.md` | The analyst's procedure and checklist; the quality of the gaps depends on it | After a benchmark shows misses; run the agent again and `score-analysis` with your own key |
| `.claude/agents/test-designer.md` | The designer's procedure (techniques, risk, tags, review loop); the coverage of the cases depends on it | After a design benchmark shows misses; run the agent again and `score-design` with your own key |
| `scripts/setup.sh`, `setup.ps1` | Prerequisite check/installer: `.\hive setup` runs `setup.ps1` on Windows; `setup.sh` is the bash version (no longer tested on macOS/Linux; the selftest still calls it) | A tool is added or its install changes; keep both in step |
| `scripts/selftest.sh` | Tests TestHive itself; also run by CI | Every change: add a test for it |
| `templates/` | Files `init-project` copies into a new project | Formats change; update `docs/FORMATS.md` too |
| `docs/` | FORMATS, TROUBLESHOOTING, MAINTAINING, ROADMAP | With every change that affects users |
| `requirements.txt` | Python packages | A script needs a new package; add an import check in `setup.sh`/`setup.ps1` |
| `web/package.json` | Playwright for web tests | Playwright version changes |
| `.github/workflows/selftest.yml` | CI on Windows: selftest, PowerShell parse, Windows launcher | New checks |
| `VERSION`, `CHANGELOG.md` | Release number and notes | Every release |

## Conventions for scripts
- Bash with `#!/usr/bin/env bash`; Python through `. "$(dirname "$0")/_py.sh"` then `$PY`. No other languages without a reason.
- Run from the project root (the launcher does `cd` there). Relative paths only; never a personal path.
- Print short, plain results; print the next command to run when useful (`$TH_CMD` holds how the user types commands: `.\hive` on Windows).
- Exit 0 on success, 1 on error, 2 when blocked by a rule (stage gate).
- UTF-8 everywhere (`sys.stdout.reconfigure(encoding="utf-8")`), `newline="\n"` when writing files; Arabic must survive.
- Files the user may open in Excel are CSV UTF-8; read them with `utf-8-sig` (Excel adds a BOM).
- Tests use `TH_*` variables to work in a temporary folder instead of the real project (see below).
- Windows-only fallbacks (e.g. `C:\Program Files\Tesseract-OCR`) are allowed only as fallbacks after `PATH` and an override variable.

## Environment variables
| Variable | Used by | Meaning |
|---|---|---|
| `TH_CMD` | all, set by the launcher | How the user types a command (`.\hive` or `bash scripts/hive.sh`), for hints |
| `TH_STATE` | `stage` | State file (default `workflow/state.json`) |
| `TH_RUNS` | `collect-run` | Runs folder (default `runs`) |
| `TH_MASK_MAP`, `TH_MASK_TERMS`, `TH_MASK_ALLOW` | `mask` | Masking files (defaults `.mask-map.json`, `.mask-terms`, `.mask-allow`) |
| `TH_OCR_LANGS` | `mask` | OCR languages (default `ara+eng`) |
| `TESSERACT_CMD`, `TESSDATA_PREFIX` | `mask` | Tesseract program and language data |
| `TH_PERMISSION_MODE`, `TH_CLAUDE_ARGS` | `th` | Claude Code options for one-shot agent runs |
| `NO_COLLECT` | `run-*` | `1` = do not store the run in `runs/` |
| `TH_ANALYSIS` | `ingest`, analysis scripts, `stage` | Analysis folder (default `analysis`) |
| `TH_DATA` | `data.py` | Shared test data folder (default `test-data`) |
| `TH_DATA_FILE`, `TH_PROD`, `TH_ASKED_BY`, `TH_NO_PROD` | set by the run scripts | The run's data for the web fixture; whether the environment is production, who asked for the run, and no repeated runs there |
| `TH_CASES` | design scripts, `stage` | Test case folder (default `test-cases`) |
| `TH_TOOLS` | `tool-advice`, `stage` | Tool advice folder (default `tools`) |
| `TH_BS_WS`, `TH_BS_API` | `run-web`, `run-mobile` (`targets.py`) | A local stand-in for BrowserStack (tests): only `ws://` / `http://127.0.0.1:<port>` is accepted |
| `TH_TARGET`, `TH_TARGET_WHERE` | `run-web`, `run-mobile` (set by `targets.py shell`) | The chosen target's name (stored as the run's target) and where it runs (local or browserstack); set by the scripts, not by you |
| `TH_BS_CAPS` | `run-web` (set by `targets.py`), `web/playwright.config.ts`, the fixture | The BrowserStack browser settings as JSON (no keys); when set, Playwright connects to BrowserStack and the fixture keeps the session link |
| `TH_BS_DEVICE` | `run-mobile` (set by `targets.py`), `browserstack.py` | The BrowserStack device, for example `Google Pixel 7-13.0` |
| `TH_BS_POLL_SECONDS`, `TH_BS_MAX_MINUTES`, `TH_BS_BUILD` | `browserstack.py`, `targets.py` | How often and how long a BrowserStack build is followed (15 s, 60 min); the build name of web sessions |
| `TH_REPORTING` | `report`, `stage` | Go / No-go decisions and reporting baselines folder (default `reporting`) |
| `TH_EXECUTION` | `cycle`, `stage` | Test cycles and execution baselines folder (default `execution`) |
| `TH_AUTOMATION` | `scaffold`, `stage` | Automation baseline folder (default `automation`) |
| `TH_TAG` | `run-*`, `stable` | Run only the tests with this tag (smoke, sanity, regression, e2e, prod-safe) |
| `TH_SCORE_TARGET` | `score-analysis`, `score-design` | Pass mark in percent (default 80) |
| `TH_BROWSER_CHANNEL` | `explore-web`, web tests, `run-web` (set by a local web target: edge, chrome) | `msedge` (Windows default), `chrome` or `chromium` |
| `TH_BASH` | the hooks, `tests/` | The bash that runs the edit-check hook and the unit tests (Git Bash on Windows, not WSL) |
| `TH_LOGIN_USER`, `TH_LOGIN_PASSWORD` | `explore-web` (set by the script from `.env` `TEST_USER`, `TEST_USER_PASSWORD`) | The test login Explore uses; never written to any file |
| `TH_ARCHIVE` | `stage` (archive, restore) | Archive folder (default `archive`) |
| `TH_JOB` | set by TestHive Studio (separate) for the agents it starts | `stage.sh` refuses approve, reject, reopen, archive and restore; `cycle.sh` refuses start, result, bug, fixed and quarantine; `bug.sh status` and `report.sh decide` refuse; `bug.sh add` works but does not link the bug into the cycle; the `guard_records` hook also protects `scripts/`, `.claude/`, `templates/`, `runs/agents/` (the answers to the agents' questions), `.env` and the masking files |
| `PLATFORM`, `INCLUDE_TAGS`, `EXCLUDE_TAGS` | `run-mobile` | iOS instead of Android; tag filters |
| `TEST_ENV` and every other `.env` / `.env.<TEST_ENV>` key | `run-*` | Environment name recorded with each run; `.env.<name>` holds a named environment (see FORMATS); all keys except `BROWSERSTACK_*` are passed to Maestro flows |
| `TEST_ID_ATTRIBUTE` | web tests (`web/playwright.config.ts`) | Attribute that `getByTestId()` reads (default `data-qa`) |

## Common changes
**Add a script:** create `scripts/<name>.sh` (line 2 = description, then `# Usage:`), add a test to `scripts/selftest.sh`, add it to the README table if users run it, and to `.claude/settings.json` only if agents need it beyond `bash scripts/*`. `.\hive` lists it automatically.

**Add or change an agent:** edit `.claude/agents/<name>.md` (frontmatter `name` must equal the file name; give only the tools it needs), add `.claude/commands/th-<short>.md` and the short name in `scripts/th.sh` and `th.ps1`. The selftest checks names and commands. Update the team table in README and `skills/testhive/SKILL.md`.

**Change a file format:** update the template, `docs/FORMATS.md`, every script that reads it, and the selftest. Keep old files readable or explain the migration in `CHANGELOG.md`.

**Add a prerequisite:** add the check and install in both `setup.sh` and `setup.ps1`; if it needs admin rights on Windows, say so in the README "What you need" table and `docs/TROUBLESHOOTING.md`.

## The benchmarks
`score-analysis <MODULE> <key.csv>` matches the analyst's questions against the gaps you expect; `score-design <MODULE> <key.csv>` checks that at least one active case linked to the right requirement mentions each condition you expect. You write the key (formats in [FORMATS](FORMATS.md)). Keyword matching is an approximation: read the pairings they print, and add keywords when a real finding is not recognised.

## Testing
- `.\hive selftest` (or `bash scripts/selftest.sh`): must end with `SELFTEST PASS`. It includes the unit tests in `tests/` (`python -m unittest discover -s tests` runs them alone). Image masking is tested only where Tesseract is installed; otherwise the test says it was skipped. Every temporary folder is removed at the end.
- CI runs the selftest on Windows for every push and pull request (GitHub, Actions tab).
- Not covered by automated tests: real installs (`setup --install`), real Playwright, Newman, Maestro and BrowserStack runs, the agents' own work. Check those by hand when they change.

## Releasing
Use `/release-phase <version> <branch> "<summary>"`: it runs the steps below in order and stops at the first failure.

1. All tests pass locally; `bash scripts/check-private.sh` passes.
2. Update `VERSION` and add a `CHANGELOG.md` entry.
3. Commit, push, and check the Actions tab is green (Windows).
4. Tag: `git tag v<version> && git push --tags`.
5. The repository is a GitHub **template**: users click "Use this template". Existing projects update by copying changed files from the new version (scripts, agents, templates); their own data folders are not touched.

## Known limitations
- Masking finds people's names only when they follow a title or are listed in `.mask-terms`; `suggest` helps, a human must confirm. Long numbers that pass a checksum by chance are masked.
- Screenshot masking needs Tesseract, which needs admin rights to install on Windows.
- iOS needs a Mac or a device farm.
- `scripts/th.sh` one-shot runs cannot answer permission prompts; they accept file edits and run only allowed commands, and only after the folder was trusted once in an interactive `claude` session.
- Exploration records what it can reach: the web explorer does not know real passwords or OTP codes, and `adb` cannot type Arabic. The analyst must treat explored behaviour as Observed and ask.
- The analyst and the designer are AI: their registers and cases are a draft for a human, not a final answer. The approval gates, the pre-review and the benchmarks exist for that reason.
- `check-design` judges coverage by links and labels (Type, Technique), not by reading the steps: a case labelled Boundary that tests no boundary passes the check. The reviewer and the human catch that.
- The tests themselves see the test account (`TEST_USER`, `TEST_USER_PASSWORD`), `TEST_API_TOKEN` and the addresses, and with a BrowserStack web target the BrowserStack keys too (Playwright needs them to connect): an engineer agent could print them from a test it writes. Use test accounts only, never real ones. Other `.env` keys are not exported to the web and API tests (`scripts/_env.sh`); Maestro flows get every `.env` value by design, except `BROWSERSTACK_*` (the keys are not passed to local flows; a BrowserStack run sends them only to BrowserStack). `run-web` also replaces the access key with `***` in the run's reports and text evidence after a BrowserStack run.
- TestHive targets Windows only; macOS and Linux are no longer tested (the bash scripts may still work there).
