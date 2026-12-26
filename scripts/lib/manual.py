"""TestHive manual execution (stage 5): runs of a case step by step with evidence, API requests one at a time, the results an
agent proposes and the person who confirms each one. Called by step-web.sh, step-api.sh, step-android.sh and manual-result.sh.
A run belongs to the module's current cycle: it uses the cycle's environment and the approved case. Formats: docs/FORMATS.md
(manual execution). Passwords and tokens are named, never written: DATA-001.secret, TEST_ADMIN_TOKEN."""
import sys, os, re, json, time, contextlib, io, urllib.request, urllib.error, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analysis import die, read_csv, write_csv, refs
import design, tools, execute, data, api_evidence

sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")  # the step scripts read some of it, also on Windows
DIR = os.path.join("reports", "manual")
COLS = ["Cycle", "ID", "Result", "Step", "Expected", "Actual", "Evidence", "Env", "Version", "Data", "Repeats", "Note", "Proposed By",
        "Proposed At", "Status", "Decided By", "Decided At", "Final Result", "Bug"]
OBS_COLS = ["At", "Cycle", "Env", "Version", "Case", "Observation", "Evidence"]
LEFT = "Left to a person"
PLATFORMS = {"web": ("Web",), "api": ("API",), "android": ("Android", "Both")}
NAME = re.compile(r"\{\{([A-Za-z][A-Za-z0-9_.-]*)\}\}")
SETTING = re.compile(r"TEST_[A-Z0-9_]+")
SECRET_SETTING = re.compile(r"PASSWORD|TOKEN|SECRET|KEY|PIN|OTP")


def out(p): return p.replace(os.sep, "/")
def proposals_file(m): return os.path.join(DIR, f"{m}-proposals.csv")
def session_file(tc): return os.path.join(DIR, f".run-{tc}.json")


def write_private(p, v):
    """JSON only this user can read (it may hold a token a response returned)."""
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f: json.dump(v, f, ensure_ascii=False)


def load(p, default=None):
    try:
        with open(p, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return default


def the_case(module, tc):
    """(cycle, case) of a manual case in the scope of the current cycle; stops otherwise."""
    c = execute.need_cycle(module); execute.check_case(module, [tc], manual=True)
    return c, next(x for x in tools.design_baseline(module)[1] if x["ID"] == tc)


def expected_steps(case):
    """The numbers of the steps that have an expected result ("3. The message is shown"); empty when it is not numbered."""
    return sorted({int(n) for n in re.findall(r"(?:^|[;\n])\s*(\d{1,2})[.)]\s", case["Expected Result"])})


# ---------- runs ----------

def runs(module, tc, cycle, since=""):
    """The case's runs in the cycle that started after since, oldest first: [(folder, run, steps)]."""
    top, found = os.path.join(DIR, module, tc), []
    for d in sorted(os.listdir(top), key=lambda x: int(x[4:]) if re.fullmatch(r"run-\d+", x) else 0) if os.path.isdir(top) else []:
        r = load(os.path.join(top, d, "run.json"))
        if r and r.get("cycle") == cycle["id"] and r.get("started_at", "") > since: found.append((os.path.join(top, d), r, steps(os.path.join(top, d))))
    return found


def steps(folder):
    try:
        with open(os.path.join(folder, "steps.jsonl"), encoding="utf-8") as f: return [json.loads(x) for x in f if x.strip()]
    except (OSError, ValueError): return []


def log(folder, step, action, result, file=""):
    with open(os.path.join(folder, "steps.jsonl"), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"at": execute.now(), "step": int(step) if str(step).isdigit() else None, "action": action, "result": result[:1000], "file": file}, ensure_ascii=False) + "\n")


def cmd_env(a):
    """The environment of the module's cycle, for the step scripts (empty: .env)."""
    print(execute.need_cycle(a[0].upper())["env"])


