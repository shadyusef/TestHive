# TestHive for your team

How to hand TestHive to colleagues: who needs what, how everyone gets the project, and how work moves between people.
The person who sets it up reads all of it; everyone else reads their own row and **Every day**.

## Who needs what

| Role | Does | Needs on their PC |
|---|---|---|
| **QA lead** (sets it up once) | Creates the project repository, describes the app, adds modules, approves stages | Everything a QA engineer needs, plus a GitHub account that can create private repositories |
| **QA engineer** | Runs the agents, answers questions, reviews, approves | Git and the full TestHive setup (`.\hive setup --install`: Python, Claude Code signed in, Git Bash on Windows) |
| **Business reviewer** (Excel only) | Answers questions or reviews cases in a workbook | Excel. Nothing to install |

## Set it up once (QA lead)
1. On GitHub open the TestHive repository, click **Use this template** and create a **private** repository for the project
   (requirements and test evidence stay private). One repository per product or project.
2. Clone it on your PC and follow [QUICKSTART.md](../QUICKSTART.md) steps 2 and 3 (tools, selftest).
3. Run `.\hive init-project "<name>"`, fill in `CONTEXT.md` and `.env`, and add the first module: `.\hive stage init <MODULE>`.
4. Commit and push (see **Every day**). Add your colleagues to the GitHub repository (Settings > Collaborators or your organisation's team).

## Get the project (everyone but Excel-only reviewers)
1. Install Git (Windows: `winget install --id Git.Git -e`) or GitHub Desktop.
2. Clone the project repository once, for example into `C:\Projects\<project>`
   (GitHub Desktop: **File > Clone repository**; terminal: `git clone <repository address>`).

## Every day
1. **Get the latest work first:** GitHub Desktop **Fetch origin > Pull**, or `git pull` in the project folder.
   Do this before you answer, review or run an agent.
2. **Do your work** (QUICKSTART steps 5 to 8). Sign with your real name (`--by`, or the name column in Excel): answers, reviews, tool choices and approvals carry it.
   Test addresses go in `.env` (or `.env.<name>` per environment); both stay on your PC, so each tester sets them once.
3. **Share your work when you finish** (or before a break): GitHub Desktop **Commit to main > Push origin**, or
   ```
   git add -A
   git commit -m "SIGNUP: answered 12 questions"
   git push
   ```
   The `.gitignore` keeps out what must stay on your PC: `.env`, the masking lists, APKs, agent logs.

**Avoid stepping on each other**
- Agree who works on which module. One agent run per module at a time across the team: pull, tell the
  others, then run it.
- Answers, reviews and tool choices of different modules live in the same files (`analysis/gaps.csv`, `test-cases/TestCases.csv`, `tools/choices.csv`);
  git usually merges them. If it reports a **conflict**, do not guess: ask the QA lead. After fixing it, run
  `.\hive check-analysis <MODULE>` or `.\hive check-design <MODULE>` and push.
- Approvals are recorded in `workflow/state.json` and `workflow/APPROVALS.md`; push right after approving so nobody works on
  an old stage.

## Reviewers with Excel only
1. Make the workbook: `.\hive analysis-workbook <MODULE>` (questions) or `.\hive design-workbook <MODULE>` (test cases).
2. Email it to the reviewer. The Cover sheet tells them what to fill (the yellow columns) and to send it back.
3. When it comes back: `.\hive import-answers <MODULE> <file>` or `.\hive import-review <MODULE> <file>`. Only the rows the reviewer changed are taken, so a workbook that
   comes back late, or two copies from two reviewers, never undo newer work. A row that was also changed in TestHive since the
   workbook was made is refused and listed; compare it with the register, delete that row in the workbook (or make it match) and
   import again.
4. Commit and push.

## Things to know
- **Secrets stay on each PC.** Passwords and tokens go into `.env` by hand when a test needs them (for example `TEST_USER` and
  `TEST_USER_PASSWORD`, the test account Explore logs in with); it is never committed, and
  agents cannot read it. Each QA engineer keeps their own.
- **Explore's findings stay on the PC that ran it** (`analysis/exploration/` is not committed: logged-in pages can show account
  details). The analyst's requirements made from them are shared as usual; run Explore again on another PC if needed.
- **Masking lists are per PC too** (`.mask-terms`, `.mask-allow`): whoever reads documents with masking keeps the list of real
  names to hide. Read documents before committing them if they contain personal data.
- **Approved stages are read-only.** To change approved answers or cases, reopen the stage (`.\hive stage reopen <MODULE> <stage> --by "<name>" --comment "<why>"`);
  later stages then need a new approval.
- **Running agents uses the Claude plan** of whoever runs them (minutes per run). Answering, reviewing and approving cost nothing.
- Problems: [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
