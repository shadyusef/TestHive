"""TestHive publishing: approved test cases to Azure Test Plans, Jira with Xray or Zephyr, and bugs to Azure Boards or Jira, sent
directly or written as a file those tools import. Called by scripts/publish-cases.sh and send-bugs.sh.
Nothing is sent without a preview (its code is asked for again) and the name of the person who approved it. What the target holds
is read first: a case edited there is a conflict, never overwritten; nothing is ever deleted or closed there.
The content comes from the approved baseline and the bug register. Formats: docs/FORMATS.md (publishing)."""
import sys, os, re, csv, io, json, html, time, base64, hashlib, uuid, urllib.request, urllib.error, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analysis import die, read_csv, write_csv, refs
import design, tools, execute, data, allure, api_evidence

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
LINKS = os.path.join(design.TC_DIR, "links.csv")
LINK_COLS = ["ID", "Target", "Project", "External ID", "Link", "Checksum", "Version", "Status", "Updated At"]
OUT = os.path.join(design.TC_DIR, "export")
SETTINGS = {"azure": ("AZURE_ORG_URL", "AZURE_PROJECT", "AZURE_PAT"), "jira": ("JIRA_URL", "JIRA_PROJECT", "JIRA_EMAIL", "JIRA_TOKEN"),
            "xray": ("JIRA_URL", "JIRA_PROJECT", "JIRA_EMAIL", "JIRA_TOKEN", "XRAY_CLIENT_ID", "XRAY_CLIENT_SECRET"), "zephyr": ("JIRA_PROJECT", "ZEPHYR_TOKEN"), "csv": ()}
AZURE_PRIORITY = {"P0": 1, "P1": 2, "P2": 3, "P3": 4}
NAME_PRIORITY = {"P0": "Highest", "P1": "High", "P2": "Medium", "P3": "Low"}
ZEPHYR_PRIORITY = {"P0": "High", "P1": "High", "P2": "Normal", "P3": "Low"}
AZURE_SEVERITY = {"Blocker": "1 - Critical", "Major": "2 - High", "Minor": "3 - Medium"}
LOST = {"azure": "requirement links (they stay in TestHive)", "xray": "priority, requirement links", "zephyr": "requirement links", "csv": "nothing"}
MARK = re.compile(r"^\s*\[((?:TC|BUG)-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d{3,})\]")
MAX_ATTACH = 10_000_000


def setting(n): return os.environ.get(n, "").strip()


def need(target):
    gone = [n for n in SETTINGS[target] if not setting(n)]
    if gone: die(f"Not set in .env: {', '.join(gone)}. A person adds them (templates/env.example says where they come from); or write a file instead: --export")


# ---------- the network ----------

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None  # the credentials go to the address in .env and nowhere else


class Refused(Exception): pass