def cmd_begin(a):
    """<MODULE> <TC-ID> web|api|android: checks that the case may run here and makes the run's folder (printed)."""
    module, tc, kind = a[0].upper(), a[1], a[2]
    c, case = the_case(module, tc)
    if case["Platform"] not in PLATFORMS[kind]: die(f"{tc} is a case for {case['Platform']}, not {kind}")
    env = os.environ.get("TEST_ENV", "")
    if os.environ.get("TH_PROD"):
        import prod  # needed on production only
        with contextlib.redirect_stdout(io.StringIO()): prod.cmd_cases([kind, module, "", tc])  # stops when the case may not run there
    top = os.path.join(DIR, module, tc); os.makedirs(top, exist_ok=True)
    n = max((int(x[4:]) for x in os.listdir(top) if re.fullmatch(r"run-\d+", x)), default=0) + 1
    folder = os.path.join(top, f"run-{n}"); os.makedirs(folder)
    rows = data.load(env)
    r = {"module": module, "id": tc, "kind": kind, "cycle": c["id"], "env": env, "started_at": execute.now(),
         "data": {x["ID"]: {k: v for k, v in data.fields_of(x).items() if k != "secret"} for x in rows}, "secrets": {x["ID"]: x["Secret"] for x in rows if x["Secret"]}}
    with open(os.path.join(folder, "run.json"), "w", encoding="utf-8", newline="\n") as f: json.dump(r, f, ensure_ascii=False, indent=1)
    write_private(session_file(tc), {"dir": out(folder), "kind": kind, "saved": {}})
    print(out(folder))


def session(tc, kind):
    s = load(session_file(tc))
    if not s or s.get("kind") != kind or not os.path.isdir(s.get("dir", "")): die(f"No run of {tc} is open: start one first (step-{kind}.sh <MODULE> {tc} start)")
    return s, load(os.path.join(s["dir"], "run.json"))


def cmd_end(a):
    """<TC-ID>: closes the run; what responses returned is forgotten."""
    if os.path.exists(session_file(a[0])): os.remove(session_file(a[0]))


def lookup(name, run, saved):
    """(value, secret?) of DATA-001.mobile, DATA-001.secret, TEST_..., or a saved name; stops on an unknown one."""
    m = re.fullmatch(r"(DATA-\d{3,})\.([a-z][a-z0-9_]*)", name)
    if m and m[2] == "secret":
        v = os.environ.get(run["secrets"].get(m[1], ""), "")
        if not v: die(f"{name}: the setting it names is not set in this environment: a person adds it")
        return v, True
    if m:
        if m[2] not in run["data"].get(m[1], {}): die(f"{name} is not in the data file of {run['env'] or 'the default environment'}")
        return run["data"][m[1]][m[2]], False
    if SETTING.fullmatch(name):
        v = os.environ.get(name, "")
        if not v: die(f"{name} is not set in this environment: a person adds it")
        return v, bool(SECRET_SETTING.search(name))
    if name in saved: return saved[name], True
    die(f"Unknown value {{{{{name}}}}}: DATA-<NNN>.<field>, TEST_<NAME>, or a name kept with --save")


def fill(text, run, saved, as_json=False):
    """(text with the values in place, the secret values used)."""
    used = []
    def one(m):
        v, secret = lookup(m[1], run, saved)
        if secret: used.append(str(v))
        return json.dumps(str(v), ensure_ascii=False)[1:-1] if as_json else str(v)
    return NAME.sub(one, text), used


def cmd_value(a):
    """<TC-ID> <kind> <text>: the value to type, for the Android step script. "DATA-001.mobile" alone needs no braces."""
    s, run = session(a[0], a[1]); t = a[2]
    if re.fullmatch(r"DATA-\d{3,}\.[a-z][a-z0-9_]*|" + SETTING.pattern, t): t = "{{" + t + "}}"
    print(fill(t, run, s["saved"])[0])


def cmd_log(a):
    """<TC-ID> <kind> <step> <action> <result> <file>"""
    log(session(a[0], a[1])[0]["dir"], *a[2:6])


def cmd_dir(a): print(session(a[0], a[1])[0]["dir"])


# ---------- API ----------

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None  # a redirect is an answer to look at; following it could send the token elsewhere


def dig(v, path):
    for k in path.split("."):
        try: v = v[int(k)] if isinstance(v, list) else v[k]
        except (KeyError, IndexError, ValueError, TypeError): die(f"--save: the response has no {path}")
    return v


