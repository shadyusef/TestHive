"""TestHive Manual and Automated reports: turns the results of a module's test cycle into Allure results and has Allure build one
self-contained interactive HTML file per type. The numbers come from the cycle (execute.py), so both reports add up to the final
one (report.py). Called by scripts/report.sh. Evidence is copied from runs/ and reports/manual/, where secrets are already masked."""
import sys, os, re, json, glob, html, time, shutil, calendar, hashlib, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analysis import die, refs
import design, tools, execute, manual

RUNS = os.environ.get("TH_RUNS", "runs")
TYPES = {"manual": "Manual", "automated": "Automated"}
SEVERITY = {"P0": "blocker", "P1": "critical", "P2": "normal", "P3": "minor"}
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webm": "video/webm", ".mp4": "video/mp4", ".txt": "text/plain", ".log": "text/plain",
        ".json": "application/json", ".xml": "application/xml", ".html": "text/html", ".md": "text/markdown", ".zip": "application/zip"}
MAX_FILE, MAX_ALL = 8_000_000, 60_000_000  # bytes of evidence kept inside a report; what does not fit is named with its place on the PC


def ms(at):
    try: return calendar.timegm(time.strptime(at, "%Y-%m-%dT%H:%M:%SZ")) * 1000
    except (ValueError, TypeError): return 0


def path(module, kind): return os.path.join("reports", f"{module}-{kind}-report.html")


def version(module, c):
    """The build the cycle tested: named when the cycle started, or by the newest confirmed manual result."""
    if c.get("version"): return c["version"]
    vs = [r["Version"] for r in manual.proposals(module) if r["Cycle"] == c.get("id") and r["Version"] and r["Status"] in ("Confirmed", "Changed")]
    return vs[-1] if vs else ""


def title(kind, module, c):
    return " - ".join((f"{kind} Test Report", module, c.get("env") or "default environment", version(module, c) or "version not recorded", time.strftime("%Y-%m-%d")))


class Results:
    """A folder of Allure results with the evidence that fits."""

    def __init__(self, folder): self.dir, self.used, self.n = folder, 0, 0

    def attach(self, name, src):
        """(attachment, note): one of them is None."""
        size = os.path.getsize(src) if os.path.isfile(src) else 0
        if not size: return None, None
        if size > MAX_FILE or self.used + size > MAX_ALL: return None, f"{name}: too large for the report, kept at {src.replace(os.sep, '/')}"
        ext = os.path.splitext(src)[1].lower(); self.n += 1; self.used += size
        to = f"{self.n:05d}-attachment{ext}"; shutil.copyfile(src, os.path.join(self.dir, to))
        return {"name": name, "source": to, "type": MIME.get(ext, "application/octet-stream")}, None

    def text(self, name, t):
        self.n += 1; to = f"{self.n:05d}-attachment.txt"
        with open(os.path.join(self.dir, to), "w", encoding="utf-8", newline="\n") as f: f.write(t)
        return {"name": name, "source": to, "type": "text/plain"}

    def add(self, r):
        self.n += 1; r["uuid"] = hashlib.md5(f"{r['historyId']}{self.n}".encode()).hexdigest()
        with open(os.path.join(self.dir, f"{r['uuid']}-result.json"), "w", encoding="utf-8", newline="\n") as f: json.dump(r, f, ensure_ascii=False)


def step(name, status, start, stop, steps=(), attachments=(), message=""):
    return {"name": name, "status": status, "stage": "finished", "start": start, "stop": max(start, stop), "steps": list(steps), "attachments": list(attachments), "statusDetails": {"message": message} if message else {}}


def numbered(text):
    """{step number: text} of "1. Open; 2. Send"."""
    return {int(m[1]): m[2].strip(" ;\n") for m in re.finditer(r"(?:^|[;\n])\s*(\d{1,2})[.)]\s+(.*?)(?=(?:[;\n])\s*\d{1,2}[.)]\s|\Z)", text, re.S)}


def cell(t): return html.escape(str(t or "").strip(), quote=False).replace("\n", "<br>")


