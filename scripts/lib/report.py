"""TestHive reporting (stage 6): the bug register (reports/bugs.csv), the final HTML report of a module's approved test cycle (one
self-contained file in the style of Allure, beside the Manual and Automated reports of allure.py), the Go / No-go decision signed by a person, the check before approval and the baseline.
Called by scripts/bug.sh, report.sh, stage.sh (check --for-approval, baseline) and Studio. Formats: docs/FORMATS.md (reporting)."""
import sys, os, re, csv, json, glob, html, base64, hashlib, time, shutil, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analysis import read_csv, write_csv, die, stage_status, refs
import analysis, design, tools, automate, execute, manual, allure
from pyrun import lib_cmd

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
DIR = os.environ.get("TH_REPORTING", "reporting")
BUG_FILE = os.path.join("reports", "bugs.csv")
BUG_COLS = ["ID", "Module", "Title", "Severity", "Status", "Cases", "Cycle", "Env", "Target", "Steps", "Expected", "Actual", "Evidence",
            "Reported By", "Reported At", "Updated By", "Updated At", "Note", "External",
            "Version", "Data", "Frequency"]
SEVERITY, STATUS = ("Blocker", "Major", "Minor"), ("Open", "Fixed", "Verified", "Won't fix")
HIGH = ("P0", "P1")  # case priorities a failure of blocks a Go
STAGE_OF = {"business-analyst": "analysis", "test-designer": "design", "test-case-publisher": "design", "manual-tester": "design",  # manual-tester: the designer's name before v0.20.0
            "qa-reviewer": "design", "web-automation-engineer": "automation",
            "api-backend-test-engineer": "automation", "mobile-automation-engineer": "automation", "test-data-env-manager": "automation",
            "test-executor": "execution", "defect-triage": "execution", "testhive-lead": "lead"}
EVIDENCE = re.compile(r"(R-\d{8}-\d{2,})/(evidence/[A-Za-z0-9._/ -]{1,200})|reports/manual/[A-Z0-9]+/TC-[A-Z0-9-]+/run-\d+/[A-Za-z0-9._-]{1,100}")
NO_CASE = "no case: "  # starts the Note of a bug that no case covers
MAX_IMAGE = 300_000  # bytes of a failure screenshot embedded in the report; larger ones stay links


def now(): return execute.now()
text = execute.text


def latest(folder):
    """(version, folder) of the newest v<n> in folder, or (None, None)."""
    vs = sorted(int(d[1:]) for d in os.listdir(folder) if re.fullmatch(r"v\d+", d)) if os.path.isdir(folder) else []
    return (f"v{vs[-1]}", os.path.join(folder, f"v{vs[-1]}")) if vs else (None, None)