def cmd_api(a):
    module, tc, method, path = a[0].upper(), a[1], a[2].upper(), a[3] if len(a) > 3 else ""
    heads, saves, rest, i = [], [], [], 4
    while i < len(a):
        if a[i] in ("--header", "--save") and i + 1 < len(a): (heads if a[i] == "--header" else saves).append(a[i + 1]); i += 2
        else: rest.append(a[i]); i += 1
    pos, o = execute.opts(rest, ("--data", "--token", "--step"))
    if pos or not re.fullmatch(r"GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS", method): die('Usage: step-api.sh <MODULE> <TC-ID> GET|POST|PUT|PATCH|DELETE <path> [--data \'{...}\'] [--header "Name: value"] [--token <ROLE>] [--save name=json.path] --step <n>')
    if not path.startswith("/") or re.search(r"\s", path): die("The path starts with / and has no spaces: the address comes from the environment (API_BASE_URL)")
    s, run = session(tc, "api"); base = os.environ.get("API_BASE_URL", "").rstrip("/")
    if not base: die("API_BASE_URL is not set in this environment")
    url, used = fill(path, run, s["saved"]); url = base + urllib.parse.quote(url, safe="/?&=%:@,+;~!$'()*[]")
    hs = {"Accept": "application/json", "User-Agent": "TestHive"}
    body = None
    if "data" in o:
        t, u = fill(o["data"], run, s["saved"], as_json=o["data"].lstrip()[:1] in ("{", "[")); used += u; body = t.encode("utf-8"); hs["Content-Type"] = "application/json"
    if "token" in o:
        name = f"TEST_{o['token'].upper()}_TOKEN"; v = lookup(name, run, {})[0]; used.append(v); hs["Authorization"] = f"Bearer {v}"
    for h in heads:
        k, sep, v = h.partition(":")
        if not sep: die('--header "Name: value"')
        v, u = fill(v.strip(), run, s["saved"]); used += u; hs[k.strip()] = v
    t0 = time.time()
    try:
        with urllib.request.build_opener(NoRedirect).open(urllib.request.Request(url, data=body, headers=hs, method=method), timeout=60) as r: code, rh, rb = r.status, list(r.headers.items()), r.read(2_000_000)
    except urllib.error.HTTPError as e: code, rh, rb = e.code, list(e.headers.items()), e.read(2_000_000)
    except (urllib.error.URLError, OSError, ValueError) as e: die(f"No answer from the API: {getattr(e, 'reason', e)}")
    ms, text = round((time.time() - t0) * 1000), rb.decode("utf-8", "replace")
    try: js = json.loads(text)
    except ValueError: js = None
    for x in saves:
        k, sep, p = x.partition("=")
        if not sep or not re.fullmatch(r"[a-z][A-Za-z0-9_]*", k): die("--save name=json.path (the name starts with a small letter)")
        s["saved"][k] = dig(js, p)
    write_private(session_file(tc), s)
    known = sorted({v for v in used if len(v) >= 4} | {str(v) for k, v in s["saved"].items() if api_evidence.SECRET_FIELD.search(k) and len(str(v)) >= 4}, key=len, reverse=True)
    def hide(t):
        for v in known: t = t.replace(v, "***").replace(urllib.parse.quote(v, safe=""), "***")
        return api_evidence.scrub(t)
    pairs = lambda h: api_evidence.headers([{"key": k, "value": v} for k, v in h])
    answer = api_evidence.body(text)
    ev = hide(f"> {method} {url}\n{pairs(hs.items())}\n\n{api_evidence.body(body.decode()) if body else ''}\n\n< {code} ({ms} ms)\n{pairs(rh)}\n\n{answer}\n")
    n = sum(1 for f in os.listdir(s["dir"]) if f.endswith(".txt")) + 1
    file = f"{n:02d}-{method.lower()}.txt"
    with open(os.path.join(s["dir"], file), "w", encoding="utf-8", newline="\n") as f: f.write(ev)
    log(s["dir"], o.get("step", ""), hide(f"{method} {path}"), f"{code} in {ms} ms", file)
    print(f"{code} in {ms} ms\n{hide(answer)[:3000]}\nEvidence: {s['dir']}/{file}" + (f"\nKept for this run: {', '.join(x.split('=')[0] for x in saves)}" if saves else ""))


# ---------- results ----------

def since(module, cycle, tc):
    """When the case's last result was recorded, or its bug was fixed: older runs prove nothing new."""
    rows, at, bug = execute.read_log(module, cycle), "", ""
    for r in rows:
        if r["ID"] == tc and r["Action"] == "result": at, bug = r["At"], r["Bug"]
        elif r["Action"] == "fixed" and bug and r["Bug"] == bug: at = max(at, r["At"])
    return at


def proposals(module): return read_csv(proposals_file(module), COLS)


def save(module, rows): os.makedirs(DIR, exist_ok=True); write_csv(proposals_file(module), COLS, rows)


