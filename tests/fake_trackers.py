"""Pretend Azure DevOps, Jira, Xray and Zephyr servers for the tests: they keep what is sent in memory, one address for all.
They answer the calls publish.py makes in the shape the tools' documentation gives; they do not prove the real tools accept them."""
import json, re, threading, http.server, urllib.parse


class Trackers:
    def __init__(self):
        self.items, self.files, self.calls, self.fail_after = {}, [], [], None
        me = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def do(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)); u = urllib.parse.urlsplit(self.path); q = dict(urllib.parse.parse_qsl(u.query))
                try: body = json.loads(raw)
                except ValueError: body = raw
                me.calls.append((self.command, urllib.parse.unquote(u.path), body))
                code, r = me.answer(self.command, urllib.parse.unquote(u.path), q, body, self.headers)
                b = json.dumps(r).encode(); self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            do_GET = do_POST = do_PUT = do_PATCH = do

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self): self.srv.shutdown(); self.srv.server_close()

    def writes(self): return [c for c in self.calls if c[0] in ("PUT", "PATCH") or (c[0] == "POST" and not re.search(r"wiql|authenticate|graphql", c[1])) or (c[1].endswith("graphql") and "mutation" in c[2]["query"])]

    def new(self, v):
        if self.fail_after is not None and len(self.items) >= self.fail_after: return None
        n = str(len(self.items) + 101); self.items[n] = dict(v, rev=1); return n

    def answer(self, method, path, q, body, head):
        if not (head.get("Authorization") or path.endswith("authenticate")): return 401, {}
        # Azure DevOps
        if path.endswith("/wit/wiql"):
            kind, mark = re.search(r"WorkItemType\] = '([^']+)'", body["query"])[1], re.search(r"CONTAINS '([^']+)'", body["query"])[1]
            return 200, {"workItems": [{"id": int(i)} for i, x in self.items.items() if x.get("type") == kind and mark in x["fields"]["System.Title"]]}
        if path.endswith("/wit/workitems") and method == "GET": return 200, {"value": [{"id": int(i), "rev": self.items[i]["rev"], "fields": self.items[i]["fields"]} if i in self.items else None for i in q["ids"].split(",")]}
        m = re.search(r"/wit/workitems/(\$[\w ]+|\d+)$", path)
        if m:
            f = {o["path"][8:]: o["value"] for o in body if o["path"].startswith("/fields/")}; rel = [o["value"] for o in body if o["path"] == "/relations/-"]
            if m[1][0] == "$": n = self.new({"type": m[1][1:], "fields": f, "relations": rel}); return (200, {"id": int(n)}) if n else (400, {"message": "the server is full"})
            x = self.items[m[1]]
            if any(o["op"] == "test" and o["value"] != x["rev"] for o in body): return 409, {"message": "changed"}
            x["fields"].update(f); x["relations"] += rel; x["rev"] += 1; return 200, {"id": int(m[1])}
        if path.endswith("/wit/attachments"): self.files.append((q["fileName"], body)); return 201, {"url": "att"}
        if "/testplan/" in path: self.files.append((path, body)); return 200, {}
        # Jira
        if path == "/rest/api/3/search/jql":
            kind, labels = re.search(r'issuetype = "([^"]+)"', q["jql"])[1], set(re.findall(r'labels = "?([\w-]+)', q["jql"]))
            return 200, {"issues": [{"key": f"SHOP-{i}", "fields": {"summary": x["summary"]}} for i, x in self.items.items() if x.get("kind") == kind and labels <= set(x["labels"])], "isLast": True}
        if path == "/rest/api/2/issue": f = body["fields"]; return 201, {"key": "SHOP-" + self.new({"kind": f["issuetype"]["name"], "summary": f["summary"], "labels": f["labels"], "description": f["description"]})}
        if path == "/rest/api/2/issueLink": self.files.append(("link", body)); return 201, {}
        if path.endswith("/attachments"): self.files.append((path, body)); return 200, [] if head.get("X-Atlassian-Token") else 403
        if path.startswith("/rest/api/2/issue/") and method == "PUT": self.items[path.rsplit("-", 1)[1]].update(summary=body["fields"]["summary"]); return 204, None
        # Xray
        if path == "/api/v2/authenticate": return 200, "xray-token"
        if path == "/api/v2/graphql":
            t, v = body["query"], body["variables"]
            if "createTest" in t: f = v["jira"]["fields"]; n = self.new({"kind": "Test", "summary": f["summary"], "labels": f["labels"], "steps": v["steps"]}); return 200, {"data": {"createTest": {"test": {"issueId": n, "jira": {"key": f"SHOP-{n}"}}, "warnings": []}}}
            if "removeAllTestSteps" in t: self.items[v["id"]]["steps"] = []; return 200, {"data": {"removeAllTestSteps": "ok"}}
            if "addTestStep" in t: self.items[v["id"]]["steps"].append(v["step"]); return 200, {"data": {"addTestStep": {"id": "x"}}}
            k = re.search(r'key = "SHOP-(\d+)"', v["jql"]); got = [(i, x) for i, x in self.items.items() if x.get("kind") == "Test" and (not k or i == k[1])]
            return 200, {"data": {"getTests": {"total": len(got), "results": [{"issueId": i, "steps": x["steps"], "jira": {"key": f"SHOP-{i}", "summary": x["summary"]}} for i, x in got][v["start"]:]}}}
        # Zephyr
        if path == "/v2/testcases": 
            if method == "POST": return 201, {"key": "SHOP-T" + self.new(dict(body, kind="zephyr", steps=[]))}
            got = [dict({k: v for k, v in x.items() if k not in ("steps", "kind", "rev")}, id=int(i), key=f"SHOP-T{i}", project={"id": 1}, priority={"id": 2}, status={"id": 3}) for i, x in self.items.items()]; n = int(q["startAt"])
            return 200, {"values": got[n:n + 2], "total": len(got), "isLast": n + 2 >= len(got)}  # small pages: paging is tested
        m = re.match(r"/v2/testcases/SHOP-T(\d+)(/teststeps)?$", path)
        if m:
            x = self.items.get(m[1])
            if not x: return 404, {}
            if m[2] and method == "POST": x["steps"] = (x["steps"] if body["mode"] == "APPEND" else []) + body["items"]; return 201, {}
            if m[2]: n = int(q["startAt"]); return 200, {"values": x["steps"][n:n + 2], "total": len(x["steps"]), "isLast": n + 2 >= len(x["steps"])}
            if method == "PUT": x.update({k: body[k] for k in ("name", "precondition", "labels")}); return 200, {}
            return 200, dict({k: v for k, v in x.items() if k not in ("steps", "kind", "rev")}, id=int(m[1]), key=f"SHOP-T{m[1]}", project={"id": 1}, priority={"id": 2}, status={"id": 3})
        return 400, {"message": f"the pretend server does not know {method} {path}"}