def call(method, url, body=None, headers=None, kind="application/json"):
    """(status, JSON or None). Stops on anything but https; the message of a failure never holds a credential."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" and u.hostname not in ("127.0.0.1", "localhost"): die(f"{u.scheme}://{u.hostname}: only https addresses are used, because a token is sent")
    raw = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
    for turn in range(4):
        r = urllib.request.Request(url, data=raw, method=method, headers={"Accept": "application/json", "User-Agent": "TestHive", **({"Content-Type": kind} if raw is not None else {}), **(headers or {})})
        try:
            with urllib.request.build_opener(NoRedirect).open(r, timeout=60) as a: code, t = a.status, a.read().decode("utf-8", "replace")
            break
        except urllib.error.HTTPError as e:
            t = e.read(20000).decode("utf-8", "replace")
            if e.code == 429 and turn < 3: time.sleep(min(float(e.headers.get("Retry-After") or 2) if (e.headers.get("Retry-After") or "2").isdigit() else 2, 30)); continue
            if e.code == 404: return 404, None
            why = {401: "the user name or token is wrong or expired", 403: "this account may not do that", 302: "it asks for a login: the token is wrong or expired"}.get(e.code, "")
            raise Refused(f"{method} {u.hostname}{u.path} answered {e.code}{': ' + why if why else ''} {hide(re.sub(r'<[^>]+>', ' ', t))[:400]}".strip())
        except (urllib.error.URLError, OSError) as e: raise Refused(f"{u.hostname} did not answer: {getattr(e, 'reason', e)}")
    try: return code, json.loads(t) if t.strip() else None
    except ValueError: raise Refused(f"{u.hostname} did not answer with JSON (a login page?): check the address and the token")


def hide(t):
    for n in ("AZURE_PAT", "JIRA_TOKEN", "XRAY_CLIENT_SECRET", "XRAY_CLIENT_ID", "ZEPHYR_TOKEN"):
        if setting(n): t = t.replace(setting(n), "***")
    return t


def basic(user, token): return {"Authorization": "Basic " + base64.b64encode(f"{user}:{token}".encode()).decode()}


# ---------- what is published ----------

def plain(t):
    """Text as it is compared: no markup, one kind of space (the tools change both)."""
    t = re.sub(r"<br\s*/?>|</p>|</div>|</li>", "\n", str(t or ""), flags=re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", t)).replace("\u00a0", " ")).strip()


def digest(v): return hashlib.sha256(json.dumps(v, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def content(c): return digest([plain(c["title"]), plain(c["pre"]), [[plain(x) for x in s] for s in c["steps"]]])


def fields(c): return digest([c["priority"], c["tags"]])


def data_text(case):
    """The case's data by ID and plain name, never the values of an environment's file."""
    names = {}
    for rows in data.files().values(): names.update({r["ID"]: r["Name"] for r in rows if r["Name"]})
    ids = sorted(set(data.ID.findall(" ".join(case[k] for k in ("Preconditions", "Steps", "Expected Result", "Test Data")))))
    return "; ".join(f"{i} {names.get(i, '')}".strip() for i in ids) if ids else case["Test Data"]


def mapped(case, target, module):
    """A case as the target gets it: {id, title, pre, steps: [[action, data, expected]], priority, tags, reqs}."""
    acts, exps = allure.numbered(case["Steps"]) or {1: case["Steps"].strip()}, allure.numbered(case["Expected Result"])
    if not exps and case["Expected Result"].strip(): exps = {max(acts): case["Expected Result"].strip()}  # one result for the case: on its last step
    for n in sorted(set(exps) - set(acts)): exps[max(acts)] = "\n".join(x for x in (exps.get(max(acts)), exps.pop(n)) if x)
    steps, pre, d = [[acts[n], "", exps.get(n, "")] for n in sorted(acts)], case["Preconditions"].strip(), data_text(case)
    if pre.lower().rstrip(".") in ("none", "-", "n/a"): pre = ""
    if target == "zephyr": steps[0][1] = d
    elif target == "csv": steps[0][1] = d
    elif pre or d: steps.insert(0, [f"Precondition: {pre or 'none'}" + (f"\nTest data: {d}" if d and target == "azure" else ""), d if target == "xray" else "", ""]); pre = ""
    return {"id": case["ID"], "title": f"[{case['ID']}] {' '.join(case['Title'].split())}", "pre": pre, "steps": steps, "priority": case["Priority"], "tags": ["testhive", module.lower()] + refs(case["Tags"]), "reqs": refs(case["Requirements"])}


def cases_of(module, target):
    b = tools.design_baseline(module)
    if not b: die(f"{module} has no approved cases: only an approved design is published")
    live = [mapped(c, target, module) for c in b[1] if design.active(c)]
    bad = [f"{c['id']}: the title has {len(c['title'])} characters with its ID, Azure takes 128 (test-designer shortens it)" for c in live if target == "azure" and len(c["title"]) > 128]
    if bad: die("Nothing was written or sent:\n- " + "\n- ".join(bad))
    return b[0], live, [c["ID"] for c in b[1] if not design.active(c)]


# ---------- the tools ----------

class Azure:
    """Azure DevOps Services or Server (REST 7.1): test cases and bugs are work items."""
    api = "api-version=7.1"

    def __init__(self, o):
        self.org, self.project, self.o = setting("AZURE_ORG_URL").rstrip("/"), setting("AZURE_PROJECT"), o
        self.head = basic("", setting("AZURE_PAT")); self.root = f"{self.org}/{urllib.parse.quote(self.project)}/_apis"

    def link(self, i): return f"{self.org}/{urllib.parse.quote(self.project)}/_workitems/edit/{i}"

    def items(self, ids):
        out = []
        for n in range(0, len(ids), 200):
            _, r = call("GET", f"{self.root}/wit/workitems?ids={','.join(ids[n:n + 200])}&$expand=none&errorPolicy=omit&{self.api}".replace("$expand", "%24expand"), headers=self.head); out += [x for x in (r or {}).get("value", []) if x]
        return out

    def found(self, module, kind="Test Case", mark="TC"):
        q = f"SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project AND [System.WorkItemType] = '{kind}' AND [System.Title] CONTAINS '{mark}-{module}-'"
        _, r = call("POST", f"{self.root}/wit/wiql?{self.api}", {"query": q}, self.head)
        out = {}
        for x in self.items([str(w["id"]) for w in (r or {}).get("workItems", [])]):
            m = MARK.match(x["fields"].get("System.Title", ""))
            if m: out.setdefault(m[1], self.read(x))
        return out

    def read(self, x):
        f, steps = x["fields"], []
        for s in re.findall(r"<step\b.*?</step>", f.get("Microsoft.VSTS.TCM.Steps", ""), re.S):
            p = re.findall(r"<parameterizedString[^>]*?(?:/>|>(.*?)</parameterizedString>)", s, re.S)
            steps.append([html.unescape(p[0]) if p else "", "", html.unescape(p[1]) if len(p) > 1 else ""])
        return {"ext": str(x["id"]), "rev": x.get("rev"), "title": f.get("System.Title", ""), "pre": "", "steps": steps}

    def get(self, ext): r = self.items([ext]); return self.read(r[0]) if r else None

    def patch(self, c, first):
        p = lambda t: '<parameterizedString isformatted="true">' + html.escape("<P>" + html.escape(t, quote=False).replace("\n", "<BR/>") + "</P>" if t else "") + "</parameterizedString>"
        xml = f'<steps id="0" last="{len(c["steps"]) + 1}">' + "".join(f'<step id="{n}" type="{"ValidateStep" if s[2] else "ActionStep"}">{p(s[0])}{p(s[2])}<description/></step>' for n, s in enumerate(c["steps"], 2)) + "</steps>"
        v = {"System.Title": c["title"], "Microsoft.VSTS.TCM.Steps": xml, "Microsoft.VSTS.Common.Priority": AZURE_PRIORITY.get(c["priority"], 3), "System.Tags": "; ".join(c["tags"])}
        if first and self.o.get("area"): v["System.AreaPath"] = self.o["area"]
        if first and self.o.get("assigned-to"): v["System.AssignedTo"] = self.o["assigned-to"]
        return [{"op": "add", "path": f"/fields/{k}", "value": x} for k, x in v.items()]

    def new(self, kind, patch): return str(call("POST", f"{self.root}/wit/workitems/${urllib.parse.quote(kind)}?{self.api}", patch, self.head, "application/json-patch+json")[1]["id"])

    def create(self, c):
        i = self.new("Test Case", self.patch(c, True))
        if self.o.get("suite"): call("POST", f"{self.root}/testplan/Plans/{self.o['plan']}/Suites/{self.o['suite']}/TestCase?{self.api}", [{"workItem": {"id": int(i)}}], self.head)
        return i

    def update(self, ext, c, there):
        tags = self.items([ext])[0]["fields"].get("System.Tags", "")  # a tag someone added there stays
        c = dict(c, tags=list(dict.fromkeys(c["tags"] + [t.strip() for t in tags.split(";") if t.strip()])))
        call("PATCH", f"{self.root}/wit/workitems/{ext}?{self.api}", [{"op": "test", "path": "/rev", "value": there["rev"]}] + self.patch(c, False), self.head, "application/json-patch+json")

    def bug(self, b, cases):
        v = {"System.Title": b["title"], "Microsoft.VSTS.TCM.ReproSteps": b["html"], "Microsoft.VSTS.Common.Severity": AZURE_SEVERITY[b["severity"]], "System.Tags": "; ".join(b["tags"])}
        if self.o.get("area"): v["System.AreaPath"] = self.o["area"]
        if self.o.get("priority"): v["Microsoft.VSTS.Common.Priority"] = int(self.o["priority"]) if self.o["priority"].isdigit() else die("--priority for Azure is 1 to 4")
        return self.new("Bug", [{"op": "add", "path": f"/fields/{k}", "value": x} for k, x in v.items()]
                        + [{"op": "add", "path": "/relations/-", "value": {"rel": "Microsoft.VSTS.Common.TestedBy-Forward", "url": f"{self.org}/_apis/wit/workItems/{i}"}} for i in cases])

    def attach(self, ext, name, raw):
        _, r = call("POST", f"{self.root}/wit/attachments?fileName={urllib.parse.quote(name)}&{self.api}", raw, self.head, "application/octet-stream")
        call("PATCH", f"{self.root}/wit/workitems/{ext}?{self.api}", [{"op": "add", "path": "/relations/-", "value": {"rel": "AttachedFile", "url": r["url"]}}], self.head, "application/json-patch+json")


class Jira:
    """Jira issues (REST 2, the version that takes plain text; Cloud and Data Center)."""

    def __init__(self, o):
        self.url, self.project, self.o, self.head = setting("JIRA_URL").rstrip("/"), setting("JIRA_PROJECT"), o, basic(setting("JIRA_EMAIL"), setting("JIRA_TOKEN"))
        if not re.fullmatch(r"[A-Z][A-Z0-9_]+", self.project): die("JIRA_PROJECT is the project's key, for example SHOP")

    def link(self, k): return f"{self.url}/browse/{k}"

    def search(self, jql):
        out, page = [], ""
        while True:
            q = urllib.parse.urlencode({"jql": jql, "fields": "summary", "maxResults": 100, **({"nextPageToken": page} if page else {})})
            code, r = call("GET", f"{self.url}/rest/api/3/search/jql?{q}", headers=self.head)
            if code == 404:  # Data Center keeps the older search
                n = 0
                while True:
                    _, r = call("GET", f"{self.url}/rest/api/2/search?{urllib.parse.urlencode({'jql': jql, 'fields': 'summary', 'maxResults': 100, 'startAt': n})}", headers=self.head)
                    out += r["issues"]; n += len(r["issues"])
                    if not r["issues"] or n >= r["total"]: return out
            out += r.get("issues", []); page = r.get("nextPageToken")
            if not page: return out

    def found(self, module, kind="Bug", mark="BUG"):
        out = {}
        for x in self.search(f'project = "{self.project}" AND issuetype = "{self.o.get("type") or kind}" AND labels = testhive AND labels = "{module.lower()}"'):
            m = MARK.match(x["fields"].get("summary", ""))
            if m: out.setdefault(m[1], {"ext": x["key"], "title": x["fields"]["summary"]})
        return out

    def bug(self, b, cases):
        f = {"project": {"key": self.project}, "issuetype": {"name": self.o.get("type") or "Bug"}, "summary": b["title"][:255], "description": b["text"], "labels": [t.replace(" ", "-") for t in b["tags"]]}
        if self.o.get("priority"): f["priority"] = {"name": self.o["priority"]}
        k = call("POST", f"{self.url}/rest/api/2/issue", {"fields": f}, self.head)[1]["key"]
        for c in cases:
            try: call("POST", f"{self.url}/rest/api/2/issueLink", {"type": {"name": "Relates"}, "inwardIssue": {"key": k}, "outwardIssue": {"key": c}}, self.head)
            except Refused as e: print(f"  warning: {k} could not be linked to {c}: {e}")
        return k

    def attach(self, ext, name, raw):
        b = uuid.uuid4().hex
        body = f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode() + raw + f"\r\n--{b}--\r\n".encode()
        call("POST", f"{self.url}/rest/api/2/issue/{ext}/attachments", body, dict(self.head, **{"X-Atlassian-Token": "no-check"}), f"multipart/form-data; boundary={b}")


class Xray(Jira):
    """Xray Cloud: tests through its GraphQL interface, their title through Jira."""
    READ = "query($jql: String, $start: Int!) { getTests(jql: $jql, limit: 100, start: $start) { total results { issueId steps { action data result } jira(fields: [\"key\", \"summary\"]) } } }"

    def __init__(self, o):
        super().__init__(o); self.base = (setting("XRAY_URL") or "https://xray.cloud.getxray.app").rstrip("/")
        self.auth = {"Authorization": "Bearer " + str(call("POST", f"{self.base}/api/v2/authenticate", {"client_id": setting("XRAY_CLIENT_ID"), "client_secret": setting("XRAY_CLIENT_SECRET")})[1])}

    def gql(self, q, **v):
        _, r = call("POST", f"{self.base}/api/v2/graphql", {"query": q, "variables": v}, self.auth)
        if (r or {}).get("errors"): raise Refused("Xray: " + hide("; ".join(str(e.get("message", e)) for e in r["errors"]))[:400])
        return r["data"]

    def tests(self, jql):
        out = []
        while True:
            r = self.gql(self.READ, jql=jql, start=len(out))["getTests"]; out += r["results"]
            if not r["results"] or len(out) >= r["total"]: return out

    def read(self, x): return {"ext": x["jira"]["key"], "issue": x["issueId"], "title": x["jira"].get("summary", ""), "pre": "", "steps": [[s.get("action") or "", s.get("data") or "", s.get("result") or ""] for s in x.get("steps") or []]}

    def found(self, module):
        out = {}
        for x in self.tests(f'project = "{self.project}" AND labels = testhive AND labels = "{module.lower()}"'):
            m = MARK.match(x["jira"].get("summary", ""))
            if m: out.setdefault(m[1], self.read(x))
        return out

    def get(self, ext): r = self.tests(f'key = "{ext}"'); return self.read(r[0]) if r else None

    def create(self, c):
        r = self.gql("mutation($steps: [CreateStepInput], $jira: JSON!) { createTest(testType: { name: \"Manual\" }, steps: $steps, jira: $jira) { test { issueId jira(fields: [\"key\"]) } warnings } }",
                     steps=[{"action": s[0], "data": s[1], "result": s[2]} for s in c["steps"]], jira={"fields": {"summary": c["title"], "project": {"key": self.project}, "labels": c["tags"]}})["createTest"]
        return r["test"]["jira"]["key"]

    def update(self, ext, c, there):
        if plain(there["title"]) != plain(c["title"]): call("PUT", f"{self.url}/rest/api/2/issue/{ext}", {"fields": {"summary": c["title"]}}, self.head)
        self.gql("mutation($id: String!) { removeAllTestSteps(issueId: $id) }", id=there["issue"])
        for s in c["steps"]: self.gql("mutation($id: String!, $step: CreateStepInput!) { addTestStep(issueId: $id, step: $step) { id } }", id=there["issue"], step={"action": s[0], "data": s[1], "result": s[2]})


class Zephyr:
    """Zephyr Scale Cloud (REST v2)."""

    def __init__(self, o):
        self.url, self.project, self.o = (setting("ZEPHYR_URL") or "https://api.zephyrscale.smartbear.com/v2").rstrip("/"), setting("JIRA_PROJECT"), o; self.head = {"Authorization": "Bearer " + setting("ZEPHYR_TOKEN")}

    def link(self, k): return f"{setting('JIRA_URL').rstrip('/')}/projects/{self.project}?selectedItem=com.atlassian.plugins.atlassian-connect-plugin:com.kanoah.test-manager__main-project-page#!/testCase/{k}" if setting("JIRA_URL") else ""

    def pages(self, path):
        out, n = [], 0
        while True:
            code, r = call("GET", f"{self.url}/{path}{'&' if '?' in path else '?'}maxResults=100&startAt={n}", headers=self.head)
            if code == 404: return out
            v = r.get("values") or []; out += v; n += len(v)
            if not v or r.get("isLast") or n >= (r.get("total") or n + 1): return out

    def read(self, x):
        steps = [s.get("inline") or {} for s in self.pages(f"testcases/{x['key']}/teststeps")]
        return {"ext": x["key"], "raw": x, "title": x.get("name", ""), "pre": x.get("precondition") or "", "steps": [[s.get("description") or "", s.get("testData") or "", s.get("expectedResult") or ""] for s in steps]}

    def found(self, module):
        out = {}
        for x in self.pages(f"testcases?projectKey={self.project}"):
            m = MARK.match(x.get("name", ""))
            if m and m[1].startswith(f"TC-{module}-") and m[1] not in out: out[m[1]] = self.read(x)
        return out

    def get(self, ext): code, x = call("GET", f"{self.url}/testcases/{ext}", headers=self.head); return self.read(x) if x else None

    def steps(self, key, c):
        t = lambda v: html.escape(v, quote=False).replace("\n", "<br/>")
        for n in range(0, len(c["steps"]), 100):
            call("POST", f"{self.url}/testcases/{key}/teststeps", {"mode": "APPEND" if n else "OVERWRITE", "items": [{"inline": {"description": t(s[0]), "testData": t(s[1]), "expectedResult": t(s[2])}} for s in c["steps"][n:n + 100]]}, self.head)

    def create(self, c):
        b = {"projectKey": self.project, "name": c["title"][:255], "precondition": html.escape(c["pre"], quote=False).replace("\n", "<br/>"), "priorityName": ZEPHYR_PRIORITY.get(c["priority"], "Normal"), "labels": c["tags"]}
        if self.o.get("folder-id"): b["folderId"] = int(self.o["folder-id"])
        k = call("POST", f"{self.url}/testcases", b, self.head)[1]["key"]; self.steps(k, c); return k

    def update(self, ext, c, there):
        keep = {k: there["raw"][k] for k in ("id", "key", "project", "priority", "status", "objective", "estimatedTime", "component", "folder", "owner", "customFields") if there["raw"].get(k) is not None}
        call("PUT", f"{self.url}/testcases/{ext}", dict(keep, name=c["title"][:255], precondition=html.escape(c["pre"], quote=False).replace("\n", "<br/>"), labels=list(dict.fromkeys(c["tags"] + (there["raw"].get("labels") or [])))), self.head); self.steps(ext, c)


TARGETS = {"azure": Azure, "xray": Xray, "zephyr": Zephyr}


# ---------- links, previews ----------

def links(): return read_csv(LINKS, LINK_COLS)


def save_link(row):
    rows = [r for r in links() if (r["ID"], r["Target"], r["Project"]) != (row["ID"], row["Target"], row["Project"])] + [dict(dict.fromkeys(LINK_COLS, ""), **row, **{"Updated At": execute.now()})]
    write_csv(LINKS, LINK_COLS, sorted(rows, key=lambda r: (r["Target"], r["Project"], r["ID"])))


def project(target): return {"azure": setting("AZURE_PROJECT"), "csv": ""}.get(target, setting("JIRA_PROJECT"))


def plan_cases(module, target, t, cases, over):
    """[(what, case, external case or None)]: create, update, unchanged, link, conflict, gone."""
    mine = {r["ID"]: r for r in links() if r["Target"] == target and r["Project"] == t.project}
    there, out = t.found(module), []
    for c in cases:
        l = mine.get(c["id"]) or {}; x = there.get(c["id"])
        if l.get("External ID") and (not x or x["ext"] != l["External ID"]): x = t.get(l["External ID"])
        same = x and content(x) == content(c)
        old, _, extra = l.get("Checksum", "").partition(":")
        if not x: what = "gone" if l.get("External ID") and c["id"] not in over else "create"
        elif same: what = "unchanged" if l.get("External ID") == x["ext"] and extra == fields(c) else "link" if l.get("External ID") != x["ext"] else "update"
        elif (old and content(x) == old) or l.get("Status") == "Sending" or c["id"] in over: what = "update"
        else: what = "conflict"
        out.append((what, c, x))
    return out


def code_of(module, target, plan): return digest([module, target, [(w, c.get("id"), content(c) if "steps" in c else digest(c), (x or {}).get("ext"), content(x) if x and "steps" in x else "") for w, c, x in plan]])[:8]


def options(a, value, flag):
    pos, o, i = [], {}, 0
    while i < len(a):
        n = a[i][2:] if a[i].startswith("--") else None
        if n in flag: o[n] = True; i += 1
        elif n in value:
            if i + 1 >= len(a): die(f"{a[i]} needs a value")
            o[n] = a[i + 1]; i += 2
        elif n is not None: die(f"Unknown option {a[i]}")
        else: pos.append(a[i]); i += 1
    if len(pos) != 1 or not execute.MODULE.fullmatch(pos[0].upper()): die("Name one module")
    return pos[0].upper(), o


def approved(o, code):
    """The person who approved this very preview; stops otherwise."""
    if not o.get("preview") or o["preview"] is True: die("Sending needs the code of the preview a person approved: --preview <code>")
    if o["preview"] != code: die(f"The preview {o['preview']} is not what would be sent now: the cases, the bugs or the target changed. Make a new preview and show it.")
    execute.human("sending to Azure or Jira")
    return execute.signed(o.get("approved-by"))


def log(module, what, target, by, note):
    p, cols = os.path.join(design.TC_DIR, "publish-log.csv"), ["At", "By", "Action", "Module", "Target", "Project", "Result"]
    write_csv(p, cols, read_csv(p, cols) + [{"At": execute.now(), "By": by, "Action": what, "Module": module, "Target": target, "Project": project(target), "Result": note}])


def cell(v): return "'" + v if v[:1] in ("=", "+", "-", "@") and not re.fullmatch(r"-?\d+", v) else v  # never a formula in Excel


def write_files(name, head, groups, most, size=20_000_000):
    """One CSV, or several when a limit is reached; a group (the rows of one case) is never cut. Returns [(path, groups)]."""
    os.makedirs(os.path.dirname(name), exist_ok=True); parts, now_, used = [], [], 0
    def text(rows): s = io.StringIO(); csv.writer(s, lineterminator="\r\n").writerows([[cell(str(v)) for v in r] for r in rows]); return s.getvalue()
    for g in groups:
        n = len(text(g).encode())
        if now_ and (len(now_) >= most or used + n > size - 2000): parts.append(now_); now_, used = [], 0
        now_.append(g); used += n
    if now_: parts.append(now_)
    out = []
    for i, p in enumerate(parts, 1):
        f = f"{name}{f'-part{i}' if len(parts) > 1 else ''}.csv"
        with open(f, "w", encoding="utf-8-sig" if "azure" not in os.path.basename(name) else "utf-8", newline="") as h: h.write(text([head]) + "".join(text(g) for g in p))
        out.append((f.replace(os.sep, "/"), len(p)))
    return out


def ids_in(path, module, mark):
    """{TestHive ID: external ID} of a file exported from the tool (CSV or Excel)."""
    if not os.path.isfile(path): die(f"No file {path}")
    if path.lower().endswith(".xlsx"):
        import openpyxl  # already needed by the review workbooks
        rows = [[str(v) if v is not None else "" for v in r] for r in openpyxl.load_workbook(path, read_only=True, data_only=True).active.iter_rows(values_only=True)]
    else:
        with open(path, encoding="utf-8-sig", newline="") as f: rows = list(csv.reader(f))
    low = [[c.strip().lower() for c in r] for r in rows[:10]]
    at = next((i for i, r in enumerate(low) if {"title", "summary", "name"} & set(r) and {"id", "issue key", "key"} & set(r)), None)
    if at is None: die("The file needs a column ID or Issue key, and a column Title, Summary or Name")
    k = next(low[at].index(x) for x in ("issue key", "key", "id") if x in low[at]); t = next(low[at].index(x) for x in ("title", "summary", "name") if x in low[at]); out = {}
    for r in rows[at + 1:]:
        m = MARK.match(r[t]) if len(r) > max(k, t) else None
        if m and r[k].strip() and m[1].startswith(f"{mark}-{module}-"):
            if out.setdefault(m[1], r[k].strip()) != r[k].strip(): die(f"{m[1]} is in the file twice ({out[m[1]]}, {r[k].strip()}): a person removes the copy in the tool first")
    if not out: die(f"No title in the file starts with [{mark}-{module}-...]")
    return out


# ---------- cases ----------

CASE_USAGE = "Usage: publish-cases.sh <MODULE> --to azure|xray|zephyr|csv --preview | --publish --preview <code> --approved-by <name> | --export | --link <file>"


def cmd_cases(a):
    if "--preview" in a and "--publish" not in a: a = [x if x != "--preview" else "--show" for x in a]
    module, o = options(a, ("to", "preview", "approved-by", "link", "overwrite", "area", "assigned-to", "plan", "suite", "folder", "folder-id", "only"), ("show", "publish", "export", "again"))
    target = o.get("to")
    if target not in ("azure", "xray", "zephyr", "csv") or sum(bool(o.get(k)) for k in ("show", "publish", "export", "link")) != 1: die(CASE_USAGE)
    if bool(o.get("plan")) != bool(o.get("suite")) or not (o.get("plan", "1") + o.get("suite", "1") + o.get("folder-id", "1")).isdigit(): die("--plan and --suite go together; they and --folder-id are numbers")
    version, cases, removed = cases_of(module, target)
    if o.get("only"):
        want = refs(o["only"].replace(",", ";")); gone = [i for i in want if i not in {c["id"] for c in cases}]
        if gone: die(f"Not active cases of the approved design: {', '.join(gone)}")
        cases = [c for c in cases if c["id"] in want]
    if o.get("link"): return link_cases(module, target, o["link"], version, cases)
    if o.get("export"): return export_cases(module, target, version, cases, o)
    if target == "csv": die("csv is a file only: --export")
    need(target); t = TARGETS[target](o); over = set(refs(o.get("overwrite", "").replace(",", ";")))
    plan = plan_cases(module, target, t, cases, over); code = code_of(module, target, plan)
    n = lambda *w: [c["id"] for x, c, _ in plan if x in w]
    mine = {r["ID"] for r in links() if r["Target"] == target and r["Project"] == t.project and r["External ID"]}
    if o.get("show"):
        print(f"PREVIEW {module} {version} -> {target}, project {t.project}. Nothing was sent.")
        for k, w in (("create", ("create",)), ("update", ("update",)), ("already there, only link", ("link",)), ("unchanged", ("unchanged",)), ("changed there (conflict)", ("conflict",)), ("deleted there", ("gone",))):
            if n(*w): print(f"  {k}: {len(n(*w))}" + ("" if w == ("unchanged",) else ": " + ", ".join(n(*w)[:40])))
        for w, c, x in plan:
            if w == "conflict": print(f"  CONFLICT {c['id']} ({t.link(x['ext'])}):\n    there: {plain(x['title'])} | {' / '.join(plain(' -> '.join(y for y in s if y)) for s in x['steps'])[:600]}\n    here:  {plain(c['title'])} | {' / '.join(plain(' -> '.join(y for y in s if y)) for s in c['steps'])[:600]}")
        if [i for i in removed if i in mine]: print(f"  removed in TestHive, a person closes them there: {', '.join(i for i in removed if i in mine)}")
        if n("conflict", "gone"): print("  conflicts and deleted cases are skipped; a person may choose TestHive's text (or a new case) with --overwrite <TC-ID>[,...]")
        print(f"  not carried over: {LOST[target]}\nPreview code: {code}"); return
    by = approved(o, code); done = {"create": 0, "update": 0, "link": 0}
    try:
        for w, c, x in plan:
            if w not in done: continue
            ext = t.create(c) if w == "create" else x["ext"]
            save_link({"ID": c["id"], "Target": target, "Project": t.project, "External ID": ext, "Link": t.link(ext), "Checksum": ":", "Version": version, "Status": "Sending"})  # known from the first moment: a stop never makes a second copy
            if w == "update": t.update(ext, c, x)
            back = t.get(ext)
            if not back or content(back) != content(c): raise Refused(f"{c['id']} ({ext}) was sent, but reads back differently ({len((back or {}).get('steps', []))} steps there, {len(c['steps'])} here): look at it there")
            save_link({"ID": c["id"], "Target": target, "Project": t.project, "External ID": ext, "Link": t.link(ext), "Checksum": f"{content(c)}:{fields(c)}", "Version": version, "Status": "Published"}); done[w] += 1
    except Refused as e:
        log(module, "publish", target, by, f"stopped after {sum(done.values())}: {str(e)[:300]}"); die(f"STOPPED after {sum(done.values())} cases: {e}\nWhat was sent is linked. Make a new preview before continuing.")
    left = n("conflict", "gone"); say = f"{done['create']} created, {done['update']} updated, {done['link']} linked, {len(n('unchanged'))} unchanged, {len(left)} skipped" + (f" ({', '.join(left)})" if left else "")
    log(module, "publish", target, by, say); print(f"PUBLISHED {module} {version} to {target} project {t.project}: {say}. Every sent case was read back and is the same.")


def export_cases(module, target, version, cases, o):
    if target == "azure" and not (o.get("area") and o.get("assigned-to")): die("An Azure file needs --area \"Project\\Area\" (it must exist) and --assigned-to <a user of the project>: ask the person")
    mine = {r["ID"]: r for r in links() if r["Target"] == target and (not project(target) or r["Project"] == project(target))}
    wait = [c["id"] for c in cases if mine.get(c["id"], {}).get("Status") == "Exported"]
    if wait and not o.get("again"): die(f"{len(wait)} cases are in an earlier file whose new IDs are not known yet ({', '.join(wait[:10])}): importing a second file would make copies. Ask for an export from the tool and run --link <file>; or --again when the first file was never imported")
    ext = lambda c: mine.get(c["id"], {}).get("External ID", ""); folder = o.get("folder") or module.capitalize(); groups = []
    for i, c in enumerate(cases, 1):
        s, p = c["steps"], NAME_PRIORITY.get(c["priority"], "Medium")
        if target == "azure": g = [[ext(c), "Test Case", c["title"], n, x[0], x[2], o["area"], o["assigned-to"], o.get("state") or "Design"] for n, x in enumerate(s, 1)]
        elif target == "xray": g = [[i, ext(c) if n == 0 else "", "Manual" if n == 0 else "", c["title"] if n == 0 else "", *x, *((p, " ".join(c["tags"]), folder) if n == 0 else ("", "", ""))] for n, x in enumerate(s)]
        elif target == "zephyr": g = [[c["title"] if n == 0 else "", c["pre"] if n == 0 else "", x[0], x[1], x[2], *((folder, ZEPHYR_PRIORITY.get(c["priority"], "Normal"), ",".join(c["tags"]), "") if n == 0 else ("",) * 4)] for n, x in enumerate(s)]
        else: g = [[i, ext(c), "Manual", c["title"], *x, p, " ".join(c["tags"]), folder, c["pre"], "; ".join(c["reqs"])] for x in s]
        groups.append(g)
    head = {"azure": ["ID", "Work Item Type", "Title", "Test Step", "Step Action", "Step Expected", "Area Path", "Assigned To", "State"],
            "xray": ["Issue Id", "Issue Key", "Test Type", "Summary", "Action", "Data", "Expected Result", "Priority", "Labels", "Test Repository Folder"],
            "zephyr": ["Name", "Precondition", "Step", "Test Data", "Expected Result", "Folder", "Priority", "Labels", "Coverage"],
            "csv": ["Issue Id", "Issue Key", "Test Type", "Summary", "Action", "Data", "Expected Result", "Priority", "Labels", "Test Repository Folder", "Precondition", "Requirements"]}[target]
    files = write_files(os.path.join(OUT, module, f"{target}-{version}"), head, groups, 1000 if target in ("xray", "csv") else 100000)
    if target != "csv":
        for c in cases:
            if not ext(c): save_link({"ID": c["id"], "Target": target, "Project": project(target), "Checksum": f"{content(c)}:{fields(c)}", "Version": version, "Status": "Exported"})
    log(module, "export", target, "", f"{len(cases)} cases")
    print(f"EXPORTED {module} {version} for {target}: {len(cases)} cases, {sum(len(g) for g in groups)} rows\n" + "\n".join(f"  {f} ({n} cases)" for f, n in files) + f"\n  not carried over: {'priority, tags, requirement links' if target == 'azure' else 'requirement links (they need Jira keys)' if target != 'csv' else 'nothing'}")
    if target != "csv": print(f"  after the import: ask for an export from the tool, then: publish-cases.sh {module} --to {target} --link <file>")


def link_cases(module, target, path, version, cases):
    got, mine = ids_in(path, module, "TC"), {r["ID"]: r for r in links() if r["Target"] == target}
    t = {"azure": lambda i: f"{setting('AZURE_ORG_URL').rstrip('/')}/{urllib.parse.quote(setting('AZURE_PROJECT'))}/_workitems/edit/{i}" if setting("AZURE_ORG_URL") else "", "xray": lambda i: f"{setting('JIRA_URL').rstrip('/')}/browse/{i}" if setting("JIRA_URL") else ""}.get(target, lambda i: "")
    for c in cases:
        if c["id"] in got:
            r = mine.get(c["id"], {})
            save_link({"ID": c["id"], "Target": target, "Project": r.get("Project") or project(target), "External ID": got[c["id"]], "Link": t(got[c["id"]]), "Checksum": r.get("Checksum") or ":", "Version": r.get("Version") or version, "Status": "Imported"})
    miss = [c["id"] for c in cases if c["id"] not in got and mine.get(c["id"], {}).get("Status") == "Exported"]
    print(f"LINKED {module}: {len([c for c in cases if c['id'] in got])} cases to their {target} IDs" + (f"\n  exported but not in the file: {', '.join(miss)}" if miss else ""))


# ---------- bugs ----------

def bug_content(b, module):
    """The bug as title, text (Jira) and HTML (Azure)."""
    steps = allure.numbered(b["Steps"]); ls = [steps[n] for n in sorted(steps)] or ([b["Steps"]] if b["Steps"] else [])
    top = [(k, v) for k, v in (("Environment", ", ".join(x for x in (b["Env"], f"version {b['Version']}" if b["Version"] else "", b["Target"]) if x)), ("Severity", b["Severity"]), ("Test data", b["Data"])) if v]
    end = [(k, v) for k, v in (("Expected", b["Expected"]), ("Actual", b["Actual"]), ("How often", b["Frequency"]), ("Test cases", b["Cases"])) if v]; e = lambda v: html.escape(v, quote=False)
    return {"id": b["ID"], "title": f"[{b['ID']}] {b['Title']}", "severity": b["Severity"], "tags": ["testhive", module.lower()],
            "text": "\n".join([f"{k}: {v}" for k, v in top] + (["", "Steps:"] + [f"{n}. {s}" for n, s in enumerate(ls, 1)] if ls else []) + [""] + [f"{k}: {v}" for k, v in end]),
            "html": "".join(f"<p>{k}: {e(v)}</p>" for k, v in top) + (f"<ol>{''.join(f'<li>{e(s)}</li>' for s in ls)}</ol>" if ls else "") + "".join(f"<p>{k}: {e(v)}</p>" for k, v in end)}


def evidence(b):
    p = b["Evidence"]
    if p.startswith("R-"): p = os.path.join(allure.RUNS, *p.split("/"))
    return p if p and os.path.isfile(p) else ""


BUG_USAGE = "Usage: send-bugs.sh <MODULE> --to azure|jira --preview | --send --preview <code> --approved-by <name> | --export | --link <file>   [--only BUG-<MODULE>-<NNN>,...]"


def cmd_bugs(a):
    import report  # the register's rules; here because report.py is not needed for cases
    if "--preview" in a and "--send" not in a: a = [x if x != "--preview" else "--show" for x in a]
    module, o = options(a, ("to", "preview", "approved-by", "link", "area", "priority", "type", "only"), ("show", "send", "export"))
    target = o.get("to")
    if target not in ("azure", "jira") or sum(bool(o.get(k)) for k in ("show", "send", "export", "link")) != 1: die(BUG_USAGE)
    rows = read_csv(report.BUG_FILE, report.BUG_COLS)
    def external(bid, v):
        for r in rows:
            if r["ID"] == bid: r["External"] = v
        write_csv(report.BUG_FILE, report.BUG_COLS, rows)
    if o.get("link"):
        got = ids_in(o["link"], module, "BUG"); known = {r["ID"] for r in rows if not r["External"]}
        base_ = f"{setting('AZURE_ORG_URL').rstrip('/')}/{urllib.parse.quote(setting('AZURE_PROJECT'))}/_workitems/edit/" if target == "azure" and setting("AZURE_ORG_URL") else f"{setting('JIRA_URL').rstrip('/')}/browse/" if target == "jira" and setting("JIRA_URL") else ""
        for i, x in got.items():
            if i in known: external(i, base_ + x)
        print(f"LINKED {module}: {len([i for i in got if i in known])} bugs"); return
    want = refs(o.get("only", "").replace(",", ";")); mine = [b for b in rows if b["Module"].upper() == module and (not want or b["ID"] in want)]
    gone = [i for i in want if i not in {b["ID"] for b in mine}]
    if gone: die(f"Not in the bug register of {module}: {', '.join(gone)}")
    bad = report.bug_problems(module)
    if bad: die("The bug register has problems, fix them first:\n- " + "\n- ".join(bad))
    linked = [b for b in mine if b["External"]]; todo = [b for b in mine if b["Status"] == "Open" and not b["External"]]
    leak = [b["ID"] for b in todo if any(v in " ".join(b.values()) for v in api_evidence.KNOWN)]
    if leak: die(f"A password or token of .env is in the text of {', '.join(leak)}: take it out first")
    look = [b["ID"] for b in todo if api_evidence.PAIR.search(" ".join(b.values()))]
    if o.get("export"):
        if not todo: die("No open bug without a link: nothing to export")
        if target == "azure" and not o.get("area"): die("An Azure file needs --area \"Project\\Area\" (it must exist): ask the person")
        cs = [bug_content(b, module) for b in todo]; pr = o.get("priority")
        if target == "azure": head = ["Work Item Type", "Title", "Repro Steps", "Severity"] + (["Priority"] if pr else []) + ["Area Path", "Tags"]; groups = [[["Bug", c["title"], c["html"], AZURE_SEVERITY[c["severity"]]] + ([pr] if pr else []) + [o["area"], "; ".join(c["tags"])]] for c in cs]
        else: head = ["Summary", "Issue Type", "Description"] + (["Priority"] if pr else []) + ["Environment", "Labels", "Labels"]; groups = [[[c["title"], o.get("type") or "Bug", c["text"]] + ([pr] if pr else []) + [b["Env"]] + c["tags"]] for b, c in zip(todo, cs)]
        files = write_files(os.path.join("reports", "export", f"{module}-bugs-{target}"), head, groups, 1000 if target == "azure" else 250); log(module, "export bugs", target, "", f"{len(cs)} bugs")
        print(f"EXPORTED {len(cs)} open bugs of {module} for {target}\n" + "\n".join(f"  {f} ({n} bugs)" for f, n in files) + "\n  attach by hand: " + (", ".join(b["Evidence"] for b in todo if b["Evidence"]) or "nothing"))
        if look: print(f"  check for passwords and personal data before the import: {', '.join(look)}")
        print(f"  after the import: send-bugs.sh {module} --to {target} --link <export from the tool>"); return
    need(target); t = {"azure": Azure, "jira": Jira}[target](o); there = t.found(module, "Bug", "BUG")
    plan = [("link" if b["ID"] in there else "create", bug_content(b, module), there.get(b["ID"])) for b in todo]; code = code_of(module, target, plan)
    if o.get("show"):
        print(f"PREVIEW {len(plan)} open bugs of {module} -> {target}, project {t.project}. Nothing was sent.")
        for (w, c, x), b in zip(plan, todo): print(f"  {'already there as ' + x['ext'] + ', only link' if x else 'create'}: {c['title']} ({c['severity']}; evidence: {evidence(b) or 'none'})")
        if linked: print(f"  already linked: {', '.join(b['ID'] for b in linked)}")
        if look: print(f"  LOOK FIRST: something like a password or token in {', '.join(look)}")
        print("  not carried over: " + ("the case and requirement IDs are in the text" if target == "azure" else "the severity is in the text (Jira has no severity field by default)") + f"\n  Screenshots are attached: check them for personal data.\nPreview code: {code}"); return
    by = approved(o, code); n = 0; ext_of = {r["ID"]: r["External ID"] for r in links() if r["Project"] == t.project and r["External ID"] and r["Target"] in (("azure",) if target == "azure" else ("xray",))}
    try:
        for (w, c, x), b in zip(plan, todo):
            ext = x["ext"] if x else t.bug(c, [ext_of[i] for i in refs(b["Cases"]) if i in ext_of]); external(b["ID"], t.link(ext)); n += 1
            f = evidence(b)
            if f and not x:
                if os.path.getsize(f) > MAX_ATTACH: print(f"  warning: {f} is too large to attach to {ext}: attach it by hand"); continue
                with open(f, "rb") as h: raw = h.read()
                try: t.attach(ext, re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(f)), raw)
                except Refused as e: print(f"  warning: the evidence of {b['ID']} was not attached to {ext}: {e}")
    except Refused as e: log(module, "send bugs", target, by, f"stopped after {n}: {str(e)[:300]}"); die(f"STOPPED after {n} bugs: {e}\nWhat was sent is linked. Make a new preview before continuing.")
    log(module, "send bugs", target, by, f"{n} bugs"); print(f"SENT {n} bugs of {module} to {target} project {t.project}:\n" + "\n".join(f"  {b['ID']}: {next(r['External'] for r in rows if r['ID'] == b['ID'])}" for b in todo))


if __name__ == "__main__":
    try: {"cases": cmd_cases, "bugs": cmd_bugs}[sys.argv[1]](sys.argv[2:])
    except Refused as e: die(f"STOPPED, nothing was sent: {e}")