def cmd_propose(a):
    pos, o = execute.opts([x for x in a if x != "--inconsistent"], ("--actual", "--step", "--version", "--note", "--once", "--by"))
    if len(pos) != 3 or pos[2] not in execute.RESULTS + (LEFT,):
        die(f'Usage: manual-result.sh propose <MODULE> <TC-ID> Passed|Failed|Blocked|"{LEFT}" --version "..." --actual "what was seen" [--step <n>] [--inconsistent | --once "why it ran once"] [--note "..."]')
    module, tc, res = pos[0].upper(), pos[1], pos[2]
    c, case = the_case(module, tc); found = runs(module, tc, c, since(module, c, tc)); need = expected_steps(case)
    actual, note = execute.text(o.get("actual", "")), execute.text(o.get("note", ""))
    if res in ("Passed", "Failed"):
        if not found: die(f"{tc}: no run in cycle {c['id']}" + (" since its last result or fix" if since(module, c, tc) else "") + ": a result needs evidence")
        o["version"] = o.get("version") or c.get("version", "")
        if not o["version"]: die("--version: the build that was tested (ask the person when you do not know it)")
        if not actual: die("--actual: what was seen")
        last = {x["step"] for x in found[-1][2] if x["file"] and not x["result"].startswith("DID NOT WORK")}
        if res == "Passed":
            gone = [str(n) for n in need if n not in last]
            if gone or not found[-1][2]: die(f"{tc}: the last run has no evidence for step {', '.join(gone) or '1'}: run it with --step on each step that has an expected result")
        else:
            if not o.get("step", "").isdigit(): die("--step: the number of the step that failed")
            if len(found) < 2 and not o.get("once"): die(f"{tc}: a failure is run twice from the start (same result: Failed; different: add --inconsistent). When it cannot be repeated, say why: --once \"...\"")
    elif not note: die(f"{res}: --note says why")
    n = o.get("step", "")
    exp = next((x.strip() for x in re.split(r"(?:;|\n)\s*(?=\d{1,2}[.)]\s)", case["Expected Result"]) if n and re.match(rf"{n}[.)]\s", x.strip())), case["Expected Result"])
    rows = [r for r in proposals(module) if not (r["ID"] == tc and r["Cycle"] == c["id"] and r["Status"] == "Proposed")]
    used = sorted(set(data.ID.findall(" ".join(case[k] for k in ("Preconditions", "Steps", "Expected Result", "Test Data")))))
    rows.append(dict(dict.fromkeys(COLS, ""), Cycle=c["id"], ID=tc, Result=res, Step=n, Expected=execute.text(exp), Actual=actual, Evidence="; ".join(out(f) for f, _, _ in found),
                     Env=c["env"], Version=execute.text(o.get("version", "")), Data="; ".join(used), Repeats="not consistent" if "--inconsistent" in a else f"once: {execute.text(o['once'])}" if o.get("once") else f"{len(found)} of {len(found)}" if res == "Failed" else "",
                     Note=note, **{"Proposed By": execute.text(o.get("by", "test-executor")), "Proposed At": execute.now()}, Status="Proposed"))
    save(module, rows)
    print(f"PROPOSED {tc}: {res}. A person confirms it: manual-result.sh confirm {module} {tc} --by <name>")


def waiting(module, c): return [r for r in proposals(module) if r["Cycle"] == c["id"] and r["Status"] == "Proposed"]


def cmd_list(a):
    if len(a) != 1: die("Usage: manual-result.sh list <MODULE>")
    module = a[0].upper(); c = execute.need_cycle(module); w = waiting(module, c)
    title = {x["ID"]: x["Title"] for x in execute.scope(module)}
    print(f"{len(w)} proposed results of {module} cycle {c['id']} wait for a person" + (": " + ", ".join(f"{k} {n}" for k in execute.RESULTS + (LEFT,) if (n := sum(1 for r in w if r["Result"] == k))) if w else ""))
    for r in w:
        print(f"  {r['ID']} {r['Result']}{' at step ' + r['Step'] if r['Step'] else ''}{' (' + r['Repeats'] + ')' if r['Repeats'] else ''}: {title.get(r['ID'], '')}")
        for k in ("Expected", "Actual", "Note", "Evidence"):
            if r[k] and (k != "Expected" or r["Result"] == "Failed"): print(f"      {k}: {r[k]}")


def cmd_todo(a):
    """The manual cases that still need a run, in the order to run them."""
    if len(a) != 1: die("Usage: manual-result.sh todo <MODULE>")
    module = a[0].upper(); c = execute.need_cycle(module); s = execute.status(module); w = {r["ID"] for r in waiting(module, c)}
    where = {x["ID"]: x["Platform"] for x in tools.design_baseline(module)[1]}
    left = [x for x in s["cases"] if x["kind"] == "manual" and (x["result"] == "not-run" or x["retest"]) and x["ID"] not in w]
    left.sort(key=lambda x: ("smoke" not in x["Tags"].split(), x["Priority"], x["ID"]))
    print(f"{len(left)} manual cases of {module} to run in cycle {c['id']} on {c['env'] or 'the default environment'}")
    for x in left: print(f"  {x['ID']} {x['Priority']} {where.get(x['ID'], '')}{' retest' if x['retest'] else ''}: {x['Title']}")