def about(case, row):
    """The case as written, for the report's description (markdown; the text is escaped)."""
    out = [f"**{h}:** {cell(case.get(k))}" for h, k in (("Before", "Preconditions"), ("Steps", "Steps"), ("Expected", "Expected Result"), ("Data", "Test Data"), ("Requirements", "Requirements")) if case.get(k)]
    if row["bug"]: out.append(f"**Bug:** {cell(row['bug'])}")
    return "\n\n".join(out)


def base(module, case, row, kind):
    i = row["ID"]
    labels = [("parentSuite", module), ("suite", {"manual": "By hand"}.get(row["kind"], row["kind"].upper() if row["kind"] == "api" else row["kind"].capitalize())), ("severity", SEVERITY.get(row["Priority"], "normal")), ("priority", row["Priority"] or "-"),
              ("epic", module), ("layer", (case.get("Platform") or row["kind"]).lower())]
    labels += [("feature", q) for q in refs(case.get("Requirements", ""))] + [("tag", t) for t in row["Tags"].split()]
    if row["quarantine"]: labels.append(("tag", "quarantined"))
    if row["result"] == "blocked": labels.append(("tag", "blocked"))
    return {"historyId": hashlib.md5(f"{module}{i}".encode()).hexdigest(), "testCaseId": i, "name": f"{i} {row['Title']}", "fullName": f"{module}: {i}", "stage": "finished",
            "description": about(case, row), "labels": [{"name": k, "value": v} for k, v in labels], "links": [], "parameters": [], "steps": [], "attachments": []}


STATUS = {"passed": "passed", "failed": "failed", "known-bug": "failed", "blocked": "skipped", "not-run": "unknown"}


def manual_steps(res, folder, case, final, failed_at):
    """A run's actions, grouped under the steps of the case; the failing step carries the failure."""
    text, exp, groups, steps = numbered(case["Steps"]), numbered(case["Expected Result"]), [], manual.steps(folder)
    for s in steps:
        n = s["step"] if s["step"] is not None else (groups[-1][0] if groups else 0)
        if not groups or groups[-1][0] != n: groups.append((n, []))
        groups[-1][1].append(s)
    out = []
    for n, acts in groups:
        subs = []
        for s in acts:
            a, note = res.attach(s["file"], os.path.join(folder, s["file"])) if s["file"] else (None, None)
            t = ms(s["at"]); subs.append(step(s["action"], "broken" if s["result"].startswith("DID NOT WORK") else "passed", t, t, attachments=[a] if a else [], message="; ".join(x for x in (s["result"], note) if x)))
        name = f"{n}. {text[n]}" if n in text else "Preparation" if not n else f"Step {n}"
        if n in exp: subs.append(step(f"Expected: {exp[n]}", "failed" if final == "failed" and n == failed_at else "passed", subs[-1]["stop"], subs[-1]["stop"]))
        out.append(step(name, "failed" if final == "failed" and n == failed_at else "passed", subs[0]["start"], subs[-1]["stop"], subs))
    return out


def add_manual(res, module, c, case, row):
    p = next((x for x in reversed(manual.proposals(module)) if x["ID"] == row["ID"] and x["Cycle"] == c["id"] and x["Status"] in ("Confirmed", "Changed")), None)
    log = [r for r in execute.read_log(module, c) if r["ID"] == row["ID"] and r["Action"] == "result"]
    status = STATUS[row["result"]]; at = log[-1]["At"] if log else c["started_at"]
    r = base(module, case, row, "manual"); r.update(status=status, start=ms(at), stop=ms(at))
    lines = [row["note"]] if row["note"] else []
    if row["bug"] and status == "failed": lines.insert(0, f"Bug {row['bug']}")
    if row["result"] == "not-run": lines = ["Not run in this cycle"]
    if row["result"] == "blocked": lines.insert(0, "Blocked")
    if row["retest"]: lines.append("The bug is marked fixed: this case waits for its retest")
    r["statusDetails"] = {"message": "\n".join(lines)} if lines else {}
    if log: r["labels"].append({"name": "owner", "value": log[-1]["By"]}); r["parameters"].append({"name": "Confirmed by", "value": log[-1]["By"]})
    if p:
        r["parameters"] += [{"name": k, "value": p[k]} for k in ("Version", "Data", "Repeats") if p[k]] + [{"name": "Run by", "value": p["Proposed By"]}]
        folders = [f for f in refs(p["Evidence"]) if os.path.isdir(f)]
        failed_at = int(p["Step"]) if p["Step"].isdigit() else None
        for f in folders:  # an earlier run of the same case is one of its retries
            s = manual_steps(res, f, case, status, failed_at)
            x = dict(r, steps=s, start=s[0]["start"], stop=s[-1]["stop"]) if s else dict(r)
            if status == "failed" and p["Expected"]: x["statusDetails"] = dict(r["statusDetails"], message=r["statusDetails"].get("message", "") + f"\nExpected: {p['Expected']}\nActual: {p['Actual']}")
            res.add(x)
        if folders: return
    res.add(r)


