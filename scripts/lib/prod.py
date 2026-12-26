"""TestHive on production: which cases may run there. Called by scripts/_env.sh (prod_cases) and prod-approve.sh.
A run on production needs the name of the person who asked for it (--asked-by), and runs only cases of the approved design that are
tagged prod-safe, or that a person approved by ID for that environment in the last 24 hours. Every run is written down."""
import sys, os, csv, time, calendar
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design, tools, execute
from analysis import refs

sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")  # the run scripts read the IDs, also on Windows
COLS = ["At", "By", "Action", "Module", "Env", "Kind", "Cases", "Note"]
FILE = os.path.join(execute.DIR, "production.csv")
HOURS = 24


def stop(m): print("STOPPED: " + m, file=sys.stderr); sys.exit(2)


def rows():
    if not os.path.exists(FILE): return []
    with open(FILE, encoding="utf-8-sig", newline="") as f: return list(csv.DictReader(f))


def add(**r):
    os.makedirs(execute.DIR, exist_ok=True); new = not os.path.exists(FILE)
    with open(FILE, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLS, lineterminator="\n")
        if new: w.writeheader()
        w.writerow(dict(dict.fromkeys(COLS, ""), At=execute.now(), **r))


def approved(module, env):
    """The case IDs a person approved for this environment in the last HOURS."""
    out = set()
    for r in rows():
        if r["Action"] == "approve" and r["Module"] == module and r["Env"] == env:
            try: age = time.time() - calendar.timegm(time.strptime(r["At"], "%Y-%m-%dT%H:%M:%SZ"))
            except ValueError: continue
            if 0 <= age + 5 and age < HOURS * 3600: out |= set(refs(r["Cases"]))
    return out


def allowed(module, env):
    """{ID: case} that may run on this production environment."""
    b = tools.design_baseline(module)
    if not b: stop(f"{module} has no approved design: only approved cases run on production")
    ok = approved(module, env)
    return {c["ID"]: c for c in b[1] if design.active(c) and ("prod-safe" in refs(c["Tags"]) or c["ID"] in ok)}


def cmd_cases(a):
    kind, module, tag, ids = (a + [""] * 4)[:4]
    module, env, by = module.upper(), os.environ.get("TEST_ENV", ""), os.environ.get("TH_ASKED_BY", "").strip()
    if not by: stop(f"{env or 'this environment'} is production. Run there only when a person asked for this run, and name them: --asked-by \"<name>\"")
    if os.environ.get("TH_NO_PROD"): stop("repeated runs are for test environments, not production")
    can = allowed(module, env)
    want = refs(ids.replace(",", ";"))
    bad = [i for i in want if i not in can]
    if bad: stop(f"not allowed on production: {', '.join(bad)}. Only cases tagged prod-safe, or approved by a person: prod-approve.sh {module} <TC-ID> --env {env} --by <you> --reason \"...\"")
    fits = {"web": ("Web",), "api": ("API",), "mobile": ("Android", "iOS", "Both")}.get(kind)
    pick = [i for i, c in can.items() if (not want or i in want) and (not tag or tag in refs(c["Tags"])) and (want or not fits or c["Platform"] in fits)]
    if not pick: stop(f"no {kind} case of {module} may run on production (none is tagged prod-safe or approved)")
    add(By=execute.text(by), Action="run", Module=module, Env=env, Kind=kind, Cases="; ".join(pick))
    print(",".join(pick))


def cmd_approve(a):
    pos, o = execute.opts(a, ("--env", "--by", "--reason"))
    if len(pos) != 2 or not o.get("env") or not o.get("reason"): stop('Usage: prod-approve.sh <MODULE> <TC-ID>[,...] --env <name> --by <you> --reason "..."')
    execute.human("approving a case for production")
    module, ids, by = pos[0].upper(), refs(pos[1].replace(",", ";")), execute.signed(o.get("by"))
    b = tools.design_baseline(module)
    known = {c["ID"] for c in (b[1] if b else []) if design.active(c)}
    bad = [i for i in ids if i not in known]
    if bad or not ids: stop(f"not cases of the approved design of {module}: {', '.join(bad) or '(none given)'}")
    add(By=by, Action="approve", Module=module, Env=o["env"], Cases="; ".join(ids), Note=execute.text(o["reason"]))
    print(f"APPROVED for {o['env']} by {by}, for {HOURS} hours: {', '.join(ids)}")


if __name__ == "__main__":
    {"cases": cmd_cases, "approve": cmd_approve}[sys.argv[1]](sys.argv[2:])