def cmd_confirm(a):
    pos, o = execute.opts(a, ("--by", "--result", "--bug", "--note"))
    if len(pos) != 2 or o.get("result") not in (None, *execute.RESULTS): die('Usage: manual-result.sh confirm <MODULE> <TC-ID>[,...] --by <you> [--bug BUG-<MODULE>-<NNN>] [--result Passed|Failed|Blocked --note "why it differs"]')
    execute.human("confirming a result")
    module, by, c = pos[0].upper(), execute.signed(o.get("by")), execute.need_cycle(pos[0].upper()); rows = proposals(module)
    todo = []
    for tc in refs(pos[1].replace(",", ";")):
        r = next((x for x in rows if x["ID"] == tc and x["Cycle"] == c["id"] and x["Status"] == "Proposed"), None)
        if not r: die(f"{tc}: no proposed result waits in cycle {c['id']}")
        final = o.get("result") or r["Result"]
        if final == LEFT: die(f"{tc} was left to you: run it, then add --result Passed|Failed|Blocked")
        if final != r["Result"] and not o.get("note"): die(f"{tc}: --note says why the result differs from the proposed {r['Result']}")
        if final == "Failed" and not o.get("bug"): die(f"{tc}: a failure needs its bug: bug.sh add {module} ..., then confirm with --bug")
        todo.append((r, final))
    if o.get("bug"):
        import report  # here, not at the top: only needed for a bug
        if not any(b["ID"] == o["bug"] for b in report.bugs(module)): die(f"{o['bug']} is not in the bug register of {module}")
    for r, final in todo:
        note = o.get("note") or r["Note"] or (f"step {r['Step']}: {r['Actual']}" if final == "Failed" else r["Actual"])
        execute.cmd_result([module, r["ID"], final, "--by", by, "--note", (f"[{r['Version']}] " if r["Version"] else "") + note] + (["--bug", o["bug"]] if final == "Failed" else []))
        r.update({"Status": "Confirmed" if final == r["Result"] else "Changed", "Decided By": by, "Decided At": execute.now(), "Final Result": final, "Bug": o["bug"] if final == "Failed" else ""})
        save(module, rows)


def cmd_reject(a):
    pos, o = execute.opts(a, ("--by", "--note"))
    if len(pos) != 2 or not o.get("note"): die('Usage: manual-result.sh reject <MODULE> <TC-ID> --by <you> --note "what to run again"')
    execute.human("rejecting a result")
    module, by = pos[0].upper(), execute.signed(o.get("by")); c = execute.need_cycle(module); rows = proposals(module)
    r = next((x for x in rows if x["ID"] == pos[1] and x["Cycle"] == c["id"] and x["Status"] == "Proposed"), None)
    if not r: die(f"{pos[1]}: no proposed result waits in cycle {c['id']}")
    r.update({"Status": "Rejected", "Decided By": by, "Decided At": execute.now(), "Note": execute.text(o["note"])}); save(module, rows)
    print(f"REJECTED {pos[1]} by {by}: it must be run again")


def cmd_observe(a):
    pos, o = execute.opts(a, ("--case", "--evidence", "--version"))
    if len(pos) != 2: die('Usage: manual-result.sh observe <MODULE> "what was noticed, on which screen" [--case <TC-ID>] [--evidence <file>] [--version "..."]')
    module = pos[0].upper(); c = execute.need_cycle(module); p = os.path.join(DIR, f"{module}-observations.csv")
    os.makedirs(DIR, exist_ok=True)
    write_csv(p, OBS_COLS, read_csv(p, OBS_COLS) + [{"At": execute.now(), "Cycle": c["id"], "Env": c["env"], "Version": execute.text(o.get("version", "")), "Case": o.get("case", ""),
                                                     "Observation": execute.text(pos[1]), "Evidence": execute.text(o.get("evidence", ""))}])
    print(f"NOTED for {module}: {out(p)}")


COMMANDS = {"env": cmd_env, "begin": cmd_begin, "end": cmd_end, "value": cmd_value, "log": cmd_log, "dir": cmd_dir, "api": cmd_api, "propose": cmd_propose,
            "list": cmd_list, "todo": cmd_todo, "confirm": cmd_confirm, "reject": cmd_reject, "observe": cmd_observe}
if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS: die("Usage: manual.py " + "|".join(COMMANDS) + " ...")
    COMMANDS[sys.argv[1]](sys.argv[2:])