def add_automated(res, module, c, case, row, runs):
    mine = [(m, [x for x in r.get("cases", []) if x.get("id") == row["ID"] and x.get("status") != "skipped"]) for m, r in runs if m.get("kind") != "contract"]
    mine = [(m, xs) for m, xs in mine if xs]
    if not mine:
        r = base(module, case, row, "automated"); r.update(status="unknown", start=ms(c["started_at"]), stop=ms(c["started_at"]), statusDetails={"message": "Not run in this cycle"}); res.add(r); return
    for n, (m, xs) in enumerate(mine):
        last, ok = n == len(mine) - 1, all(x["status"] == "passed" for x in xs)
        r = base(module, case, row, "automated"); stop = ms(m["collected_at"]); t = stop - round(sum(x.get("duration_s") or 0 for x in xs) * 1000); r["start"] = t; notes, seen = [], set()
        for x in xs:
            files = []
            for e in x.get("evidence", []):
                if e in seen: continue
                seen.add(e); a, note = res.attach(os.path.basename(e), os.path.join(RUNS, m["run_id"], *e.split("/")))
                if a: files.append(a)
                if note: notes.append(note)
            end = t + round((x.get("duration_s") or 0) * 1000)
            r["steps"].append(step(x.get("name") or row["ID"], {"passed": "passed", "failed": "failed"}.get(x["status"], "broken"), t, end, attachments=files, message=x.get("message", ""))); t = end
        known = last and row["result"] == "known-bug"
        r.update(status="failed" if known or (not ok and any(x["status"] == "failed" for x in xs)) else "passed" if ok else "broken" if not last else "failed", stop=t)
        lines = ([f"Known bug {row['bug']}: the test is expected to fail until it is fixed"] if known else [f"Bug {row['bug']}"] if row["bug"] and not ok else []) + [x["message"] for x in xs if x.get("message")]
        if row["quarantine"]: lines.append(f"Quarantined: {row['quarantine']['reason'] if isinstance(row['quarantine'], dict) else row['quarantine']}")
        r["statusDetails"] = {"message": "\n".join(lines + notes), "known": known, "flaky": bool(row["flaky"]), "muted": bool(row["quarantine"])}
        r["parameters"] = [{"name": "Run", "value": m["run_id"]}] + ([{"name": "Target", "value": m["target"]}] if m.get("target") else [])
        res.add(r)


def add_contract(res, module, s, runs):
    """The contract run: one result per endpoint, outside the case totals (shown under its own suite)."""
    cr = [(m, r) for m, r in runs if m.get("kind") == "contract"]
    if not cr: return
    m, r = cr[-1]; bugs = {f["endpoint"]: f["bug"] for f in s["contract"]["failed"]} if s["contract"] else {}
    groups = {}
    for x in r.get("cases", []): groups.setdefault(x.get("suite") or x.get("name") or "", []).append(x)
    for name, xs in groups.items():
        t = ms(m["collected_at"]); bad = [x for x in xs if x["status"] != "passed"]
        res.add({"historyId": hashlib.md5(f"{module}contract{name}".encode()).hexdigest(), "testCaseId": f"contract {name}", "name": name, "fullName": f"{module}: contract {name}", "stage": "finished", "status": "failed" if bad else "passed", "start": t, "stop": t,
                 "statusDetails": {"message": "\n".join(([f"Bug {bugs[name]}"] if bugs.get(name) else []) + [x.get("message", "") for x in bad])} if bad else {}, "description": "The answer is compared with the API's specification. Contract checks are not counted in the case totals.",
                 "labels": [{"name": "parentSuite", "value": module}, {"name": "suite", "value": "API contract"}, {"name": "layer", "value": "api"}], "links": [], "parameters": [{"name": "Run", "value": m["run_id"]}],
                 "steps": [step(x.get("name", ""), "passed" if x["status"] == "passed" else "failed", t, t, message=x.get("message", "")) for x in xs], "attachments": []})


