"""TestHive shared test data: one file per environment, test-data/<env>.csv, with the same DATA IDs in each. Cases and tests name
data by ID, so the same test runs on every environment. Called by the run scripts, check-data.sh and check-env.sh.
Formats: docs/FORMATS.md (test data). Passwords and tokens are never in these files: Secret names the .env setting that holds one."""
import sys, os, re, csv, json, glob, time, random, datetime, urllib.request, urllib.error, subprocess, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design, tools
from analysis import refs

sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")  # the run scripts read it line by line, also on Windows
DIR = os.environ.get("TH_DATA", "test-data")
COLS = ["ID", "Name", "Type", "Role", "State", "Values", "Secret", "Use", "Cases", "Status"]
SAME = ("Name", "Type", "Role", "State", "Use")  # equal in every environment's file
STATUS, USE = ("Ready", "Used", "Missing", "Blocked"), ("Shared", "Once")
ID = re.compile(r"DATA-\d{3,}")
KEY = re.compile(r"[a-z][a-z0-9_]*")
SECRET_WORD = re.compile(r"password|passwd|secret|token|api_?key|pin$", re.I)
RULE = re.compile(r"\{([^{}]*)\}")
DATE = re.compile(r"(today|yesterday|tomorrow)((?:[+-]\d+[dmy])*)(?:\|([DMY/.\- ]+))?")
UNIQUE = re.compile(r"unique|unique email|digits \d{1,2}")


def path(env): return os.path.join(DIR, f"{env or 'default'}.csv")


def load(env):
    p = path(env)
    if not os.path.exists(p): return []
    with open(p, encoding="utf-8-sig", newline="") as f:
        return [{k: (r.get(k) or "").strip() for k in COLS} for r in csv.DictReader(f) if (r.get("ID") or "").strip()]


def values(row):
    """{field: raw value} of a row's Values ("name=Sara Test; mobile=05{digits 8}")."""
    out = {}
    for part in row["Values"].split(";"):
        k, eq, v = part.partition("=")
        if eq: out[k.strip()] = v.strip()
    return out


def add_months(d, n):
    m = d.month - 1 + n; y = d.year + m // 12; m = m % 12 + 1
    for day in range(d.day, 27, -1):
        try: return d.replace(year=y, month=m, day=day)
        except ValueError: pass
    return d.replace(year=y, month=m, day=min(d.day, 28))


def date_rule(rule, today=None):
    m = DATE.fullmatch(rule.strip())
    if not m: return None
    d = today or datetime.date.today()
    if m[1] != "today": d += datetime.timedelta(days=-1 if m[1] == "yesterday" else 1)
    for n, unit in re.findall(r"([+-]\d+)([dmy])", m[2]):
        d = d + datetime.timedelta(days=int(n)) if unit == "d" else add_months(d, int(n) * (12 if unit == "y" else 1))
    return (m[3] or "YYYY-MM-DD").replace("YYYY", f"{d.year:04d}").replace("MM", f"{d.month:02d}").replace("DD", f"{d.day:02d}")


def unique_rule(rule):
    if rule == "unique": return "qa" + format(int(time.time() * 1000), "x") + format(random.randrange(4096), "03x")
    if rule == "unique email": return unique_rule("unique") + "@example.com"
    m = re.fullmatch(r"digits (\d{1,2})", rule)
    return "".join(random.choice("0123456789") for _ in range(int(m[1]))) if m else None


def resolve(v, unique=True):
    """The value with its rules worked out: dates always; unique values only when asked (a web test makes its own)."""
    def one(m):
        r = date_rule(m[1])
        if r is None and unique: r = unique_rule(m[1].strip())
        return m[0] if r is None else r
    return RULE.sub(one, v)


def fields(env):
    """{DATA-NNN: {field: value}} for a run; "secret" comes from the environment's settings, by the name in Secret."""
    return {r["ID"]: fields_of(r) for r in load(env)}


def fields_of(r):
    v = {k: resolve(x) for k, x in values(r).items()}
    if r["Secret"]: v["secret"] = os.environ.get(r["Secret"], "")
    return v