def read_json(p, default=None):
    try:
        with open(p, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return default


def bugs(module=None):
    rows = read_csv(BUG_FILE, BUG_COLS)
    return [b for b in rows if module is None or b["Module"].upper() == module]


def bug_problems(module):
    """Rows of the register that break its rules (an agent may write the file directly)."""
    out, seen = [], set()
    out += [f"{b['ID'] or '(no ID)'}: no Module" for b in read_csv(BUG_FILE, BUG_COLS) if not b["Module"] and b["ID"].startswith(f"BUG-{module}-")]
    for b in bugs(module):
        if not re.fullmatch(rf"BUG-{module}-\d{{3,}}", b["ID"]): out.append(f"{b['ID'] or '(no ID)'}: the ID must be BUG-{module}-<NNN>")
        if b["ID"] in seen: out.append(f"{b['ID']}: the ID is used twice")
        seen.add(b["ID"])
        if b["Severity"] not in SEVERITY: out.append(f"{b['ID']}: Severity must be one of {', '.join(SEVERITY)}")
        if b["Status"] not in STATUS: out.append(f"{b['ID']}: Status must be one of {', '.join(STATUS)}")
        if not b["Title"]: out.append(f"{b['ID']}: no title")
        if not refs(b["Cases"]) and NO_CASE not in b["Note"]: out.append(f"{b['ID']}: no case")
        if b["Status"] != "Open" and not b["Updated By"]: out.append(f"{b['ID']}: {b['Status']} without the name of who changed it")
        if any(v[:1] in ("=", "+", "-", "@") for v in b.values()): out.append(f"{b['ID']}: a cell starts with = + - or @ (Excel would read a formula)")
    return out


def frozen(module): return stage_status(module, "execution") in ("approved", "awaiting_approval")


def opts(a, names): return execute.opts(a, names)


def cmd_bug_add(a):
    pos, o = opts(a, ("--title", "--severity", "--cases", "--steps", "--expected", "--actual", "--evidence", "--target", "--by", "--no-case", "--version", "--data", "--frequency"))
    if len(pos) != 1 or not o.get("title") or o.get("severity") not in SEVERITY or bool(o.get("cases")) == bool(o.get("no-case")):
        die('Usage: bug.sh add <MODULE> --title "..." --severity Blocker|Major|Minor --cases TC-X-001[,...] | --no-case "why no case covers it" [--steps --expected --actual "..."] [--evidence R-<run>/evidence/<file> or reports/manual/...] [--version --data --frequency "..."] [--target <name>] --by <name>')
    module, by = pos[0].upper(), execute.signed(o.get("by"))
    if not execute.MODULE.fullmatch(module): die("Module code: letters and digits only")
    b = tools.design_baseline(module)
    known = {c["ID"] for c in (b[1] if b else []) if design.active(c)}
    cases = refs(o.get("cases", ""))
    bad = [c for c in cases if c not in known]
    if bad: die(f"Not active cases of the approved design of {module}: {', '.join(bad)}")
    ev = o.get("evidence", "")
    if ev and not EVIDENCE.fullmatch(ev): die("--evidence: R-<yyyymmdd>-<nn>/evidence/<file> (a file kept with a run), or reports/manual/<MODULE>/<TC-ID>/run-<n>/<file>")
    rows = read_csv(BUG_FILE, BUG_COLS)
    n = max((int(r["ID"].rsplit("-", 1)[1]) for r in rows if re.fullmatch(rf"BUG-{module}-\d+", r["ID"])), default=0) + 1
    c = execute.current(module) or {}
    bid = f"BUG-{module}-{n:03d}"
    rows.append({"ID": bid, "Module": module, "Title": text(o["title"]), "Severity": o["severity"], "Status": "Open", "Cases": "; ".join(cases),
                 "Cycle": c.get("id", ""), "Env": c.get("env", ""), "Target": re.sub(r"[^a-z0-9._-]", "", o.get("target", ""))[:40],
                 "Steps": text(o.get("steps", "")), "Expected": text(o.get("expected", "")), "Actual": text(o.get("actual", "")), "Evidence": ev,
                 "Reported By": by, "Reported At": now(), "Updated By": "", "Updated At": "", "Note": NO_CASE + text(o["no-case"]) if o.get("no-case") else "", "External": "",
                 "Version": text(o.get("version", "")), "Data": text(o.get("data", "")), "Frequency": text(o.get("frequency", ""))})
    os.makedirs(os.path.dirname(BUG_FILE), exist_ok=True); write_csv(BUG_FILE, BUG_COLS, rows)
    linked = []
    if c and not frozen(module) and not os.environ.get("TH_JOB"):  # a person reports it: the cycle's failed automated tests get the bug too
        auto = {x["ID"] for x in execute.scope(module) if x["kind"] != "manual"}
        ln = [{"At": now(), "By": by, "Action": "bug", "ID": i, "Result": "", "Bug": bid, "Note": ""} for i in cases if i in auto]
        if ln: execute.append(module, c, ln); linked = [r["ID"] for r in ln]
    print(f"BUG {bid} ({o['severity']}): {text(o['title'])}" + (f"; linked in cycle {c['id']} to {', '.join(linked)}" if linked else ""))


def cmd_bug_status(a):
    pos, o = opts(a, ("--by", "--note"))
    if len(pos) != 3 or pos[2] not in STATUS: die("Usage: bug.sh status <MODULE> BUG-<MODULE>-<NNN> Open|Fixed|Verified|\"Won't fix\" --by <you> [--note \"...\"]")
    execute.human("changing a bug's status")
    module, bid, st, by = pos[0].upper(), pos[1], pos[2], execute.signed(o.get("by"))
    rows = read_csv(BUG_FILE, BUG_COLS)
    row = next((r for r in rows if r["ID"] == bid and r["Module"].upper() == module), None)
    if not row: die(f"No bug {bid} in {BUG_FILE} for {module}")
    row.update({"Status": st, "Updated By": by, "Updated At": now(), "Note": "; ".join(x for x in (row["Note"] if NO_CASE in row["Note"] else "", text(o.get("note", ""))) if x) or row["Note"]})
    write_csv(BUG_FILE, BUG_COLS, rows)
    c = execute.current(module)
    if st == "Fixed" and c and not frozen(module):
        execute.append(module, c, [{"At": now(), "By": by, "Action": "fixed", "ID": "", "Result": "", "Bug": bid, "Note": text(o.get("note", ""))}])
        print(f"BUG {bid}: Fixed by {by}; its cases are due for a retest in cycle {c['id']}")
    else: print(f"BUG {bid}: {st} by {by}")


def cmd_bug_list(a):
    if len(a) != 1: die("Usage: bug.sh list <MODULE>")
    module = a[0].upper()
    for b in bugs(module): print(f"{b['ID']:<16} {b['Severity']:<8} {b['Status']:<10} {b['Cases']:<30} {b['Title']}")
    for p in bug_problems(module): print("  problem: " + p)


# ---------- the report ----------

def gather(module):
    """Everything the report shows, from the approved test cycle (execution baseline), the design, the requirements and the register."""
    ev, ed = latest(os.path.join(execute.DIR, "baseline", module))
    if not ev: return None
    meta = read_json(os.path.join(ed, "meta.json"), {})
    dv = tools.design_baseline(module)
    cases = {c["ID"]: c for c in (dv[1] if dv else [])}
    av, ad = latest(os.path.join(analysis.DIR, "baseline", module))
    reqs = read_csv(os.path.join(ad, "requirements.csv"), analysis.REQ_COLS) if ad else []
    cyc = meta.get("cycle", {}); live = {x["ID"]: x for x in ((execute.status(module, cyc) if cyc.get("id") else None) or {}).get("cases", [])}  # notes and names, not results
    rows = []
    for i, r in meta.get("cases", {}).items():
        c = cases.get(i, {})
        rows.append({"ID": i, "Title": c.get("Title", ""), "Priority": c.get("Priority", ""), "Type": c.get("Type", ""), "Requirements": refs(c.get("Requirements", "")),
                     "kind": r.get("kind", ""), "result": r.get("result", ""), "bug": r.get("bug", ""), "flaky": r.get("flaky", False), "quarantine": r.get("quarantine", ""),
                     "note": live.get(i, {}).get("note", ""), "by": live.get(i, {}).get("by", "")})
    bs = bugs(module)
    open_ = [b for b in bs if b["Status"] in ("Open",)]
    sev = {s: [b for b in open_ if b["Severity"] == s] for s in SEVERITY}
    high_cases = {r["ID"] for r in rows if r["Priority"] in HIGH}
    nogo = [f"{b['ID']} (Blocker) is open: {b['Title']}" for b in sev["Blocker"]]
    nogo += [f"{b['ID']} (Major) is open on a {'/'.join(HIGH)} case: {b['Title']}" for b in sev["Major"] if set(refs(b["Cases"])) & high_cases]
    nogo += [f"{r['ID']} ({r['Priority']}) {'failed' if r['result'] == 'failed' else 'fails on a known bug'}: {r['Title']}" for r in rows if r["Priority"] in HIGH and r["result"] in ("failed", "known-bug")]
    nogo += [f"{r['ID']} was not run" for r in rows if r["result"] == "not-run"]
    risks = [f"{r['ID']} is quarantined: {r['quarantine']}" for r in rows if r["quarantine"]] + [f"{r['ID']} was blocked" for r in rows if r["result"] == "blocked"]
    risks += [f"{b['ID']} ({b['Severity']}) is open: {b['Title']}" for b in sev["Major"] + sev["Minor"] if not any(b["ID"] in n for n in nogo)]
    risks += [f"contract: {f['endpoint']} fails on {f['bug']}" for f in (meta.get("contract") or {}).get("failed", []) if f.get("bug")]
    cover = []
    for q in reqs:
        if q["Status"] == "Removed": continue
        cs = [r for r in rows if q["ID"] in r["Requirements"]]
        state = "not covered" if not cs else "failing" if any(r["result"] in ("failed", "known-bug") for r in cs) else \
                "partly run" if any(r["result"] in ("blocked", "not-run") for r in cs) else "passed"
        cover.append({"ID": q["ID"], "Text": q["Text"], "Priority": q["Priority"], "cases": [r["ID"] for r in cs], "state": state})
    trend = []
    for n in sorted(execute.cycles(module)):
        c = read_json(os.path.join(execute.DIR, module, f"C{n}", "cycle.json"))
        s = execute.status(module, c) if c else None
        if s: trend.append({"cycle": c["id"], "name": c["name"], "cases": len(s["cases"]), "passed": sum(1 for x in s["cases"] if x["result"] == "passed")})
    runs = []
    for d in sorted(glob.glob(os.path.join(os.environ.get("TH_RUNS", "runs"), "R-*", "meta.json"))):
        m = read_json(d, {})
        if m.get("module") == module and m.get("kind") in ("web", "api", "mobile", "contract"):
            t = m.get("totals", {}); runs.append({"run": m.get("run_id"), "at": m.get("collected_at", ""), "kind": m["kind"], "passed": t.get("passed", 0), "total": t.get("total", 0)})
    cost = {}
    for d in glob.glob(os.path.join("runs", "agents", "*", "meta.json")):
        j = read_json(d, {})
        if j.get("module") == module and j.get("cost_usd") is not None:
            k = STAGE_OF.get(j.get("agent", ""), "other"); cost.setdefault(k, [0.0, 0]); cost[k][0] += float(j["cost_usd"]); cost[k][1] += 1
    shots = {}
    for r in rows:
        if r["result"] not in ("failed", "known-bug"): continue
        for rid in meta.get("runs", []):
            res = read_json(os.path.join(os.environ.get("TH_RUNS", "runs"), rid, "results.json"), {})
            for x in res.get("cases", []):
                if x.get("id") == r["ID"] and x.get("status") != "passed":
                    for e in x.get("evidence", []):
                        top = os.path.realpath(os.path.join(os.environ.get("TH_RUNS", "runs"), rid, "evidence")) + os.sep
                        p = os.path.realpath(os.path.join(os.environ.get("TH_RUNS", "runs"), rid, e))
                        if p.startswith(top) and e.lower().endswith(".png") and os.path.isfile(p) and os.path.getsize(p) <= MAX_IMAGE and r["ID"] not in shots:
                            with open(p, "rb") as f: shots[r["ID"]] = (f"{rid}/{e}", base64.b64encode(f.read()).decode())
    for p in manual.proposals(module):  # a failure by hand: the last screenshot of the step that failed
        if p["ID"] not in {r["ID"] for r in rows if r["result"] == "failed"} or p["Cycle"] != cyc.get("id") or p["Final Result"] != "Failed": continue
        for folder in reversed(refs(p["Evidence"])):
            top = os.path.realpath(manual.DIR) + os.sep
            f = next((os.path.join(folder, x["file"]) for x in reversed(manual.steps(folder)) if str(x["step"]) == p["Step"] and x["file"].endswith(".png")), "")
            if f and os.path.realpath(f).startswith(top) and os.path.isfile(f) and os.path.getsize(f) <= MAX_IMAGE:
                with open(f, "rb") as h: shots[p["ID"]] = (f.replace(os.sep, "/"), base64.b64encode(h.read()).decode())
                break
    n = {"manual": allure.counts([r for r in rows if r["kind"] == "manual"]), "automated": allure.counts([r for r in rows if r["kind"] != "manual"]), "all": allure.counts(rows)}
    suggestion = "No-go" if nogo else "Go with risks" if risks else "Go"
    return {"module": module, "execution": ev, "meta": meta, "design": dv[0] if dv else "", "analysis": av or "", "cases": rows, "bugs": bs, "nogo": nogo,
            "risks": risks, "suggestion": suggestion, "cover": cover, "trend": trend, "runs": runs, "cost": cost, "shots": shots,
            "decision": read_json(os.path.join(DIR, module, "decision.json")), "bugs_sha": sha_file(BUG_FILE),
            "counts": n, "title": allure.title("Final", module, cyc), "version": allure.version(module, cyc), "design_cases": cases,
            "data": sorted({x for r in rows for x in manual.data.ID.findall(" ".join(cases.get(r["ID"], {}).values()))}),
            "observations": [o for o in read_csv(os.path.join(manual.DIR, f"{module}-observations.csv"), manual.OBS_COLS) if o["Cycle"] == cyc.get("id")],
            "parts": {k: allure.path(module, k) for k in allure.TYPES if part_ok(module, k)}}


def part_ok(module, kind):
    """The Manual or Automated report exists and is the one report.sh built for this cycle."""
    sha = (read_json(built_path(module), {}).get("parts") or {}).get(kind)
    return bool(sha) and sha == sha_file(allure.path(module, kind))


def sha_file(p):
    try:
        with open(p, "rb") as f: return hashlib.sha256(f.read()).hexdigest()
    except OSError: return ""


def report_path(module): return os.path.join("reports", f"{module}-report.html")


# The report's one script (tabs and the case filter). Only it may run: the CSP names it by its hash, here and where Studio serves the file.
SCRIPT = """const $=s=>document.querySelectorAll(s),q=document.getElementById('q'),p=document.getElementById('p');let r='';
function f(){const t=q.value.toLowerCase();$('.case').forEach(x=>{x.hidden=!!((r&&x.dataset.r!==r)||(p.value&&x.dataset.p!==p.value)||(t&&!x.textContent.toLowerCase().includes(t)))});$('.group').forEach(g=>{g.hidden=!g.querySelector('.case:not([hidden])')})}
function show(id){$('.tab').forEach(t=>{const on=t.dataset.t===id;t.setAttribute('aria-selected',on)});$('.panel').forEach(x=>{x.hidden=x.id!==id})}
$('.tab').forEach(t=>t.onclick=()=>show(t.dataset.t));$('.st').forEach(b=>b.onclick=()=>{r=b.dataset.r;$('.st').forEach(x=>x.setAttribute('aria-pressed',x===b));f()});
q.oninput=f;p.onchange=f;
document.body.classList.add('js');show('cases');window.onbeforeprint=()=>$('.panel').forEach(x=>{x.hidden=false});"""
CSP = ("default-src 'none'; img-src data:; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; script-src 'sha256-"
       + base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode() + "'")


def built_path(module): return os.path.join(DIR, module, "built.json")  # the report's checksum, where agents cannot write


def bars(points, label):
    """A small inline bar chart (SVG) of pass rates: [(name, passed, total)]."""
    if not points: return '<p class="muted">No data yet.</p>'
    w, h = max(240, 44 * len(points)), 110
    top = 16  # room for the 100% label above a full bar
    out = [f'<svg viewBox="0 0 {w} {h + top + 34}" width="{w}" height="{h + top + 34}" role="img" aria-label="{html.escape(label)}">']
    for i, (n, p, t) in enumerate(points):
        rate = p / t if t else 0; bh = round(rate * h); x = 10 + i * 44
        out.append(f'<rect x="{x}" y="{top + h - bh}" width="30" height="{bh}" rx="3" class="bar"><title>{html.escape(n)}: {p}/{t}</title></rect>'
                   f'<text x="{x + 15}" y="{top + h - bh - 4}" text-anchor="middle" class="v">{round(rate * 100)}%</text>'
                   f'<text x="{x + 15}" y="{top + h + 16}" text-anchor="middle" class="l">{html.escape(n[:7])}</text>')
    return "".join(out) + "</svg>"


def ring(n):
    """The results as a ring, like Allure's: failed, blocked, not run, passed, with the pass rate inside."""
    total, r, at, out = max(n["total"], 1), 40, 0.0, []
    around = 2 * 3.14159265 * r
    for k, cls in (("passed", "ok"), ("failed", "bad"), ("blocked", "warn"), ("not_run", "off")):
        part = n[k] / total * around
        if part: out.append(f'<circle r="{r}" cx="50" cy="50" class="{cls}" stroke-dasharray="{max(part - 1.5, 0.5):.2f} {around:.2f}" stroke-dashoffset="{-at:.2f}"/>')
        at += part
    return f'<svg class="ring" viewBox="0 0 100 100" width="104" height="104" role="img" aria-label="{allure.say(n)}"><g transform="rotate(-90 50 50)">{"".join(out)}</g><text x="50" y="56" text-anchor="middle">{int(100 * n["passed"] / total)}%</text></svg>'


STYLE = """:root{--page:#eff3f6;--card:#fff;--fg:#21252b;--muted:#5f6b7a;--line:#d9e0e7;--soft:#eef2f5;--ok:#35c759;--okt:#1c7a35;--bad:#fb3b30;--badt:#c4241b;--warn:#f0a02a;--warnt:#8a5a00;--off:#9aa5b1;--accent:#6d4bc4}
@media (prefers-color-scheme:dark){:root{--page:#14171c;--card:#1d2127;--fg:#e9edf2;--muted:#9ba7b4;--line:#323841;--soft:#272c34;--okt:#5ddb7b;--badt:#ff7b72;--warnt:#f0b856;--accent:#a68cf0}}
*{box-sizing:border-box}body{background:var(--page);color:var(--fg);font:15px/1.5 system-ui,"Segoe UI",sans-serif;margin:0;padding:24px 12px}main{background:var(--card);border-radius:12px;max-width:980px;margin:0 auto;padding:24px}
header{display:flex;gap:16px;justify-content:space-between;align-items:flex-start}h1{font-size:21px;line-height:1.3;margin:0}h2{font-size:16px;margin:24px 0 8px}.muted{color:var(--muted);font-size:13px}p{margin:8px 0}a{color:var(--accent)}
.ring{flex:none}.ring circle{fill:none;stroke-width:9}.ring .ok{stroke:var(--ok)}.ring .bad{stroke:var(--bad)}.ring .warn{stroke:var(--warn)}.ring .off{stroke:var(--off)}.ring text{fill:var(--fg);font-size:18px;font-weight:600}
.decision{border-left:3px solid var(--off);background:var(--soft);padding:12px 16px;border-radius:6px;margin:16px 0}.decision.ok{border-color:var(--ok)}.decision.warn{border-color:var(--warn)}.decision.bad{border-color:var(--bad)}.decision ul{margin:4px 0;padding-left:20px}
dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:4px 24px;margin:8px 0}dl div{display:flex;gap:12px}dt{color:var(--muted);flex:0 0 110px}dd{margin:0;overflow-wrap:anywhere}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{border-bottom:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}th{color:var(--muted);font-weight:500}.num td:not(:first-child),.num th:not(:first-child){text-align:right;font-variant-numeric:tabular-nums}.num tr:last-child{font-weight:600}
.id{white-space:nowrap;font-family:ui-monospace,Consolas,monospace;font-size:13px}nav{display:none;gap:4px;border-bottom:1px solid var(--line);margin-top:20px;overflow-x:auto}.js nav{display:flex}
button{font:inherit;color:inherit;background:none;border:0;cursor:pointer}.tab{padding:8px 12px;border-bottom:2px solid transparent;white-space:nowrap}.tab[aria-selected=true]{border-color:var(--accent);font-weight:600}
.badge{background:var(--soft);border-radius:10px;padding:0 8px;font-size:12px;margin-left:4px}.badge.bad{background:var(--bad);color:#fff}.tools{display:none;flex-wrap:wrap;gap:8px;margin:12px 0}.js .tools{display:flex}
input,select{font:inherit;padding:6px 10px;background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:6px}input{flex:1 1 220px}.st{padding:5px 10px;border:1px solid var(--line);border-radius:6px}.st[aria-pressed=true]{background:var(--soft);border-color:var(--accent)}
.group h3{font-size:14px;margin:16px 0 4px}details.case,details.bug{border-bottom:1px solid var(--line)}summary{cursor:pointer;display:flex;gap:10px;padding:8px 4px;align-items:baseline;list-style:none}summary::-webkit-details-marker{display:none}summary:hover{background:var(--soft)}summary .t{flex:1;overflow-wrap:anywhere}
.dot{flex:none;width:10px;height:10px;border-radius:50%;background:var(--off)}.dot.passed{background:var(--ok)}.dot.failed,.dot.known-bug{background:var(--bad)}.dot.blocked{background:var(--warn)}
.pill{white-space:nowrap;font-size:13px}.pill.passed,.pill.Verified,.pill.Fixed{color:var(--okt)}.pill.failed,.pill.known-bug,.pill.failing,.pill.not-covered,.pill.Blocker,.pill.Major{color:var(--badt)}.pill.blocked,.pill.partly-run{color:var(--warnt)}
.body{padding:4px 4px 16px 24px}.body p{white-space:pre-line}img{max-width:100%;max-height:640px;border:1px solid var(--line);border-radius:6px;margin-top:6px}svg .bar{fill:var(--ok)}svg text{fill:var(--fg);font-size:11px}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}@media (max-width:560px){main{padding:16px}.ring{width:76px;height:76px}summary .p,summary .id{display:none}}@media print{body{background:none;padding:0}nav,.tools{display:none!important}}"""


def build_html(d):
    e = lambda v: html.escape(str(v if v is not None else ""))
    c, cs, m, n = d["meta"].get("cycle", {}), d["cases"], d["meta"], d["counts"]
    dec, tone = d["decision"], {"Go": "ok", "Go with risks": "warn", "No-go": "bad"}[d["suggestion"]]
    built = {"module": d["module"], "execution": d["execution"], "bugs_sha": d["bugs_sha"], "built_at": now(), "suggestion": d["suggestion"]}
    para = lambda k, v: f"<p><b>{k}:</b> {e(v)}</p>" if v else ""
    lists = lambda k, xs: f"<p>{k}</p><ul>{''.join(f'<li>{e(x)}</li>' for x in xs)}</ul>" if xs else ""
    link = lambda kind: f'<a href="{e(os.path.basename(d["parts"][kind]))}">{allure.TYPES[kind]} report</a>' if d["parts"].get(kind) else ""
    # links work beside this file: the three reports are shared together
    totals = "".join(f"<tr><td>{k}{' · ' + link(t) if t and link(t) else ''}</td><td>{x['total']}</td><td>{x['passed']}</td><td>{x['failed']}</td><td>{x['blocked']}</td><td>{x['not_run']}</td></tr>"
                     for k, t, x in (("Manual", "manual", n["manual"]), ("Automated", "automated", n["automated"]), ("Together", "", n["all"])))
    def case(x):
        k, shot = d["design_cases"].get(x["ID"], {}), d["shots"].get(x["ID"])
        img = f'<img alt="Screenshot of {e(x["ID"])}" src="data:image/png;base64,{shot[1]}"><div class="muted">{e(shot[0])}</div>' if shot else ""
        return (f'<details class="case" data-r="{e(x["result"])}" data-p="{e(x["Priority"])}"><summary><span class="dot {e(x["result"])}"></span><span class="id">{e(x["ID"])}</span><span class="t">{e(x["Title"])}</span><span class="muted p">{e(x["Priority"])}</span>'
                f'<span class="pill {e(x["result"])}">{e(x["result"])}{" · flaky" if x["flaky"] else ""}{" · quarantined" if x["quarantine"] else ""}{" · " + e(x["bug"]) if x["bug"] else ""}</span></summary><div class="body">'
                + para("Steps", k.get("Steps")) + para("Expected", k.get("Expected Result")) + para("Result", x["note"]) + para("Confirmed by", x["by"]) + para("Quarantined", x["quarantine"]) + para("Data", k.get("Test Data"))
                + para("Requirements", ", ".join(x["Requirements"])) + (f"<p class=\"muted\">Every step and its evidence: {link('manual' if x['kind'] == 'manual' else 'automated')}</p>" if link("manual" if x["kind"] == "manual" else "automated") else "") + img + "</div></details>")
    groups = "".join(f'<div class="group"><h3>{t} <span class="badge">{len(g)}</span></h3>{"".join(case(x) for x in g)}</div>'
                     for t, g in (("By hand", [x for x in cs if x["kind"] == "manual"]), *((k, [x for x in cs if x["kind"] == v]) for k, v in (("Web tests", "web"), ("API tests", "api"), ("Mobile tests", "mobile")))) if g)
    ext = lambda v: f'<a href="{e(v)}">{e(v)}</a>' if re.fullmatch(r"https?://[^\s\"'<>]+", v) else e(v)
    bugs_ = "".join(f'<details class="bug"><summary><span class="id">{e(b["ID"])}</span><span class="t">{e(b["Title"])}</span><span class="pill {e(b["Severity"])}">{e(b["Severity"])}</span><span class="pill {e(b["Status"].split()[0])}">{e(b["Status"])}</span></summary><div class="body">'
                    + para("Steps", b["Steps"]) + para("Expected", b["Expected"]) + para("Actual", b["Actual"]) + para("Cases", b["Cases"] or "none covers it") + para("Found in", " ".join(x for x in (b["Cycle"], b["Env"], b["Target"], b["Version"]) if x))
                    + para("Data", b["Data"]) + para("How often", b["Frequency"]) + para("Evidence", b["Evidence"]) + para("Note", b["Note"]) + (f"<p><b>In Azure or Jira:</b> {ext(b['External'])}</p>" if b["External"] else "") + "</div></details>" for b in d["bugs"])
    cover = "".join(f'<tr><td class="id">{e(q["ID"])}</td><td>{e(q["Priority"])}</td><td>{e(q["Text"])}</td><td>{e(", ".join(q["cases"]))}</td><td><span class="pill {e(q["state"]).replace(" ", "-")}">{e(q["state"])}</span></td></tr>' for q in d["cover"])
    ct = m.get("contract")
    contract_ = "" if not ct else f"<h2>API contract</h2><p>Compared with the specification in run {e(ct.get('run') or 'none')}: " + (f"{len(ct['failed'])} endpoints answer differently.</p><ul>" + "".join(f"<li>{e(x['endpoint'])}: {e(x['bug'] or 'no bug')}</li>" for x in ct["failed"]) + "</ul>" if ct.get("failed") else "every endpoint answers as specified.</p>")
    seen = "".join(f"<li>{e(o['Observation'])}{' (' + e(o['Case']) + ')' if o['Case'] else ''}</li>" for o in d["observations"])
    cost = "".join(f'<tr><td>{e(k)}</td><td>{v[1]}</td><td>${v[0]:.2f}</td></tr>' for k, v in sorted(d["cost"].items())) or '<tr><td colspan="3" class="muted">No agent runs with a cost recorded.</td></tr>'
    info = [("Environment", c.get("env") or "the default environment"), ("Version", d["version"] or "not recorded"), ("Cycle", f"{c.get('id')} {c.get('name')}"), ("Started", f"{c.get('started_at')} by {c.get('started_by')}"),
            ("Approved", f"{m.get('approved_at')} by {m.get('approved_by')}"), ("Test data", ", ".join(d["data"]) or "none named"), ("Test runs", len(m.get("runs", []))), ("Based on", f"requirements {d['analysis'] or '-'}, cases {d['design'] or '-'}, results {d['execution']}")]
    notrun = [f"{x['ID']} {x['Title']}: {x['result'].replace('-', ' ')}{': ' + x['note'] if x['note'] else ''}" for x in cs if x["result"] in ("blocked", "not-run")] + [f"{q['ID']} has no case: {q['Text']}" for q in d["cover"] if q["state"] == "not covered"]
    res = [(k, l, sum(1 for x in cs if x["result"] == k)) for k, l in (("passed", "Passed"), ("failed", "Failed"), ("known-bug", "Known bug"), ("blocked", "Blocked"), ("not-run", "Not run"))]
    open_ = sum(1 for b in d["bugs"] if b["Status"] == "Open"); tabs = (("cases", "Cases", len(cs), ""), ("bugs", "Bugs", open_, "bad" if open_ else ""), ("reqs", "Requirements", len(d["cover"]), ""), ("risks", "Not tested and risks", len(notrun) + len(d["risks"]), ""), ("info", "Details", "", ""))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<title>{e(d['title'])}</title><style>{STYLE}</style></head><body>
<!-- testhive-report {json.dumps(built)} -->
<main><header><div><h1>{e(d['title'])}</h1><p class="muted">Built {e(built['built_at'])} by TestHive from the approved test cycle. {e(allure.say(n['all']))}.</p></div>{ring(n['all'])}</header>
<div class="decision {tone}"><b>TestHive suggests: {e(d['suggestion'])}</b>{lists('Why not:', d['nogo'])}
{f"<p><b>Decision: {e(dec['decision'])}</b> by {e(dec['by'])} on {e(dec['at'])}: {e(dec['reason'])}</p>" if dec else '<p class="muted">No decision recorded yet: a named person decides Go or No-go.</p>'}</div>
<div class="wrap"><table class="num"><thead><tr><th>Results</th><th>Cases</th><th>Passed</th><th>Failed</th><th>Blocked</th><th>Not run</th></tr></thead><tbody>{totals}</tbody></table></div>
<nav role="tablist">{''.join(f'<button class="tab" role="tab" data-t="{i}">{t}{f"<span class=\"badge {b}\">{k}</span>" if k != "" else ""}</button>' for i, t, k, b in tabs)}</nav>
<section class="panel" id="cases"><h2>Every case</h2><div class="tools"><input id="q" type="search" placeholder="Search cases" aria-label="Search the cases"><select id="p" aria-label="Priority"><option value="">every priority</option>{''.join(f'<option>{x}</option>' for x in sorted({x['Priority'] for x in cs if x['Priority']}))}</select>
<button class="st" data-r="" aria-pressed="true">All {len(cs)}</button>{''.join(f'<button class="st" data-r="{k}" aria-pressed="false">{l} {x}</button>' for k, l, x in res if x)}</div>{groups or '<p class="muted">No functional case.</p>'}</section>
<section class="panel" id="bugs"><h2>Bugs</h2>{bugs_ or '<p class="muted">No bugs reported.</p>'}</section>
<section class="panel" id="reqs"><h2>Requirements</h2><div class="wrap"><table><thead><tr><th>ID</th><th>P</th><th>Requirement</th><th>Cases</th><th>State</th></tr></thead><tbody>{cover or '<tr><td colspan="5" class="muted">No approved requirements.</td></tr>'}</tbody></table></div></section>
<section class="panel" id="risks"><h2>Not tested</h2>{lists('', notrun) or '<p class="muted">Every case ran and every requirement has a case.</p>'}<h2>Risks to accept</h2>{lists('', d['risks']) or '<p class="muted">None known.</p>'}{contract_}{f'<h2>Noticed while testing</h2><ul>{seen}</ul>' if seen else ''}</section>
<section class="panel" id="info"><h2>What was tested</h2><dl>{''.join(f'<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>' for k, v in info)}</dl>
<h2>Pass rate per test cycle</h2><div class="wrap">{bars([(t['cycle'], t['passed'], t['cases']) for t in d['trend']], 'Pass rate per cycle')}</div>
<h2>Pass rate per run</h2><div class="wrap">{bars([(x['run'][-5:], x['passed'], x['total']) for x in d['runs'][-20:]], 'Pass rate per run')}</div>
<h2>Cost of the agents</h2><div class="wrap"><table><thead><tr><th>Stage</th><th>Agent runs</th><th>Cost (as reported by Claude Code)</th></tr></thead><tbody>{cost}</tbody></table></div>
<p class="muted">Videos, traces and API logs stay in runs/ and reports/manual/ on the PC that ran the tests.</p></section></main>
<script>{SCRIPT}</script></body></html>""", built


def report_meta(p, module=None):
    """The report's header, or None when it is missing, unreadable, or not the file report.py wrote (its checksum in reporting/<M>/built.json)."""
    try:
        with open(p, encoding="utf-8") as f: head = f.read(20000)
        m = re.search(r"<!-- testhive-report (\{.*?\}) -->", head)
        meta = json.loads(m[1]) if m else None
    except (OSError, ValueError): return None
    if not isinstance(meta, dict) or not all(isinstance(meta.get(k), str) for k in ("module", "execution", "bugs_sha", "built_at", "suggestion")): return None
    b = read_json(built_path(module or meta["module"]), {})
    return meta if b.get("sha") == sha_file(p) else None


def cmd_part(kind, a):
    """The Manual or Automated report of the current cycle, also while it is running."""
    if len(a) != 1 or not execute.MODULE.fullmatch(a[0].upper()): die(f"Usage: report.sh {kind} <MODULE>")
    module = a[0].upper(); out, n = allure.build(module, kind)
    if not out: print(f"No {kind} cases in the cycle of {module}: no {allure.TYPES[kind]} report"); return
    b = read_json(built_path(module), {}); b.setdefault("parts", {})[kind] = sha_file(out)
    os.makedirs(os.path.join(DIR, module), exist_ok=True); automate.write_json(built_path(module), b)
    print(f"{allure.TYPES[kind].upper()} REPORT {module}: {out.replace(os.sep, '/')} ({allure.say(n)})")


def cmd_build(a):
    """The three reports of the approved cycle; "--final" builds only the final one again (after a decision)."""
    final, a = "--final" in a, [x for x in a if x != "--final"]
    if len(a) != 1: die("Usage: report.sh <MODULE>")
    module = a[0].upper()
    if not execute.MODULE.fullmatch(module): die("Module code: letters and digits only")
    if stage_status(module, "execution") != "approved": die(f"BLOCKED: the execution of {module} is not approved yet: the report is built from the approved test cycle (report.sh manual|automated {module} works before)", 2)
    if not final:
        if allure.ready():
            for k in allure.TYPES: cmd_part(k, [module])
        else:
            for k in allure.TYPES:  # an old one would not match the final report
                if os.path.exists(allure.path(module, k)): os.remove(allure.path(module, k))
            print(f"  warning: Allure is not installed, so the Manual and Automated reports were not built: {os.environ.get('TH_CMD', 'bash scripts/hive.sh')} setup --install")
    d = gather(module)
    for k in d["parts"]:  # the same numbers in every report, or no report
        live = allure.counts([x for x in execute.status(module)["cases"] if (x["kind"] == "manual") == (k == "manual")])
        if live != d["counts"][k]: die(f"The {allure.TYPES[k]} report does not match the approved cycle: {allure.say(live)}, approved: {allure.say(d['counts'][k])}")
    page, built = build_html(d)
    os.makedirs("reports", exist_ok=True)
    with open(report_path(module) + ".tmp", "w", encoding="utf-8", newline="\n") as f: f.write(page)
    os.replace(report_path(module) + ".tmp", report_path(module))
    os.makedirs(os.path.join(DIR, module), exist_ok=True)
    automate.write_json(built_path(module), {"sha": sha_file(report_path(module)), "built_at": built["built_at"], "parts": read_json(built_path(module), {}).get("parts") or {}})
    if stage_status(module, "reporting") == "pending": subprocess.run(lib_cmd("stage.py", "start", module, "reporting"))
    print(f"REPORT {module}: {report_path(module).replace(os.sep, '/')} ({allure.say(d['counts']['all'])}; TestHive suggests {d['suggestion']}; {len(d['nogo'])} reasons against, {len(d['risks'])} risks)")


def cmd_decide(a):
    pos, o = opts(a, ("--reason", "--by"))
    if len(pos) != 2 or pos[1] not in ("Go", "No-go") or not o.get("reason"): die('Usage: report.sh decide <MODULE> Go|No-go --reason "..." --by <you>')
    execute.human("the release decision")
    module, by = pos[0].upper(), execute.signed(o.get("by"))
    if not execute.MODULE.fullmatch(module): die("Module code: letters and digits only")
    if stage_status(module, "reporting") in ("approved", "awaiting_approval"): die(f"BLOCKED: the reporting of {module} is {stage_status(module, 'reporting').replace('_', ' ')}: reopen or reject it to change the decision", 2)
    rm = report_meta(report_path(module), module)
    if not rm: die(f"Build the report first: report.sh {module}")
    if (rm["execution"], rm["bugs_sha"]) != (latest(os.path.join(execute.DIR, "baseline", module))[0], sha_file(BUG_FILE)):
        die(f"BLOCKED: the report is older than the approved cycle or the bug register: build it again (report.sh {module}), then decide", 2)
    if pos[1] == "Go" and any(b["Severity"] == "Blocker" and b["Status"] == "Open" for b in bugs(module)): die("BLOCKED: Go with an open Blocker bug: fix it or decide No-go", 2)
    os.makedirs(os.path.join(DIR, module), exist_ok=True)
    automate.write_json(os.path.join(DIR, module, "decision.json"), {"decision": pos[1], "reason": text(o["reason"]), "by": by, "at": now(),
                        "execution": rm["execution"], "bugs_sha": rm["bugs_sha"], "suggestion": rm["suggestion"]})  # what it was decided on
    if subprocess.run(lib_cmd("report.py", "build", module, "--final"), capture_output=True).returncode: die("The decision is recorded, but the report could not be built again: run report.sh")  # the report shows it
    print(f"DECISION {module}: {pos[1]} by {by}")


def problems(module, for_approval=False):
    err, warn = [], []
    if stage_status(module, "execution") != "approved": return [f"the execution of {module} is not approved yet"], []
    err += bug_problems(module)
    rm, ev = report_meta(report_path(module), module), latest(os.path.join(execute.DIR, "baseline", module))[0]
    if not rm: err.append(f"no report yet (or not the one report.sh built): report.sh {module}")
    elif rm["execution"] != ev or rm["bugs_sha"] != sha_file(BUG_FILE): err.append("the report is older than the approved cycle or the bug register: build it again")
    dec = read_json(os.path.join(DIR, module, "decision.json"))
    if not dec: err.append("no Go / No-go decision yet: report.sh decide (or the Reports tab)")
    elif (dec.get("execution"), dec.get("bugs_sha")) != (ev, sha_file(BUG_FILE)): err.append("the cycle or the bugs changed since the decision: decide again")
    if dec and dec["decision"] == "Go" and any(b["Severity"] == "Blocker" and b["Status"] == "Open" for b in bugs(module)): err.append("Go with an open Blocker bug")
    if rm and dec and dec["decision"] == "Go" and rm.get("suggestion") == "No-go": warn.append("Go although TestHive suggests No-go: the reason is in the decision")
    warn += [f"the {allure.TYPES[k]} report is missing: report.sh {module} (it needs Allure)" for k in allure.TYPES if not part_ok(module, k) and any((x["kind"] == "manual") == (k == "manual") for x in (execute.status(module) or {"cases": []})["cases"])]
    warn += [f"{b['ID']} ({b['Severity']}) is still open" for b in bugs(module) if b["Status"] == "Open"]
    return err, warn


def cmd_check(a):
    module = next((x.upper() for x in a if not x.startswith("--")), None)
    if not module: die("Usage: report.sh check <MODULE> [--for-approval]")
    err, warn = problems(module, "--for-approval" in a)
    for w in warn: print("  warning: " + w)
    if err: print(f"REPORTING NOT OK (module {module}):\n" + "\n".join("- " + x for x in err)); sys.exit(1)
    print(f"REPORTING OK (module {module})")


def cmd_baseline(a):
    if len(a) < 2: die("Usage: report.py baseline <MODULE> <approved-by>")
    module, by = a[0].upper(), a[1]
    base = os.path.join(DIR, "baseline", module); os.makedirs(base, exist_ok=True)
    v = f"v{max((int(x[1:]) for x in os.listdir(base) if re.fullmatch(r'v\d+', x)), default=0) + 1}"
    out = os.path.join(base, v); os.makedirs(out)
    shutil.copyfile(report_path(module), os.path.join(out, "report.html"))
    shutil.copyfile(BUG_FILE, os.path.join(out, "bugs.csv")) if os.path.exists(BUG_FILE) else None
    automate.write_json(os.path.join(out, "meta.json"), {"module": module, "version": v, "approved_by": by, "approved_at": now(),
        "decision": read_json(os.path.join(DIR, module, "decision.json")), "report": report_meta(report_path(module), module),
        "parts": read_json(built_path(module), {}).get("parts") or {},  # checksums of the Manual and Automated reports (too large to keep in git)
        "files": {f: sha_file(os.path.join(out, f)) for f in ("report.html", "bugs.csv") if os.path.exists(os.path.join(out, f))}})
    print(f"REPORTING BASELINE {module} {v}: the report and the bug register -> {out.replace(os.sep, '/')}")


COMMANDS = {"bug-add": cmd_bug_add, "bug-status": cmd_bug_status, "bug-list": cmd_bug_list, "build": cmd_build, "manual": lambda a: cmd_part("manual", a), "automated": lambda a: cmd_part("automated", a), "decide": cmd_decide,
            "check": cmd_check, "baseline": cmd_baseline}
if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS: die("Usage: report.py " + "|".join(COMMANDS) + " ...")
    COMMANDS[sys.argv[1]](sys.argv[2:])