def counts(rows):
    """What every report counts: passed, failed (known bugs too), blocked, not run."""
    n = lambda *r: sum(1 for x in rows if x["result"] in r)
    return {"total": len(rows), "passed": n("passed"), "failed": n("failed", "known-bug"), "blocked": n("blocked"), "not_run": n("not-run")}


def say(n): return f"{n['total']} cases: {n['passed']} passed, {n['failed']} failed, {n['blocked']} blocked, {n['not_run']} not run"


def ready(): return shutil.which("allure")


# Allure's page reports each view to Google Analytics; a test report must not call out. The scripts are removed, and the page may load nothing from the network.
TRACKER = re.compile(r'<script async src="https://www\.googletagmanager\.com/[^"]*"></script>\s*<script>.*?</script>', re.S)
LOCAL = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'self' data: blob: 'unsafe-inline' 'unsafe-eval'; form-action 'none'\">"


def offline(page): return TRACKER.sub("", page).replace("<head>", "<head>\n    " + LOCAL, 1)


def build(module, kind, s=None):
    """Writes reports/<MODULE>-<kind>-report.html; returns (path, counts), or (None, counts) when there is nothing of that kind."""
    s = s or execute.status(module)
    if not s: die(f"No test cycle for {module} yet")
    c = s["cycle"]; rows = [x for x in s["cases"] if (x["kind"] == "manual") == (kind == "manual")]; n = counts(rows)
    out = path(module, kind)
    if os.path.exists(out): os.remove(out)  # never an old report beside new numbers
    if not rows: return None, n
    exe = ready()
    if not exe: die(f"Allure is not installed, so the {TYPES[kind]} report cannot be built. Run: {os.environ.get('TH_CMD', 'bash scripts/hive.sh')} setup --install")
    cases = {x["ID"]: x for x in tools.design_baseline(module)[1]}; runs = execute.cycle_runs(module, c)
    work = os.path.join("reports", f".allure-{module}-{kind}"); shutil.rmtree(work, ignore_errors=True); src = os.path.join(work, "results"); os.makedirs(src)
    try:
        res = Results(src)
        for x in rows: add_manual(res, module, c, cases[x["ID"]], x) if kind == "manual" else add_automated(res, module, c, cases[x["ID"]], x, runs)
        if kind == "automated": add_contract(res, module, s, runs)
        name = title(TYPES[kind], module, c)
        data = sorted({i for x in rows for i in manual.data.ID.findall(" ".join(str(v) for v in cases[x["ID"]].values()))})
        conf = {"name": name, "output": "out", "open": False, "variables": {"Result": say(n), "Environment": c["env"] or "default", "Version": version(module, c) or "not recorded", "Cycle": f"{c['id']} {c['name']}", "Results": "approved" if execute.stage_status(module, "execution") == "approved" else "not approved yet", **({"Data": ", ".join(data)} if data else {})},
                "plugins": {"awesome": {"options": {"reportName": name, "singleFile": True, "reportLanguage": "en", "groupBy": ["parentSuite", "suite"]}}}}
        with open(os.path.join(work, "allurerc.json"), "w", encoding="utf-8", newline="\n") as f: json.dump(conf, f, ensure_ascii=False)
        r = subprocess.run([exe, "generate", "results", "--config", "allurerc.json"], cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, env=dict(os.environ, NO_COLOR="1"))
        made = glob.glob(os.path.join(work, "out", "**", "index.html"), recursive=True)
        if r.returncode or not made: die(f"Allure could not build the {TYPES[kind]} report: {(r.stderr or r.stdout).strip()[-600:]}")
        with open(made[0], encoding="utf-8") as f: page = f.read()
        with open(out + ".tmp", "w", encoding="utf-8", newline="\n") as f: f.write(offline(page))
        os.replace(out + ".tmp", out)
    finally: shutil.rmtree(work, ignore_errors=True)
    return out, n