PLACE = re.compile(r"\{\{(DATA-\d{3,})\.([a-z][a-z0-9_]*)\}\}")


def fill_text(t, data, missing, secrets=False):
    """Replaces {{DATA-001.mobile}}; {{DATA-001.secret}} is left for the run's own secrets unless asked. Unknown names go to missing."""
    def one(m):
        if m[1] not in data or m[2] not in data[m[1]]: missing.add(f"{m[1]}.{m[2]}"); return m[0]
        if m[2] == "secret" and not secrets: return m[0]
        return data[m[1]][m[2]]
    return PLACE.sub(one, t)


def fill_collection(col, env):
    """The collection with each request's data values in place; a request gets its own unique values. Returns (collection, missing names)."""
    missing, items = set(), []
    for it in col.get("item", []):
        data = {i: {k: json.dumps(v, ensure_ascii=False)[1:-1] for k, v in f.items()} for i, f in fields(env).items()}
        items.append(json.loads(fill_text(json.dumps(it, ensure_ascii=False), data, missing)))
    return dict(col, item=items), missing


def api_globals(env):
    """Postman globals: the accounts and tokens of the run's environment, and the secret of each data row."""
    g = {k: v for k, v in os.environ.items() if re.fullmatch(r"TEST_[A-Z0-9_]*(?:USER|PASSWORD|TOKEN)", k) and v}
    g.update({f"{i}.secret": f["secret"] for i, f in fields(env).items() if f.get("secret")})
    return {"values": [{"key": k, "value": v, "enabled": True} for k, v in sorted(g.items())]}


def flow_values(env, remote=False):
    """{DATA_001_mobile: value} for Maestro. On a remote device the secrets of tokens and keys are left out."""
    out = {}
    for r in load(env):
        for k, v in fields_of(r).items():
            if k == "secret" and (not v or (remote and re.search(r"TOKEN|SECRET|KEY", r["Secret"]))): continue
            out[f"{r['ID'].replace('-', '_')}_{k}"] = v
    return out


def files():
    return {os.path.basename(p)[:-4]: load(os.path.basename(p)[:-4]) for p in sorted(glob.glob(os.path.join(DIR, "*.csv")))}


def is_prod(env): return bool(re.fullmatch(r"(?:prod|production|live)(?:[-_.].*)?|prd", env, re.I))


def problems():
    """(errors, warnings) of all the data files together."""
    err, warn, all_ = [], [], files()
    if not all_: return [f"no data files yet: {DIR}/<env>.csv"], []
    for env, rows in all_.items():
        seen = set()
        for r in rows:
            at = f"{env}: {r['ID']}"
            if not ID.fullmatch(r["ID"]): err.append(f"{at}: the ID must be DATA-<NNN>")
            if r["ID"] in seen: err.append(f"{at}: the ID is used twice")
            seen.add(r["ID"])
            if not r["Name"]: err.append(f"{at}: no Name")
            if r["Use"] not in USE: err.append(f"{at}: Use must be Shared or Once")
            if r["Status"].split(":")[0].strip() not in STATUS: err.append(f"{at}: Status must start with {', '.join(STATUS)}")
            if r["Secret"] and not re.fullmatch(r"TEST_[A-Z0-9_]+", r["Secret"]): err.append(f"{at}: Secret is the name of a setting in .env.{env} that starts with TEST_, never the value")
            for k, v in values(r).items():
                if not KEY.fullmatch(k): err.append(f"{at}: field name '{k}': small letters, digits and _ only")
                if SECRET_WORD.search(k) and not re.match(r"(?:invalid|wrong|bad|short|long|new)_", k): err.append(f"{at}: '{k}' looks like a password or token: put it in .env.{env} and its name in Secret (wrong_... and new_... are test inputs)")
                for rule in RULE.findall(v):
                    if date_rule(rule) is None and not UNIQUE.fullmatch(rule.strip()): err.append(f"{at}: unknown rule {{{rule}}}")
            if any(p.strip() and "=" not in p for p in r["Values"].split(";")): err.append(f"{at}: Values are field=value pairs separated by ;")
    main = {e: rows for e, rows in all_.items() if not is_prod(e)}
    ref = {}
    for env, rows in main.items():
        for r in rows: ref.setdefault(r["ID"], (env, r))
    for env, rows in all_.items():
        have = {r["ID"]: r for r in rows}
        for i, (e0, r0) in ref.items():
            if i not in have:
                if not is_prod(env): err.append(f"{env}: {i} ({r0['Name']}) is missing (it is in {e0}): add it with this environment's values, Status Missing until it exists")
                continue
            for k in SAME:
                if have[i][k] != r0[k]: err.append(f"{env}: {i}: {k} is '{have[i][k]}', but '{r0[k]}' in {e0}")
            if set(values(have[i])) != set(values(r0)): err.append(f"{env}: {i}: its fields differ from {e0}: {', '.join(sorted(set(values(have[i])) ^ set(values(r0))))}")
        if ref: err += [f"{env}: {i} is only on production" for i in have if i not in ref]
    return err, warn


