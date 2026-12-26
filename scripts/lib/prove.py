"""TestHive prove-fail: does every check of a written test really run and fail when it is wrong? Called by scripts/prove-fail.sh."""
import sys, os, re, json, glob, time, shutil, hashlib, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

CHECK = {"web": r"(?<![\w.$])expect(?:\.soft|\.poll)?\s*\(", "api": r"(?<![\w.$])pm\.(?:expect\s*\(|response\.to\b)"}
MARK = "PROVEFAIL"


def mask(src):
    """src with the insides of comments, strings and regex literals blanked (same length), so brackets and words can be trusted."""
    out, i, n = list(src), 0, len(src)
    def blank(a, b):
        for k in range(a, min(b, n)):
            if out[k] != "\n": out[k] = " "
    prev = ""  # the last character of code, to tell a regex from a division
    while i < n:
        c, two = src[i], src[i:i + 2]
        if two == "//":
            j = src.find("\n", i); j = n if j < 0 else j; blank(i, j); i = j; continue
        if two == "/*":
            j = src.find("*/", i + 2); j = n if j < 0 else j + 2; blank(i, j); i = j; continue
        if c in "'\"`" or (c == "/" and (not prev or prev in "(,=:[!&|?{};+")):
            j, cls = i + 1, False
            while j < n and (src[j] != c or cls):
                if src[j] == "\\": j += 1
                elif c == "/" and src[j] == "[": cls = True
                elif c == "/" and src[j] == "]": cls = False
                elif src[j] == "\n" and c != "`": break
                j += 1
            blank(i + 1, j); i = j + 1; prev = "a"; continue
        if not c.isspace(): prev = c
        i += 1
    return "".join(out)


def close_of(m, i):
    """Index of the bracket that closes the one at m[i]."""
    depth = 0
    for k in range(i, len(m)):
        if m[k] in "([{": depth += 1
        elif m[k] in ")]}":
            depth -= 1
            if not depth: return k
    return len(m)


def checks(kind, src):
    """[(start, end)] of the check statements of a test; start is None for one that cannot be repeated (not a statement of its own)."""
    m, out, last = mask(src), [], 0
    for hit in re.finditer(CHECK[kind], m):
        a = hit.start()
        if a < last: continue  # inside the check before it
        lead = re.search(r"(?:\b(?:await|return)\s+)$", m[:a])
        a = lead.start() if lead else a
        before = m[:a].rstrip()
        k = hit.start()
        while k < len(m):
            c = m[k]
            if c in "([{": k = close_of(m, k) + 1; continue
            if c in ")]};": break
            if c == "\n" and not m[k:].lstrip().startswith(".") and not m[:k].rstrip().endswith("."): break
            k += 1
        # the statement gets a block around it and its reverse, so it may also be an arrow's or an if's body, not part of a larger expression
        own = not before or before[-1] in "{};)" or before.endswith(("=>", "else")) or ("\n" in m[len(before):a] and before[-1] not in "[(,=?:&|+.")
        out.append((a if own and not (lead and lead[0].startswith("return")) else None, k))
        last = k
    return out


def reverse(kind, stmt):
    """The same check expecting the opposite."""
    m = mask(stmt)
    hit = re.search(CHECK[kind], m)
    after = close_of(m, hit.end() - 1) + 1 if m[hit.end() - 1] == "(" else m.index("response", hit.start()) + len("response")
    no = re.compile(r"\.\s*not\b").search(m, after)
    if no: return stmt[:no.start()] + stmt[no.end():]
    to = re.compile(r"\.\s*to\b").search(m, after) if kind == "api" else None
    at = to.end() if to else after + len(re.match(r"(?:\s*\.\s*(?:resolves|rejects))?", m[after:])[0])
    return stmt[:at] + ".not" + stmt[at:]


def mutant(kind, src, a, b):
    """(source with the check repeated reversed, first line, last line of the repeat)."""
    stmt = src[a:b]
    rev = reverse(kind, stmt)
    if kind == "api": rev = f"pm.test('{MARK}', () => {{ {rev}; }})"
    new = src[:a] + "{ " + stmt + "; "
    first = new.count("\n") + 1
    new += rev + "; }"
    return new + src[b:], first, new.count("\n") + 1


