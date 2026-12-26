"""Creates a TestHive project's files from templates/ (scripts/init-project.sh)."""
import sys, os


def init_project(name):
    """Creates the project files (brief, CONTEXT, board, case sheet, registers, .env) from templates; keeps the ones that exist.
    Used by scripts/init-project.sh."""
    for d in ("workflow/intake", "test-cases", "reports", "reviews", "mobile/data", "requirements/sources", "analysis", "runs", "test-data"):
        os.makedirs(d, exist_ok=True)
    first_line = lambda p: read(p).split("\n", 1)[0] + "\n"  # a register's header only: the template's example row stays in templates/
    files = {"PROJECT_BRIEF.md": lambda: read("templates/PROJECT_BRIEF.md").replace("<PROJECT_NAME>", name),
             "workflow/BOARD.md": lambda: read("templates/BOARD.md"), "test-cases/TestCases.csv": lambda: first_line("templates/TestCases.csv"),
             "test-cases/requests.csv": lambda: read("templates/requests.csv"), ".env": lambda: read("templates/env.example"),
             "CONTEXT.md": lambda: read("templates/CONTEXT.md"), "analysis/requirements.csv": lambda: first_line("templates/requirements.csv"),
             "analysis/gaps.csv": lambda: first_line("templates/gaps.csv"), "test-data/staging.csv": lambda: first_line("templates/test-data.csv"), "reports/bugs.csv": lambda: first_line("templates/bugs.csv")}
    for path, text in files.items():
        if not os.path.exists(path): write(path, text())
    h = os.environ.get("TH_CMD", "bash scripts/hive.sh")
    return f"Project '{name}' initialised. Next: fill in CONTEXT.md and .env, then run: {h} setup --check   and   {h} check-devices"


def read(path):
    with open(path, encoding="utf-8") as f: return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f: f.write(text)
    os.replace(path + ".tmp", path)


if __name__ == "__main__":  # python scripts/lib/intake.py init "<PROJECT_NAME>"   (what scripts/init-project.sh runs)
    if len(sys.argv) != 3 or sys.argv[1] != "init": sys.exit('Usage: init-project.sh "<PROJECT_NAME>"')
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(init_project(sys.argv[2]))