def needed(module, only=None):
    """{DATA ID: [case IDs]} the module's approved cases (or only these) name; None without an approved design."""
    b = tools.design_baseline(module)
    if not b: return None
    out = {}
    for c in b[1]:
        if not design.active(c) or (only is not None and c["ID"] not in only): continue
        for i in sorted(set(ID.findall(" ".join(c[k] for k in ("Preconditions", "Steps", "Expected Result", "Test Data"))))): out.setdefault(i, []).append(c["ID"])
    return out


def cmd_check(a):
    err, warn = problems()
    for w in warn: print("  warning: " + w)
    if err: print("DATA NOT OK:\n" + "\n".join("- " + e for e in err[:40]) + (f"\n- … {len(err) - 40} more" if len(err) > 40 else "")); sys.exit(1)
    print("DATA OK: " + ", ".join(f"{e} {len(r)} rows" for e, r in files().items()))


def answers(url):
    """(ok, what was seen) of an address: any answer below 500 counts."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "TestHive"}), timeout=15) as r: return True, str(r.status)
    except urllib.error.HTTPError as e: return e.code < 500, str(e.code)
    except (urllib.error.URLError, OSError, ValueError) as e: return False, str(getattr(e, "reason", e))[:120]


def cmd_env(a):
    """Checks an environment before a cycle; its settings are already loaded (check-env.sh)."""
    module, env = (a[0].upper() if a else ""), os.environ.get("TEST_ENV", "")
    bad, seen = [], []
    def line(ok, what, why=""):
        print(f"  {'Ready    ' if ok else 'NOT READY'} {what}{': ' + why if why else ''}")
        if not ok: bad.append(what)
    print(f"ENVIRONMENT {env or 'default (.env)'}{' - PRODUCTION: only prod-safe cases, and only when a person asks' if os.environ.get('TH_PROD') else ''}")
    kinds = set()
    if module:
        b = tools.design_baseline(module)
        if not b: print(f"  {module} has no approved design yet: its data is not checked")
        else: kinds = {c["Platform"] for c in b[1] if design.active(c)}
    for key, plats in (("BASE_URL", {"Web"}), ("API_BASE_URL", {"API"})):
        url = os.environ.get(key, "")
        if url:
            ok, saw = answers(url); line(ok, key, f"answered {saw}" if ok else f"no usable answer ({saw})")
        elif kinds & plats: line(False, key, "not set")
    if kinds & {"Android", "Both"}:
        app = os.environ.get("APP_ID", ""); line(bool(app), "APP_ID", "" if app else "not set")
        import targets
        dev = targets.adb_devices(); line(bool(dev), "Android device", f"{len(dev)} connected" if dev else "none connected (or a BrowserStack target)")
        if app and dev and re.fullmatch(r"[A-Za-z0-9_.]+", app):
            out = subprocess.run([shutil.which("adb"), "-s", dev[0], "shell", "dumpsys", "package", app], capture_output=True, text=True, errors="replace").stdout
            v = re.search(r"versionName=(\S+)", out); line(bool(v), "App on the device", f"version {v[1]}" if v else "not installed")
    accounts = sorted({m[1] for k in os.environ if (m := re.fullmatch(r"TEST_(?:(.*)_)?USER", k)) and os.environ[k]}, key=lambda x: x or "")
    for r in accounts:
        k = f"TEST_{r}_PASSWORD" if r else "TEST_USER_PASSWORD"
        line(bool(os.environ.get(k)), f"Account {r.lower() if r else 'default'}", "" if os.environ.get(k) else f"{k} is not set")
    if not accounts: print("  -         no test account set (TEST_USER, or TEST_<ROLE>_USER)")
    rows = {r["ID"]: r for r in load(env)}
    err = [e for e in problems()[0] if e.startswith(f"{env or 'default'}:")] if files() else []
    for e in err: line(False, "Data file", e)
    only = None
    if module and os.environ.get("TH_PROD") and tools.design_baseline(module):
        import prod  # here, not at the top: it is needed on production only
        only = prod.allowed(module, env)
    need = needed(module, only) if module else None
    if need is not None:
        for i, cs in need.items():
            r = rows.get(i)
            if not r: line(False, i, f"not in {path(env)} (needed by {', '.join(cs)})"); continue
            if r["Secret"] and not os.environ.get(r["Secret"]): line(False, i, f"{r['Secret']} is not set (needed by {', '.join(cs)})")
            elif not r["Status"].startswith("Ready"): line(False, i, f"{r['Status']} (needed by {', '.join(cs)})")
            else: seen.append(i)
        if seen: print(f"  Ready     data: {', '.join(seen)}")
        if not need: print("  -         the approved cases name no DATA IDs")
    print("  Not checked here: that each account can log in, and the version of a web app or API. Run the login smoke case, and ask which build is deployed.")
    print(f"ENV {'NOT READY: ' + '; '.join(dict.fromkeys(bad)) if bad else 'READY'}")
    sys.exit(1 if bad else 0)


def cmd_web(a):
    """Writes the run's data for the web fixture: no secrets in the file, only the name of the setting that holds each."""
    env = os.environ.get("TEST_ENV", "")
    d = {r["ID"]: {"values": {k: resolve(v, unique=False) for k, v in values(r).items()}, "secret": r["Secret"]} for r in load(env)}
    with open(a[0], "w", encoding="utf-8", newline="\n") as f: json.dump(d, f, ensure_ascii=False)