def fingerprint(text):
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:16]


def proof_path(case): return os.path.join("reports", f"canfail-{case}.txt")


def proven(case, text):
    """True when the proof on disk was made from this very test (the spec file's text, or the request's scripts)."""
    try:
        with open(proof_path(case), encoding="utf-8") as f: return f.read().split()[-1] == fingerprint(text)
    except (OSError, IndexError): return False


def events(item): return json.dumps(item.get("event", []), sort_keys=True, ensure_ascii=False)


def data():
    import data as d  # here, not at the top: data.py imports the design, which automate.py imports with this file
    return d


def run_web(module, path):
    env, data_file = dict(os.environ, MODULE=module), os.path.abspath(os.path.join("reports", f".data-{module}.json"))
    os.makedirs("reports", exist_ok=True); data().cmd_web([data_file]); env["TH_DATA_FILE"] = data_file
    r = subprocess.run([shutil.which("npx") or "npx", "playwright", "test", f"tests/{module}/{os.path.basename(path)}", "--reporter=line", "--output=test-results-provefail"],
                       cwd="web", env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    return r.returncode, re.sub(r"\x1b\[[0-9;]*m", "", r.stdout + r.stderr)


def web_cases(module):
    d = os.path.join("web", "tests", module)
    for old in glob.glob(os.path.join(d, "zz-provefail-*")): os.remove(old)
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        hit = re.match(r"(TC-[A-Z0-9-]+-\d{3})_.*\.spec\.ts$", f)
        if not hit: continue
        with open(os.path.join(d, f), encoding="utf-8", newline="") as fh: src = fh.read()
        yield hit[1], src, os.path.join(d, f)


def prove_web(module, case, src, path):
    """(checks that can fail, checks, problems)."""
    code, out = run_web(module, path)
    if code or not re.search(r"\d+ passed", out): return 0, 0, ["the test does not pass as it is: make it pass first"]
    found, ok, bad = checks("web", src), 0, []
    tmp = os.path.join(os.path.dirname(path), f"zz-provefail-{case}.spec.ts")
    try:
        for a, b in found:
            line = src[:b].count("\n") + 1
            if a is None: bad.append(f"line {line}: cannot be repeated reversed; write it as a statement of its own"); continue
            new, first, last = mutant("web", src, a, b)
            with open(tmp, "w", encoding="utf-8", newline="") as f: f.write(new)
            code, out = run_web(module, tmp)
            at = [int(x) for x in re.findall(re.escape(os.path.basename(tmp)) + r":(\d+)", out)]
            if code and "expect(" in out and any(first <= x <= last for x in at): ok += 1
            elif code: bad.append(f"line {line}: the copy failed somewhere else, so nothing is proven")
            else: bad.append(f"line {line}: still passes when reversed (the check is skipped or cannot fail)")
    finally:
        if os.path.exists(tmp): os.remove(tmp)
    return ok, len(found), bad


def run_api(module, col, item):
    """[(test name, message)] of the failures of one request; None when newman wrote no result."""
    base, out, glob_file = os.path.join("reports", f".provefail-{module}.json"), os.path.join("reports", f".provefail-{module}-out.json"), os.path.join("reports", f".provefail-{module}-globals.json")
    os.makedirs("reports", exist_ok=True)
    try:
        with open(base, "w", encoding="utf-8") as f: json.dump(data().fill_collection(dict(col, item=[item]), os.environ.get("TEST_ENV", ""))[0], f)
        cmd = [shutil.which("newman") or "newman", "run", base, "--reporters", "json", "--reporter-json-export", out]
        env_file = os.path.join("api", "environments", f"{module}.postman_environment.json")
        if os.path.exists(env_file): cmd += ["-e", env_file]
        with open(glob_file, "w", encoding="utf-8") as f: json.dump(data().api_globals(os.environ.get("TEST_ENV", "")), f)  # a file, not the command line: other processes can read command lines
        cmd += ["-g", glob_file]
        if os.environ.get("API_BASE_URL"): cmd += ["--env-var", "API_BASE_URL=" + os.environ["API_BASE_URL"]]
        subprocess.run(cmd, capture_output=True, timeout=600)
        with open(out, encoding="utf-8") as f: res = json.load(f)["run"]
        return [(x.get("error", {}).get("test", ""), x.get("error", {}).get("message", "")) for x in res.get("failures", [])]
    except (OSError, ValueError, KeyError): return None
    finally:
        for p in (base, out, glob_file):  # the result file holds the requests and their tokens
            if os.path.exists(p): os.remove(p)


def prove_api(module, case, col, item):
    if run_api(module, col, item) != []: return 0, 0, ["the request does not pass as it is: make it pass first"]
    total, ok, bad = 0, 0, []
    for ev in item.get("event", []):
        if ev.get("listen") != "test": continue
        src = "\n".join(ev.get("script", {}).get("exec", []))
        for a, b in checks("api", src):
            total += 1
            line = src[:b].count("\n") + 1
            if a is None: bad.append(f"test script line {line}: cannot be repeated reversed; write it as a statement of its own"); continue
            new = json.loads(json.dumps(item))
            new["event"][item["event"].index(ev)]["script"]["exec"] = mutant("api", src, a, b)[0].split("\n")
            failed = run_api(module, col, new)
            if failed and all(name == MARK for name, _ in failed): ok += 1
            elif failed or failed is None: bad.append(f"test script line {line}: the copy failed somewhere else, so nothing is proven")
            else: bad.append(f"test script line {line}: still passes when reversed (the check is skipped or cannot fail)")
    return ok, total, bad


STEP = re.compile(r"([ \t]*)-[ \t]+(assertVisible|assertNotVisible|extendedWaitUntil):[ \t]*(.*)$")
FLIP = {"assertVisible": "assertNotVisible", "assertNotVisible": "assertVisible"}


def flow_checks(src):
    """[(first line, line after the last)] of a Maestro flow's checks."""
    lines, out = src.split("\n"), []
    for i, ln in enumerate(lines):
        hit = STEP.match(ln)
        if not hit: continue
        j = i + 1
        while j < len(lines) and (not lines[j].strip() or len(lines[j]) - len(lines[j].lstrip()) > len(hit[1])): j += 1
        while not lines[j - 1].strip(): j -= 1
        out.append((i, j))
    return out


def flow_mutant(src, a, b):
    """The flow with the check repeated reversed and labelled, right after it; None when it cannot be reversed."""
    lines = src.split("\n")
    pad, kind, value = STEP.match(lines[a].rstrip("\r")).groups()
    body = [ln.rstrip("\r") for ln in lines[a + 1:b]]
    deep = next((len(ln) - len(ln.lstrip()) for ln in body if ln.strip()), len(pad) + 4)
    tail = [" " * deep + "label: " + MARK]
    if kind == "extendedWaitUntil":
        swap = {"visible": "notVisible", "notVisible": "visible"}
        new = [re.sub(r"^( {%d})(visible|notVisible):" % deep, lambda m: m[1] + swap[m[2]] + ":", ln) for ln in body]
        if new == body: return None
        rev = [f"{pad}- {kind}:"] + new + tail
    else:
        if value.strip() and not value.startswith("#"): body = [" " * deep + "text: " + value] + body
        rev = [f"{pad}- {FLIP[kind]}:"] + body + tail
    return "\n".join(lines[:b] + rev + lines[b:])


def run_flow(path):
    """(exit code, output) of one flow on the device, with the same values run-mobile.sh passes."""
    keys = ["APP_ID", "BASE_URL", "API_BASE_URL"] + sorted(k for k in os.environ if k.startswith("TEST_"))
    args = [x for k in keys if os.environ.get(k) for x in ("-e", f"{k}={os.environ[k]}")]
    args += [x for k, v in data().flow_values(os.environ.get("TEST_ENV", "")).items() for x in ("-e", f"{k}={v}")]
    dev = ["--device", os.environ["ANDROID_DEVICE_ID"]] if os.environ.get("ANDROID_DEVICE_ID") else []
    r = subprocess.run([os.environ.get("TH_BASH") or "bash", "-c", 'maestro "$@"', "maestro", *dev, "test", *args, path.replace(os.sep, "/")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    return r.returncode, re.sub(r"\x1b\[[0-9;]*m", "", r.stdout + r.stderr)


def flow_cases(module):
    d = os.path.join("mobile", "flows", module)
    for old in glob.glob(os.path.join(d, "zz-provefail-*")): os.remove(old)
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        hit = re.match(r"(TC-[A-Z0-9-]+-\d{3})_.*\.yaml$", f)
        if not hit: continue
        with open(os.path.join(d, f), encoding="utf-8", newline="") as fh: src = fh.read()
        yield hit[1], src, os.path.join(d, f)


def prove_flow(module, case, src, path):
    code, out = run_flow(path)
    if code: return 0, 0, ["the flow does not pass as it is: make it pass first"]
    found, ok, bad = flow_checks(src), 0, []
    tmp = os.path.join(os.path.dirname(path), f"zz-provefail-{case}.yaml")
    try:
        for a, b in found:
            new = flow_mutant(src, a, b)
            if new is None: bad.append(f"line {a + 1}: cannot be reversed; put visible: or notVisible: on its own line"); continue
            with open(tmp, "w", encoding="utf-8", newline="") as f: f.write(new)
            code, out = run_flow(tmp)
            if code and re.search(MARK + r"[^\n]*FAILED|FAILED[^\n]*" + MARK, out): ok += 1
            elif code: bad.append(f"line {a + 1}: the copy failed somewhere else, so nothing is proven")
            else: bad.append(f"line {a + 1}: still passes when reversed (the check is skipped or cannot fail)")
    finally:
        if os.path.exists(tmp): os.remove(tmp)
    return ok, len(found), bad


def main(a):
    use = "Usage: prove-fail.sh web|api|mobile <module> [--ids TC-X-001,...] [--tag smoke] [--env <name>]"
    kind, module, ids, tag = (a[0] if a else ""), (a[1].upper() if len(a) > 1 else ""), [], ""
    rest = a[2:]
    while rest:
        if rest[0] == "--ids" and len(rest) > 1: ids = rest[1].split(",")
        elif rest[0] == "--tag" and len(rest) > 1: tag = rest[1]
        else: sys.exit(use)
        rest = rest[2:]
    if kind not in (*CHECK, "mobile") or not re.fullmatch(r"[A-Z0-9-]+", module): sys.exit(use)
    if kind != "api": cases = list((web_cases if kind == "web" else flow_cases)(module))
    else:
        try:
            with open(os.path.join("api", "collections", f"{module}.postman_collection.json"), encoding="utf-8") as f: col = json.load(f)
        except OSError: sys.exit(f"No API tests for {module} yet")
        cases = [(m[1], events(it), it) for it in col.get("item", []) if (m := re.match(r"\[(TC-[A-Z0-9-]+-\d{3})\]", it.get("name", "")))]
    done = failed = 0
    for case, text, what in cases:
        label = what.get("name", "") if kind == "api" else text
        if (ids and case not in ids) or (tag and not re.search("@" + re.escape(tag) + r"\b", label)) or "TESTHIVE:STUB" in (json.dumps(what) if kind == "api" else text): continue
        if re.search(r"(?:test\.fail\(|known bug:?\s*BUG-|#\s*BUG-[A-Z0-9-]+)", text, re.I): print(f"SKIPPED {case}: already expected to fail on a known bug"); continue
        ok, total, bad = prove_api(module, case, col, what) if kind == "api" else (prove_web if kind == "web" else prove_flow)(module, case, text, what)
        done += 1
        if total and ok == total:
            os.makedirs("reports", exist_ok=True)
            with open(proof_path(case), "w", encoding="utf-8") as f: f.write(f"PASS {ok}/{total} checks can fail, {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}, test {fingerprint(text)}\n")
            print(f"CAN FAIL {case}: {ok}/{total} checks", flush=True)
        else:
            failed += 1
            if os.path.exists(proof_path(case)): os.remove(proof_path(case))
            print(f"NOT PROVEN {case}: {ok}/{total} checks\n" + "\n".join("  - " + b for b in (bad or ["no check of its own in the test"])), flush=True)
    if not done: print("No written tests matched."); sys.exit(1)
    print(f"PROVE-FAIL {module} ({kind}): {done - failed} of {done} tests proven")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(sys.argv[1:])