def cmd_api(a):
    """<collection> <collection out> <globals out>: fills the data in; stops on a name the environment's file does not have."""
    env = os.environ.get("TEST_ENV", "")
    with open(a[0], encoding="utf-8") as f: col = json.load(f)
    col, missing = fill_collection(col, env)
    if missing: print(f"STOPPED: {path(env)} does not have {', '.join(sorted(missing))}. Data of another environment is never used.", file=sys.stderr); sys.exit(2)
    for p, x in ((a[1], col), (a[2], api_globals(env))):
        with open(p, "w", encoding="utf-8", newline="\n") as f: json.dump(x, f, ensure_ascii=False)


def used_by_flows(module):
    """The ${DATA_001_x} names in the module's flows and the shared subflows."""
    out = set()
    for top in (os.path.join("mobile", "flows", module), os.path.join("mobile", "subflows")):
        for p in glob.glob(os.path.join(top, "**", "*.yaml"), recursive=True):
            with open(p, encoding="utf-8", errors="replace") as f: out |= set(re.findall(r"DATA_\d{3,}_[a-z0-9_]+", f.read()))
    return out


def cmd_mobile(a):
    """<module>: the values the flows read, one "-e" and "KEY=value" per line."""
    env = os.environ.get("TEST_ENV", ""); v = flow_values(env)
    missing = used_by_flows(a[0]) - set(v)
    if missing: print(f"STOPPED: {path(env)} does not have {', '.join(sorted(missing))} (or its secret is not set). Data of another environment is never used.", file=sys.stderr); sys.exit(2)
    for k, x in v.items(): print("-e"); print(f"{k}={x}")


if __name__ == "__main__":
    {"check": cmd_check, "env": cmd_env, "web": cmd_web, "api": cmd_api, "mobile": cmd_mobile}[sys.argv[1]](sys.argv[2:])
