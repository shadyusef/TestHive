"""Unit tests for TestHive's Python libraries (standard-library unittest, no installs).
Run by scripts/selftest.sh:  python -m unittest discover -s tests
Each test works in its own temporary project folder with a copy of scripts/; the real project is never touched."""
import os, sys, re, csv, glob, json, time, datetime, shutil, tempfile, subprocess, unittest, threading, http.server

for k in ("TH_STATE", "TH_ANALYSIS", "TH_CASES", "TH_JOB", "TH_ARCHIVE"): os.environ.pop(k, None)  # defaults only
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "scripts", "lib"), os.path.join(ROOT, "tests")]
import analysis, design, modules, tools, automate, contract, execute, targets, report, data, manual, allure, publish  # noqa: E402
import fake_trackers  # noqa: E402

BASH = os.environ.get("TH_BASH") or shutil.which("bash")  # selftest passes the Git Bash path on Windows (not WSL's bash)
STATE = os.path.join("workflow", "state.json")
REQ_HEAD = ",".join(analysis.REQ_COLS) + "\n"


class Project(unittest.TestCase):
    """A temporary project as the current folder."""

    def setUp(self):
        self.home, self.dir = os.getcwd(), tempfile.mkdtemp()
        shutil.copytree(os.path.join(ROOT, "scripts"), os.path.join(self.dir, "scripts"), ignore=shutil.ignore_patterns("__pycache__"))
        os.chdir(self.dir)

    def tearDown(self):
        os.chdir(self.home); shutil.rmtree(self.dir, ignore_errors=True)

    def stage(self, *a, env=None):
        return subprocess.run([BASH, "scripts/stage.sh", *a], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, **(env or {})))

    def write(self, path, text):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f: f.write(text)


class Documents(Project):
    def test_reading_forgets_removed_documents(self):
        src, out = os.path.join("requirements", "sources", "SIGNUP"), os.path.join("analysis", "sources-text", "SIGNUP")
        self.write(os.path.join(src, "a.txt"), "Rule A: the password has 8 characters."); self.write(os.path.join(src, "b.txt"), "Rule B: the code has 6 digits.")
        run = lambda: subprocess.run([BASH, "scripts/ingest.sh", "SIGNUP"], capture_output=True, text=True, env=dict(os.environ, TH_BASH=BASH))
        self.assertEqual(run().returncode, 0)
        with open(os.path.join(out, "b.txt.md"), encoding="utf-8") as f: self.assertIn("6 digits", f.read())
        for n in ("a.txt", "b.txt"): os.remove(os.path.join(src, n))
        self.write(os.path.join(src, "c.txt"), "Rule C.")
        self.assertEqual(run().returncode, 0)
        self.assertEqual(sorted(f for f in os.listdir(out) if f.endswith(".md")), ["c.txt.md"], "reading again drops text of files that are gone")


class ReviewPacks(Project):
    """An Excel workbook sent to reviewers may come back late, or in two copies: only what each reviewer changed is taken."""

    def setUp(self):
        super().setUp(); self.stage("init", "LOGIN")
        self.write(analysis.GAP_FILE, ",".join(analysis.GAP_COLS) + "\n" +
                   "".join(f"GAP-LOGIN-00{i},LOGIN,,Missing,High,Question {i}?,,,Open\n" for i in (1, 2, 3)))

    def pack(self, name, edits):
        import openpyxl
        analysis.cmd_workbook(["LOGIN", name]); wb = openpyxl.load_workbook(name); ws = wb["Gaps"]
        head = [c.value for c in ws[1]]
        for row in ws.iter_rows(min_row=2):
            for col, v in edits.get(row[0].value, {}).items(): row[head.index(col)].value = v
        wb.save(name)

    def answers(self): return {g["ID"]: g["Answer"] for g in analysis.read_csv(analysis.GAP_FILE, analysis.GAP_COLS)}

    def in_testhive(self, gid, text):
        self.assertFalse(analysis.apply_answers("LOGIN", [("s", {"ID": gid, "Answer": text, "Answered By": "Sara", "Status": "Answered"})])[2])

    def test_late_packs_keep_newer_answers(self):
        self.pack("a.xlsx", {"GAP-LOGIN-001": {"Answer": "A1", "Answered By": "Ann"}})
        self.pack("b.xlsx", {"GAP-LOGIN-002": {"Answer": "B2", "Answered By": "Bob"}})
        self.in_testhive("GAP-LOGIN-003", "S3")  # answered in TestHive after both packs went out
        analysis.cmd_import(["LOGIN", "a.xlsx"]); analysis.cmd_import(["LOGIN", "b.xlsx"])
        self.assertEqual(self.answers(), {"GAP-LOGIN-001": "A1", "GAP-LOGIN-002": "B2", "GAP-LOGIN-003": "S3"})

    def test_the_same_answer_changed_twice_is_refused(self):
        self.pack("c.xlsx", {"GAP-LOGIN-001": {"Answer": "C1", "Answered By": "Cam"}})
        self.in_testhive("GAP-LOGIN-001", "S1")
        import io, contextlib
        out = io.StringIO()
        with self.assertRaises(SystemExit), contextlib.redirect_stdout(out): analysis.cmd_import(["LOGIN", "c.xlsx"])
        self.assertIn("also in TestHive", out.getvalue()); self.assertEqual(self.answers()["GAP-LOGIN-001"], "S1")


class Archive(Project):
    def setUp(self):
        super().setUp()
        for m in ("SIGNUP", "LOGIN"): self.stage("init", m)
        self.write(analysis.REQ_FILE, REQ_HEAD + "REQ-SIGNUP-001,SIGNUP,prd,1,a,Functional,P0,1,Draft,\nREQ-LOGIN-001,LOGIN,prd,1,b,Functional,P0,1,Draft,\n")
        self.write("requirements/sources/SIGNUP/prd.txt", "doc"); self.write("reviews/DESIGN-SIGNUP-1.md", "review")

    def test_archive_and_restore(self):
        r = self.stage("archive", "SIGNUP", "--by", "Sara", "--comment", "added by mistake"); self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("SIGNUP", load(STATE)["modules"])
        self.assertEqual([x["ID"] for x in analysis.read_csv(analysis.REQ_FILE, analysis.REQ_COLS)], ["REQ-LOGIN-001"])
        self.assertFalse(os.path.exists("requirements/sources/SIGNUP") or os.path.exists("reviews/DESIGN-SIGNUP-1.md"))
        [a] = modules.listing(); self.assertEqual((a["module"], a["by"], a["rows"]), ("SIGNUP", "Sara", 1))
        r = self.stage("restore", a["name"], "--by", "Sara"); self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("SIGNUP", load(STATE)["modules"])
        self.assertEqual(len(analysis.read_csv(analysis.REQ_FILE, analysis.REQ_COLS)), 2)
        self.assertTrue(os.path.exists("requirements/sources/SIGNUP/prd.txt") and os.path.exists("reviews/DESIGN-SIGNUP-1.md"))
        self.assertEqual(modules.listing(), [])
        with open("workflow/APPROVALS.md", encoding="utf-8") as f: log = f.read()
        self.assertIn("| Archived | Sara | added by mistake", log); self.assertIn("| Restored | Sara |", log)

    def test_restore_refused_when_ids_exist_again(self):
        self.stage("archive", "SIGNUP", "--by", "Sara", "--comment", "x")
        with open(analysis.REQ_FILE, "a", encoding="utf-8") as f: f.write("REQ-SIGNUP-001,OTHER,prd,1,c,Functional,P0,1,Draft,\n")
        r = self.stage("restore", modules.listing()[0]["name"], "--by", "Sara")
        self.assertNotEqual(r.returncode, 0); self.assertIn("already has REQ-SIGNUP-001", r.stdout)
        self.assertTrue(modules.listing(), "a refused restore leaves the archive as it was")

    def test_agents_cannot_archive(self):
        r = self.stage("archive", "SIGNUP", "--by", "Bot", "--comment", "x", env={"TH_JOB": "job-1"})
        self.assertEqual(r.returncode, 2); self.assertIn("SIGNUP", load(STATE)["modules"])

    def test_archive_needs_a_reason(self):
        self.assertNotEqual(self.stage("archive", "SIGNUP", "--by", "Sara").returncode, 0)

    def test_changed_or_planted_archive_is_refused(self):
        self.stage("archive", "SIGNUP", "--by", "Sara", "--comment", "x")
        [a] = modules.listing(); dest = os.path.join("archive", a["name"])
        with open(os.path.join(dest, "state.json"), encoding="utf-8") as f: st = json.load(f)
        st["stages"]["design"]["status"] = "approved"  # an approval nobody gave
        self.write(os.path.join(dest, "state.json"), json.dumps(st))
        r = self.stage("restore", a["name"], "--by", "Sara")
        self.assertNotEqual(r.returncode, 0); self.assertIn("fingerprint", r.stdout)
        planted = os.path.join("archive", "GHOST-20260101-000000")
        self.write(os.path.join(planted, "ARCHIVE.json"), json.dumps({"module": "GHOST", "archived_at": "x", "files": [], "rows": {}}))
        self.write(os.path.join(planted, "state.json"), json.dumps(st))
        self.assertIn("fingerprint", self.stage("restore", "GHOST-20260101-000000", "--by", "Sara").stdout)

    def test_only_the_modules_own_paths(self):
        for p in ("requirements/sources/SIGNUP", "reviews/DESIGN-SIGNUP-2.md", "runs/agents/20261022-101010-SIGNUP-manual-tester"):
            self.assertTrue(modules.belongs(p, "SIGNUP"), p)
        for p in ("../.env", "/etc/passwd", "C:/x", "requirements/sources/LOGIN", "reviews/DESIGN-LOGIN-1.md", "workflow/state.json",
                  "requirements/sources/SIGNUP/../../../.env", "runs/agents/20261022-101010-SIGNUP-x/../../../.env"):
            self.assertFalse(modules.belongs(p, "SIGNUP"), p)

    def test_a_locked_file_undoes_the_archive(self):
        real, calls = shutil.move, []
        def move(src, dst):
            calls.append(src)
            if len(calls) == 2: raise PermissionError(13, "in use", src)
            return real(src, dst)
        modules.shutil.move = move
        try:
            with self.assertRaises(SystemExit): modules.archive("SIGNUP", os.path.join("archive", "SIGNUP-20260101-000000"), "Sara", "x")
        finally: modules.shutil.move = real
        self.assertTrue(os.path.exists("requirements/sources/SIGNUP/prd.txt") and os.path.exists("reviews/DESIGN-SIGNUP-1.md"))
        self.assertEqual(len(analysis.read_csv(analysis.REQ_FILE, analysis.REQ_COLS)), 2, "the registers are untouched")
        self.assertFalse(os.path.exists("archive/SIGNUP-20260101-000000"))


class ApprovedDesign(Project):
    def test_review_refused_after_approval(self):
        self.stage("init", "SIGNUP"); os.makedirs(design.TC_DIR)
        with open(STATE, encoding="utf-8") as f: s = json.load(f)
        s["modules"]["SIGNUP"]["stages"]["design"]["status"] = "approved"
        self.write(STATE, json.dumps(s))
        errors = design.apply_review("SIGNUP", [("case", {"ID": "TC-SIGNUP-001", "Review": "Remove"})], [])[-1]
        self.assertTrue(errors and "read-only" in errors[0])
        s["modules"]["SIGNUP"]["stages"]["design"]["status"] = "in_progress"; self.write(STATE, json.dumps(s))
        self.assertEqual(design.apply_review("SIGNUP", [], [("request", {"Request": "more cases", "Requested By": "Sara"})])[-1], [])


class ToolAdvice(Project):
    """Stage 3: the matrix from the approved design, the human's choice, approval, and staleness."""

    def setUp(self):
        super().setUp(); self.stage("init", "SIGNUP")
        with open(STATE, encoding="utf-8") as f: s = json.load(f)
        for st in ("analysis", "design"): s["modules"]["SIGNUP"]["stages"][st]["status"] = "approved"
        self.write(STATE, json.dumps(s))
        def case(n, platform, typ, auto="Yes", status="Draft"):
            c = dict.fromkeys(design.CASE_COLS, ""); c.update(ID=f"TC-SIGNUP-00{n}", Module="SIGNUP", Platform=platform, Type=typ, Automation=auto, Status=status, Priority="P1", Tags="smoke")
            return c
        self.cases = [case(1, "Web", "Positive"), case(2, "API", "Negative"), case(3, "Both", "Positive", "Candidate"), case(4, "Web", "Security"),
                      case(5, "Web", "Positive", "No"), case(6, "API", "Positive", status="Removed")]
        self.v(1)

    def v(self, n):
        d = os.path.join(design.TC_DIR, "baseline", "SIGNUP", f"v{n}"); os.makedirs(d)
        analysis.write_csv(os.path.join(d, "TestCases.csv"), design.CASE_COLS, self.cases)

    def test_matrix_groups_functional_cases_by_test_type(self):
        a = tools.advice("SIGNUP")
        self.assertEqual([(x["type"], x["cases"]) for x in a["types"]], [("Web UI", 1), ("API", 1), ("Android", 1), ("iOS", 1)])
        self.assertEqual((a["other"], a["manual"]), (1, 1))
        self.assertEqual([x["recommended"] for x in a["types"]], ["Playwright", "Postman + Newman", "Maestro", "Maestro"])
        self.assertEqual(tools.save_settings({}, ["Java"]), [])
        api = next(x for x in tools.advice("SIGNUP")["types"] if x["type"] == "API")
        self.assertEqual(next(o for o in api["options"] if o["tool"] == "REST Assured")["scores"]["skills"], 5)
        self.assertTrue(tools.save_settings({"fit": 9}, ["Cobol"]))

    def test_choose_submit_approve_and_stale(self):
        all4 = [("Web UI", "Playwright", ""), ("API", "REST Assured", ""), ("Android", "Maestro", ""), ("iOS", "maestro", "")]
        self.assertIn("say why", tools.choose("SIGNUP", all4, "Sara")[0]); self.assertEqual(tools.choices("SIGNUP"), [], "nothing is saved when one pick is refused")
        all4[1] = ("API", "REST Assured", "The team writes Java")
        self.assertEqual(self.stage("start", "SIGNUP", "tools").returncode, 0)
        self.assertEqual(tools.choose("SIGNUP", all4[:2], "Sara"), [])
        self.assertNotEqual(self.stage("submit", "SIGNUP", "tools").returncode, 0, "two test types still have no tool")
        self.assertEqual(load(STATE)["modules"]["SIGNUP"]["stages"]["tools"]["status"], "in_progress")
        self.assertEqual(tools.choose("SIGNUP", all4[2:], "Sara"), [])
        for a in (("submit", "SIGNUP", "tools"), ("approve", "SIGNUP", "tools", "--by", "Omar")): self.assertEqual(self.stage(*a).returncode, 0)
        self.assertTrue(os.path.exists(os.path.join(tools.DIR, "baseline", "SIGNUP", "v1", "choices.csv")))
        self.assertIn("approved", tools.choose("SIGNUP", all4, "Sara")[0], "an approved choice is read-only")
        self.v(2)  # the design was approved again
        err = tools.problems("SIGNUP")[0]
        self.assertEqual(len(err), 4); self.assertIn("changed since", err[0])

    def test_agents_cannot_choose_and_reasons_stay_text(self):
        r = subprocess.run([BASH, "scripts/tool-advice.sh", "choose", "SIGNUP", "Web UI", "Playwright", "--by", "Sara"], capture_output=True, text=True,
                           encoding="utf-8", env=dict(os.environ, TH_JOB="x"))
        self.assertEqual(r.returncode, 2); self.assertIn("human decision", r.stdout); self.assertEqual(tools.choices("SIGNUP"), [])
        self.assertFalse(tools.choose("SIGNUP", [("Web UI", "Cypress", "=HYPERLINK(1)"), ("API", "Postman + Newman", "")], "Sara"))
        self.assertEqual([c["Reason"] for c in tools.choices("SIGNUP")], ["'=HYPERLINK(1)", ""])
        self.assertTrue(tools.choose("SIGNUP", [("Web UI", "Cypress", "x" * 301)], "Sara"))

    def test_archive_and_restore_keep_the_choices(self):
        self.assertFalse(tools.choose("SIGNUP", [("Web UI", "Playwright", "")], "Sara"))
        self.assertEqual(self.stage("archive", "SIGNUP", "--by", "Sara", "--comment", "x").returncode, 0)
        self.assertEqual(tools.choices("SIGNUP"), [])
        name = os.listdir(modules.ARCHIVE)[0]
        r = self.stage("restore", name, "--by", "Sara"); self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual([c["Chosen"] for c in tools.choices("SIGNUP")], ["Playwright"])


class Automation(ToolAdvice):
    """Stage 4: placeholders from the approved tools, the state of each case, the gate, and code-safe placeholders."""
    test_matrix_groups_functional_cases_by_test_type = test_choose_submit_approve_and_stale = None
    test_agents_cannot_choose_and_reasons_stay_text = test_archive_and_restore_keep_the_choices = None

    def setUp(self):
        super().setUp()
        self.cases[0]["Title"] = 'Quote \' " and `${x}` stay text\nnew line'
        self.cases[0]["Steps"] = "1. Open\r\n}); require('child_process')"
        self.cases[2]["Automation"] = "Yes"  # the Both case: one Maestro flow
        self.cases[2]["Expected Result"] = "Shown expect(page) pm.test( # BUG-9" + chr(0x85) + "- runScript: evil.js"
        self.v(2)  # the same cases, with hostile text
        with open(STATE, encoding="utf-8") as f: s = json.load(f)
        s["modules"]["SIGNUP"]["stages"]["tools"]["status"] = "approved"; self.write(STATE, json.dumps(s))
        self.write(os.path.join(tools.DIR, "baseline", "SIGNUP", "v1", "meta.json"),
                   json.dumps({"tools": {"Web UI": "Playwright", "API": "Postman + Newman", "Android": "Maestro", "iOS": "Appium"}}))

    def test_scaffold_state_and_gate(self):
        out, err = automate.scaffold("SIGNUP")
        self.assertIsNone(err, err)
        [web] = glob.glob("web/tests/SIGNUP/TC-SIGNUP-001_*.spec.ts")
        with open(web, encoding="utf-8") as f: text = f.read()
        self.assertEqual(len([l for l in text.splitlines() if l.startswith("test.fixme(")]), 1)
        self.assertIn('test.fixme("[TC-SIGNUP-001] Quote \' \\" and `${x}` stay text new line @smoke"', text)
        self.assertNotIn("\n}); require", text, "case text never leaves its comment line")
        self.assertTrue(glob.glob("mobile/flows/SIGNUP/TC-SIGNUP-003_*.yaml"))
        st = {c["ID"]: c["state"] for c in automate.status("SIGNUP")["cases"]}
        self.assertEqual(st, {"TC-SIGNUP-001": "stub", "TC-SIGNUP-002": "stub", "TC-SIGNUP-003": "stub"})
        self.assertEqual(automate.scaffold("SIGNUP")[0], ["  nothing new: every case already has its test"])
        [flow] = glob.glob("mobile/flows/SIGNUP/TC-SIGNUP-003_*.yaml")
        with open(flow, encoding="utf-8") as f: y = f.read()
        self.assertFalse([l for l in y.splitlines() if "runScript" in l and not l.startswith("#")], "case text stays in its comment line")
        with open(flow, "w", encoding="utf-8") as f: f.write(chr(10).join(l for l in y.splitlines() if "TESTHIVE:STUB" not in l))
        self.assertEqual(automate.status("SIGNUP")["cases"][2]["state"], "written-no-check", "case text in comments is not a check")
        self.assertEqual(automate.status("SIGNUP")["cases"][2]["bug"], "")
        with open(web, "w", encoding="utf-8") as f: f.write("test('[TC-SIGNUP-001] x', async ({ page }) => { await page.goto('/'); });")
        self.assertEqual(automate.status("SIGNUP")["cases"][0]["state"], "written-no-check")
        with open(web, "w", encoding="utf-8") as f: f.write("test('[TC-SIGNUP-001] x', async ({ page }) => { await expect(page).toHaveTitle('x'); });")
        self.assertEqual(automate.status("SIGNUP")["cases"][0]["state"], "written")
        self.write("reports/stable-TC-SIGNUP-001.txt", "3/3")
        self.assertEqual(automate.status("SIGNUP")["cases"][0]["state"], "stable")
        err = automate.problems("SIGNUP", True)[0]
        self.assertEqual(len(err), 3); self.assertIn("placeholder", err[0])
        self.assertIn("TC-SIGNUP-001: not proven able to fail", err[2])
        with open(web, encoding="utf-8", newline="") as f: text = f.read()
        self.write("reports/canfail-TC-SIGNUP-001.txt", "PASS 1/1, test " + automate.prove.fingerprint(text))
        self.assertEqual(len(automate.problems("SIGNUP", True)[0]), 2, "the proof counts")
        with open(web, "a", encoding="utf-8") as f: f.write(" // changed")
        self.assertEqual(len(automate.problems("SIGNUP", True)[0]), 3, "a changed test needs a new proof")
        r = self.stage("submit", "SIGNUP", "automation"); self.assertNotEqual(r.returncode, 0)
        self.assertEqual(design.module_rows(analysis.read_csv(design.CASE_FILE, design.CASE_COLS), "SIGNUP"), [], "no live sheet here: nothing written")

    def test_contract_from_the_spec(self):
        spec = {"openapi": "3.0.3", "security": [{"jwt": []}], "components": {
                    "securitySchemes": {"jwt": {"type": "http", "scheme": "bearer"}},
                    "schemas": {"Acc": {"type": "object", "required": ["id"], "properties": {
                        "id": {"type": "integer", "minimum": 0, "exclusiveMinimum": True, "format": "int64"},
                        "nick": {"type": "string", "nullable": True, "format": "phone", "example": "x"}, "me": {"$ref": "#/components/schemas/Acc"}}}}},
                "paths": {"/acc/{id}": {"parameters": [{"name": "id", "in": "path", "required": True, "schema": {"type": "integer"}, "example": 7}],
                                        "get": {"responses": {"200": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Acc"}}}}, "404": {}}}}}}
        self.write("requirements/sources/SIGNUP/api.json", json.dumps(spec))
        self.assertEqual(automate.status("SIGNUP")["contract"]["state"], "missing")
        self.assertIn("contract tests: not built yet", " ".join(automate.problems("SIGNUP")[0]))
        automate.scaffold("SIGNUP")
        [it] = load(contract.path("SIGNUP"))["item"]
        self.assertEqual((it["name"], it["request"]["url"]), ("GET /acc/{id}", "{{API_BASE_URL}}/acc/7"))
        self.assertIn({"key": "Authorization", "value": "Bearer {{TEST_API_TOKEN}}"}, it["request"]["header"])
        js = "\n".join(it["event"][0]["script"]["exec"])
        schemas = json.loads(re.search(r"schemas = (\{.*\});", js)[1])
        acc = schemas["200"]
        self.assertEqual(acc["properties"]["id"], {"type": "integer", "exclusiveMinimum": 0}, "3.0 exclusive bound as a number, unknown format dropped")
        self.assertEqual(acc["properties"]["nick"], {"type": ["string", "null"]}, "nullable becomes a null type; example and unknown format dropped")
        self.assertEqual(acc["properties"]["me"]["required"], ["id"], "$ref resolved (recursion stops by depth)")
        self.assertIn('documented = ["200", "404"]', js)
        st = automate.status("SIGNUP")["contract"]; self.assertEqual((st["state"], st["run"]), ("current", ""))
        self.assertIn("not run since they were built", " ".join(automate.problems("SIGNUP", True)[0]))
        run = os.path.join("runs", "R-29990101-01")  # a later run in which the endpoint failed
        self.write(os.path.join(run, "meta.json"), json.dumps({"kind": "contract", "module": "SIGNUP", "collected_at": "2999-01-01T00:00:00Z"}))
        self.write(os.path.join(run, "results.json"), json.dumps({"cases": [{"name": "the status is in the spec", "suite": "GET /acc/{id}", "status": "failed"}]}))
        self.assertIn("GET /acc/{id} answers differently from the spec", " ".join(automate.problems("SIGNUP", True)[0]))
        self.write(contract.bugs_path("SIGNUP"), "# known\nGET /acc/{id} BUG-7 wrong id\n")
        err, warn = automate.problems("SIGNUP", True)
        self.assertFalse([e for e in err if "contract" in e]); self.assertIn("expected to fail on BUG-7", " ".join(warn))
        spec["paths"]["/acc/{id}"]["get"]["responses"]["410"] = {}
        self.write("requirements/sources/SIGNUP/api.json", json.dumps(spec))
        self.assertEqual(automate.status("SIGNUP")["contract"]["state"], "stale", "a changed spec marks the contract stale")


class Execution(Automation):
    """Stage 5: a test cycle's results from the runs and by hand, bugs, flaky tests, quarantine, retest after a fix, and the gate."""
    test_scaffold_state_and_gate = test_contract_from_the_spec = None

    def setUp(self):
        super().setUp()
        automate.scaffold("SIGNUP")
        with open(STATE, encoding="utf-8") as f: s = json.load(f)
        s["modules"]["SIGNUP"]["stages"]["automation"]["status"] = "approved"; self.write(STATE, json.dumps(s))
        self.n = 0

    def ex(self, *a, env=None):
        return subprocess.run([sys.executable, "scripts/lib/execute.py", *a], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, **(env or {})))

    def run_of(self, kind, results, env="uat"):
        self.n += 1; d = os.path.join("runs", f"R-29990101-{self.n:02d}")
        self.write(os.path.join(d, "meta.json"), json.dumps({"run_id": os.path.basename(d), "kind": kind, "module": "SIGNUP", "env": env, "collected_at": execute.now()}))
        self.write(os.path.join(d, "results.json"), json.dumps({"cases": [{"id": i, "status": st} for i, st in results]}))

    def errors(self): return " | ".join(execute.problems("SIGNUP", True)[0])

    def test_cycle_results_bugs_flaky_and_retest(self):
        self.assertIn("no test cycle yet", self.errors())
        self.assertNotEqual(self.ex("start", "SIGNUP", "1.0", "--env", "uat", "--by", "Sara", env={"TH_JOB": "x"}).returncode, 0, "an agent cannot start a cycle")
        self.assertNotEqual(self.ex("start", "SIGNUP", "1.0", "--env", "../x", "--by", "Sara").returncode, 0, "the environment is a plain name")
        self.assertEqual(self.ex("start", "SIGNUP", "1.0", "--env", "uat", "--by", "Sara").returncode, 0)
        kinds = {c["ID"]: c["kind"] for c in execute.status("SIGNUP")["cases"]}
        self.assertEqual(kinds, {"TC-SIGNUP-001": "web", "TC-SIGNUP-002": "api", "TC-SIGNUP-003": "mobile", "TC-SIGNUP-005": "manual"})
        self.assertIn("TC-SIGNUP-001: no result", self.errors())
        self.run_of("web", [("TC-SIGNUP-001", "failed")]); self.run_of("web", [("TC-SIGNUP-001", "passed")], env="prod")  # another environment: not counted
        self.run_of("api", [("TC-SIGNUP-002", "passed"), ("TC-SIGNUP-002", "failed")])  # a request fails when one of its checks fails
        self.run_of("mobile", [("TC-SIGNUP-003", "passed")])
        st = {c["ID"]: c for c in execute.status("SIGNUP")["cases"]}
        self.assertEqual((st["TC-SIGNUP-001"]["result"], st["TC-SIGNUP-002"]["result"]), ("failed", "failed"))
        self.assertEqual(execute.status("SIGNUP")["other_env_runs"], 1)
        self.assertIn("TC-SIGNUP-001: failed without a bug ID", self.errors())
        self.assertNotEqual(self.ex("result", "SIGNUP", "TC-SIGNUP-001", "Passed", "--by", "Sara").returncode, 0, "an automated result comes from the runs")
        self.assertNotEqual(self.ex("result", "SIGNUP", "TC-SIGNUP-005", "Failed", "--by", "Sara").returncode, 0, "a failure needs its bug")
        self.assertNotEqual(self.ex("result", "SIGNUP", "TC-SIGNUP-005", "Blocked", "--by", "Sara").returncode, 0, "blocked needs a note")
        self.assertEqual(self.ex("result", "SIGNUP", "TC-SIGNUP-005", "Failed", "--bug", "BUG-7", "--note", "=HYPERLINK(x)", "--by", "Lina").returncode, 0)
        self.assertEqual(execute.read_log("SIGNUP", execute.current("SIGNUP"))[-1]["Note"], "'=HYPERLINK(x)", "never a formula in Excel")
        time.sleep(1.1); self.ex("bug", "SIGNUP", "TC-SIGNUP-001", "BUG-8", "--by", "Sara"); self.ex("bug", "SIGNUP", "TC-SIGNUP-002", "BUG-9", "--by", "Sara")
        self.assertEqual(self.errors(), "", "every failure has its bug")
        self.run_of("api", [("TC-SIGNUP-002", "passed")])
        self.assertIn("TC-SIGNUP-002: flaky (passed and failed: FP)", self.errors(), "it passed without a fix")
        self.assertNotEqual(self.ex("quarantine", "SIGNUP", "TC-SIGNUP-002", "--by", "Sara").returncode, 0, "a quarantine needs its reason")
        self.ex("quarantine", "SIGNUP", "TC-SIGNUP-002", "--reason", "timing", "--by", "Sara")
        err, warn = execute.problems("SIGNUP", True)
        self.assertEqual(err, []); self.assertIn("TC-SIGNUP-002: quarantined by Sara: timing", warn)
        time.sleep(1.1); self.ex("fixed", "SIGNUP", "BUG-8", "--by", "Sara"); self.ex("fixed", "SIGNUP", "BUG-7", "--by", "Sara"); time.sleep(1.1)  # times are to the second
        self.assertIn("TC-SIGNUP-001: BUG-8 is fixed: retest it", self.errors())
        self.assertIn("TC-SIGNUP-005: BUG-7 is fixed: retest it", self.errors(), "a case run by hand is recorded again after the fix")
        self.assertEqual(self.ex("retest", "web", "SIGNUP").stdout.strip(), "TC-SIGNUP-001")
        self.run_of("web", [("TC-SIGNUP-001", "passed")])
        self.ex("result", "SIGNUP", "TC-SIGNUP-005", "Passed", "--by", "Lina")
        self.assertEqual(self.errors(), "", "fail, fix, pass is not flaky")
        r = self.stage("submit", "SIGNUP", "execution"); self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotEqual(self.ex("result", "SIGNUP", "TC-SIGNUP-005", "Failed", "--bug", "BUG-1", "--by", "Lina").returncode, 0, "frozen while waiting for approval")
        r = self.stage("approve", "SIGNUP", "execution", "--by", "Omar"); self.assertEqual(r.returncode, 0, r.stdout)
        meta = load(os.path.join(execute.DIR, "baseline", "SIGNUP", "v1", "meta.json"))
        self.assertEqual((meta["cycle"]["id"], meta["cases"]["TC-SIGNUP-002"]["quarantine"], len(meta["runs"])), ("C1", "timing", 5))


class Reporting(Execution):
    """Stage 6: the bug register, the HTML report (escaped), the Go / No-go decision and when it goes stale, and the sign-off."""
    test_cycle_results_bugs_flaky_and_retest = None

    def rep(self, *a, env=None):
        return subprocess.run([sys.executable, "scripts/lib/report.py", *a], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, **(env or {})))

    def test_bugs_report_and_decision(self):
        self.ex("start", "SIGNUP", "1.0", "--env", "uat", "--by", "Sara")
        self.run_of("web", [("TC-SIGNUP-001", "failed")]); self.run_of("api", [("TC-SIGNUP-002", "passed")]); self.run_of("mobile", [("TC-SIGNUP-003", "passed")])
        r = self.rep("bug-add", "SIGNUP", "--title", "<script>alert(1)</script> & co", "--severity", "Blocker", "--cases", "TC-SIGNUP-001", "--by", "Sara")
        self.assertIn("BUG BUG-SIGNUP-001 (Blocker)", r.stdout); self.assertIn("linked in cycle C1 to TC-SIGNUP-001", r.stdout)
        self.assertNotEqual(self.rep("bug-add", "SIGNUP", "--title", "x", "--severity", "Huge", "--cases", "TC-SIGNUP-001", "--by", "Sara").returncode, 0)
        self.assertNotEqual(self.rep("bug-add", "SIGNUP", "--title", "x", "--severity", "Minor", "--cases", "TC-SIGNUP-404", "--by", "Sara").returncode, 0)
        self.ex("result", "SIGNUP", "TC-SIGNUP-005", "Passed", "--by", "Lina")
        self.assertEqual(self.errors(), "")
        for a in (("submit", "SIGNUP", "execution"), ("approve", "SIGNUP", "execution", "--by", "Omar")): self.assertEqual(self.stage(*a).returncode, 0)
        self.assertIn("no report yet", " ".join(report.problems("SIGNUP")[0]))
        r = self.rep("build", "SIGNUP"); self.assertIn("TestHive suggests No-go", r.stdout, r.stdout + r.stderr)
        with open(report.report_path("SIGNUP"), encoding="utf-8") as f: page = f.read()
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt; &amp; co", page); self.assertNotIn("<script>alert(1)", page, "bug text is escaped")
        self.assertNotEqual(self.rep("decide", "SIGNUP", "No-go", "--reason", "x", "--by", "A", env={"TH_JOB": "x"}).returncode, 0, "an agent cannot decide")
        r = self.rep("decide", "SIGNUP", "Go", "--reason", "ship it", "--by", "Mona"); self.assertNotEqual(r.returncode, 0, "Go with an open Blocker"); self.assertIn("Blocker", r.stdout)
        self.assertEqual(self.rep("decide", "SIGNUP", "No-go", "--reason", "the Blocker", "--by", "Mona").returncode, 0)
        self.assertEqual(report.problems("SIGNUP", True)[0], [])
        self.assertIn("Final Test Report - SIGNUP - uat", page); self.assertIn("4 cases: 3 passed, 1 failed", page)
        self.assertEqual(self.rep("bug-status", "SIGNUP", "BUG-SIGNUP-001", "Won't fix", "--by", "Mona").returncode, 0)
        err = " ".join(report.problems("SIGNUP", True)[0]); self.assertIn("build it again", err); self.assertIn("decide again", err)
        rows = analysis.read_csv(report.BUG_FILE, report.BUG_COLS); rows.append(dict(rows[0], ID="BUG-9", Severity="Huge")); analysis.write_csv(report.BUG_FILE, report.BUG_COLS, rows)
        self.assertEqual(len(report.bug_problems("SIGNUP")), 2, "an ID out of pattern and a severity out of the list (an agent may write the file)")

    def test_manual_and_automated_results(self):
        self.ex("start", "SIGNUP", "1.0", "--env", "uat", "--by", "Sara", "--version", "9.9")
        self.run_of("web", [("TC-SIGNUP-001", "failed")]); time.sleep(1.1); self.run_of("web", [("TC-SIGNUP-001", "passed")]); self.run_of("api", [("TC-SIGNUP-002", "failed")])
        self.ex("result", "SIGNUP", "TC-SIGNUP-005", "Blocked", "--note", "no <data>", "--by", "Lina")
        s = execute.status("SIGNUP"); c = s["cycle"]; cases = {x["ID"]: x for x in tools.design_baseline("SIGNUP")[1]}; runs = execute.cycle_runs("SIGNUP", c)
        got = {}
        for kind in allure.TYPES:
            os.makedirs(kind); res = allure.Results(kind)
            for x in s["cases"]:
                if (x["kind"] == "manual") != (kind == "manual"): continue
                allure.add_manual(res, "SIGNUP", c, cases[x["ID"]], x) if kind == "manual" else allure.add_automated(res, "SIGNUP", c, cases[x["ID"]], x, runs)
            for p in glob.glob(kind + "/*-result.json"):
                with open(p, encoding="utf-8") as f: r = json.load(f)
                got.setdefault(r["testCaseId"], []).append((r["start"], r["status"]))
        self.assertEqual({k: [x for _, x in sorted(v)] for k, v in got.items()}, {"TC-SIGNUP-001": ["failed", "passed"], "TC-SIGNUP-002": ["failed"], "TC-SIGNUP-003": ["unknown"], "TC-SIGNUP-005": ["skipped"]})
        self.assertEqual(allure.title("Manual", "SIGNUP", c)[:43], "Manual Test Report - SIGNUP - uat - 9.9 - 2")
        page = allure.offline('<head><script>app()</script><script async src="https://www.googletagmanager.com/gtag/js?id=G"></script>\n<script>gtag()</script><script>x()</script>')
        self.assertNotIn("gtag", page); self.assertIn("app()", page); self.assertIn("x()", page); self.assertIn("Content-Security-Policy", page)
        if allure.ready():  # the real tool, where it is installed
            out, n = allure.build("SIGNUP", "automated"); self.assertEqual((n["total"], n["passed"], n["failed"], n["not_run"]), (3, 1, 1, 1))
            with open(out, encoding="utf-8") as f: self.assertNotIn("googletagmanager", f.read())


class Manual(Execution):
    """Manual cases: runs with evidence on the cycle's environment, proposals, and the person who confirms them."""
    test_cycle_results_bugs_flaky_and_retest = None
    TC = "TC-SIGNUP-005"

    def setUp(self):
        super().setUp()
        self.cases[4].update({"Steps": "1. Open /; 2. Send the form", "Expected Result": "1. The page opens; 2. Refused", "Test Data": "DATA-001"}); self.v(3)
        self.write("test-data/uat.csv", ",".join(data.COLS) + "\nDATA-001,User,user,customer,active,name=Sara \"Q\"; mobile=05{digits 8},TEST_USER_PASSWORD,Shared,,Ready\n")
        self.ex("start", "SIGNUP", "1.0", "--env", "uat", "--by", "Sara")
        self.env = {"TEST_ENV": "uat", "TEST_USER_PASSWORD": "Secret-77", "PATH": os.environ["PATH"]}

    def man(self, *a, **env):
        r = subprocess.run([sys.executable, "scripts/lib/manual.py", *a], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, NO_PROXY="127.0.0.1", **self.env, **env))
        return r.returncode, r.stdout + r.stderr

    def test_results_need_evidence_and_a_person(self):
        self.assertIn(f"  {self.TC} P1 Web", self.man("todo", "SIGNUP")[1])
        self.assertIn("not api", self.man("begin", "SIGNUP", self.TC, "api")[1]); self.assertIn("automated web test", self.man("begin", "SIGNUP", "TC-SIGNUP-001", "web")[1])
        ok = lambda *a: self.man("propose", "SIGNUP", self.TC, *a, "--version", "1.0", "--actual", "seen")
        self.assertIn("a result needs evidence", ok("Passed")[1])
        code, d = self.man("begin", "SIGNUP", self.TC, "web"); self.assertEqual(code, 0, d); d = d.strip()
        with open(os.path.join(d, "run.json"), encoding="utf-8") as f: t = f.read()
        self.assertNotIn("Secret-77", t); self.assertRegex(json.loads(t)["data"]["DATA-001"]["mobile"], r"^05\d{8}$")
        self.man("log", self.TC, "web", "1", "open", "ok", "01.png"); self.man("log", self.TC, "web", "2", "click", "DID NOT WORK: x", "02.png")
        self.assertIn("no evidence for step 2", ok("Passed")[1], "an action that failed proves nothing")
        self.assertIn("run twice", ok("Failed", "--step", "2")[1])
        self.man("begin", "SIGNUP", self.TC, "web"); self.assertEqual(ok("Failed", "--step", "2")[0], 0)
        self.assertIn("Expected: 2. Refused", self.man("list", "SIGNUP")[1])
        self.assertIn("human decision", self.man("confirm", "SIGNUP", self.TC, "--by", "Lina", TH_JOB="x")[1])
        self.assertIn("needs its bug", self.man("confirm", "SIGNUP", self.TC, "--by", "Lina")[1])
        self.assertEqual({c["ID"]: c["result"] for c in execute.status("SIGNUP")["cases"]}[self.TC], "not-run", "a proposal is not a result")
        r = subprocess.run([sys.executable, "scripts/lib/report.py", "bug-add", "SIGNUP", "--title", "x", "--severity", "Major", "--cases", self.TC, "--version", "1.0", "--evidence", f"{d}/01.png", "--by", "Sara"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.man("confirm", "SIGNUP", self.TC, "--by", "Lina", "--bug", "BUG-SIGNUP-001")[0], 0)
        self.assertEqual({c["ID"]: (c["result"], c["bug"]) for c in execute.status("SIGNUP")["cases"]}[self.TC], ("failed", "BUG-SIGNUP-001"))
        self.assertIn("since its last result", ok("Passed")[1], "a retest needs a new run")
        subprocess.run([sys.executable, "scripts/lib/report.py", "bug-add", "SIGNUP", "--title", "y", "--severity", "Minor", "--no-case", "noticed", "--by", "Sara"], capture_output=True)
        self.assertEqual(report.bug_problems("SIGNUP"), [])

    def test_api_steps_hide_secrets(self):
        self.cases[4]["Platform"] = "API"; self.v(4); got = []
        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                got.append((self.path, dict(self.headers), self.rfile.read(int(self.headers["Content-Length"])).decode()))
                b = b'{"id": 7, "token": "tok-abcdef"}'; self.send_response(302 if "move" in self.path else 201); self.send_header("Location", "/else"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            def log_message(self, *a): pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.env["API_BASE_URL"] = f"http://127.0.0.1:{srv.server_port}/v1"
        try:
            d = self.man("begin", "SIGNUP", self.TC, "api")[1].strip()
            out = self.man("api", "SIGNUP", self.TC, "POST", "/login", "--data", '{"n":"{{DATA-001.name}}","p":"{{DATA-001.secret}}"}', "--save", "token=token", "--save", "uid=id", "--step", "1")[1]
            self.assertTrue(out.startswith("201 "), out); self.assertEqual(json.loads(got[0][2]), {"n": 'Sara "Q"', "p": "Secret-77"})
            self.assertTrue(self.man("api", "SIGNUP", self.TC, "POST", "/move/{{uid}}?t={{token}}", "--header", "Authorization: Bearer {{token}}", "--data", "{}")[1].startswith("302 "), "a redirect is shown, not followed")
            self.assertEqual((got[1][0], got[1][1]["Authorization"], len(got)), ("/v1/move/7?t=tok-abcdef", "Bearer tok-abcdef", 2))
            self.assertIn("The path starts with /", self.man("api", "SIGNUP", self.TC, "GET", "http://127.0.0.1/")[1])
            for f in glob.glob(d + "/*"):
                with open(f, encoding="utf-8") as x: t = x.read()
                self.assertNotIn("Secret-77", t, f); self.assertNotIn("tok-abcdef", t, f)
            self.man("end", self.TC); self.assertEqual(glob.glob("reports/manual/.run-*"), [], "saved values are forgotten")
        finally: srv.shutdown(); srv.server_close()

    @unittest.skipUnless(os.path.isdir(os.path.join(ROOT, "web", "node_modules", "@playwright", "test")), "web tools not installed")
    def test_web_steps_in_one_browser(self):
        d = self.man("begin", "SIGNUP", self.TC, "web")[1].strip()
        page = '<input aria-label="Mobile"><input type="password" data-testid="pw"><button onclick="document.querySelector(\'p\').textContent=\'Refused \'+document.querySelector(\'input\').value">Send</button><p role="alert"></p>'
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self): b = page.encode(); self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(b)
            def log_message(self, *a): pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        env = dict(os.environ, **self.env, BASE_URL=f"http://127.0.0.1:{srv.server_port}")
        def st(*a): r = subprocess.run(["node", os.path.join(ROOT, "web", "step.mjs"), *a], capture_output=True, text=True, encoding="utf-8", env=env, timeout=120); return r.returncode, r.stdout + r.stderr
        try:
            code, out = st("start", d); self.assertEqual(code, 0, out)
            self.assertIn("not TC-SIGNUP-009", st("send", "TC-SIGNUP-009", "look")[1])
            self.assertEqual(st("send", self.TC, "open", "/", "--step", "1")[0], 0); self.assertIn("are opened", st("send", self.TC, "open", "https://example.com/")[1])
            st("send", self.TC, "fill", "label=Mobile", "DATA-001.mobile"); st("send", self.TC, "fill", "testid=pw", "DATA-001.secret")
            self.assertRegex(st("send", self.TC, "click", "role=button:Send", "--step", "2")[1], r'Messages: "Refused 05\d{8}"')
            out = st("send", self.TC, "look")[1]; self.assertIn("testid=pw  password [filled]", out); self.assertNotIn("Secret-77", out)
            self.assertIn("Closed", st("send", self.TC, "stop")[1]); self.assertIn("No browser is open", st("send", self.TC, "look")[1])
            with open(os.path.join(d, "steps.jsonl"), encoding="utf-8") as f: t = f.read()
            self.assertNotIn("Secret-77", t); self.assertEqual(json.loads(t.splitlines()[0])["file"], "01-open.png"); self.assertTrue(os.path.getsize(os.path.join(d, "01-open.png")))
        finally: st("send", self.TC, "stop"); srv.shutdown(); srv.server_close()


class Publishing(Execution):
    """Cases and bugs to Azure and Jira, against pretend servers: preview, approval, no copies, conflicts, files."""
    test_cycle_results_bugs_flaky_and_retest = None

    def setUp(self):
        super().setUp()
        self.cases[0].update({"Title": "Sign up <b> & go", "Preconditions": "The mobile is new", "Steps": "1. Open /signup; 2. Enter 'سارة', \"x\"\n3. Send", "Expected Result": "3. The page opens", "Test Data": "DATA-001"}); self.v(3)
        self.write("test-data/uat.csv", ",".join(data.COLS) + "\nDATA-001,new user,user,customer,active,mobile=0500000001,,Shared,,Ready\n")
        self.t = fake_trackers.Trackers(); self.n = 0
        self.env = dict(os.environ, NO_PROXY="127.0.0.1", AZURE_ORG_URL=self.t.url + "/org", AZURE_PROJECT="My Shop", AZURE_PAT="pat-secret", JIRA_URL=self.t.url, JIRA_PROJECT="SHOP", JIRA_EMAIL="a@example.com", JIRA_TOKEN="jira-secret",
                        XRAY_URL=self.t.url, XRAY_CLIENT_ID="i", XRAY_CLIENT_SECRET="s", ZEPHYR_URL=self.t.url + "/v2", ZEPHYR_TOKEN="z-secret")

    def tearDown(self): self.t.close(); super().tearDown()

    def pub(self, what, *a, **env):
        r = subprocess.run([sys.executable, "scripts/lib/publish.py", what, "SIGNUP", *a], capture_output=True, text=True, encoding="utf-8", env=dict(self.env, **env)); return r.returncode, r.stdout + r.stderr

    def code(self, what, *a): c, out = self.pub(what, *a, "--preview"); self.assertEqual(c, 0, out); return re.search(r"Preview code: (\w+)", out)[1], out

    def send(self, target, *a): return self.pub("cases", "--to", target, "--publish", "--preview", self.code("cases", "--to", target, *a)[0], "--approved-by", "Sara", *a)

    def test_cases_reach_every_target_once(self):
        for target in ("azure", "xray", "zephyr"):
            with self.subTest(target):
                self.t.items.clear(); self.t.calls.clear()
                code, out = self.code("cases", "--to", target); self.assertIn("create: 5", out); self.assertEqual(self.t.writes(), [], "a preview sends nothing")
                go = ("--to", target, "--publish", "--preview", code)
                self.assertNotEqual(self.pub("cases", *go)[0], 0, "a person's name is needed"); self.assertNotEqual(self.pub("cases", *go, "--approved-by", "Sara", TH_JOB="x")[0], 0)
                self.assertIn("is not what would be sent now", self.pub("cases", "--to", target, "--publish", "--preview", "00000000", "--approved-by", "Sara")[1]); self.assertEqual(self.t.writes(), [])
                c, out = self.pub("cases", *go, "--approved-by", "Sara"); self.assertEqual(c, 0, out); self.assertIn("5 created", out); self.assertEqual(len(self.t.items), 5)
                self.assertIn("unchanged: 5", self.code("cases", "--to", target)[1])
                os.remove(publish.LINKS); self.assertIn("only link: 5", self.code("cases", "--to", target)[1], "found by its ID, not copied"); self.assertIn("5 linked", self.send(target)[1]); self.assertEqual(len(self.t.items), 5)
                k = next(i for i, x in self.t.items.items() if "TC-SIGNUP-001" in str(x)); x = self.t.items[k]; old = json.dumps(x)
                if target == "azure": self.assertIn("سارة", x["fields"]["Microsoft.VSTS.TCM.Steps"]); x["fields"]["Microsoft.VSTS.TCM.Steps"] = x["fields"]["Microsoft.VSTS.TCM.Steps"].replace("Send", "Send twice")
                elif target == "xray": x["steps"][-1]["action"] = "Send twice"
                else: x["steps"][-1]["inline"]["description"] = "Send twice"
                out = self.code("cases", "--to", target)[1]; self.assertIn("conflict): 1: TC-SIGNUP-001", out); self.assertIn("Send twice", out)
                self.assertIn("1 skipped", self.send(target)[1]); self.assertIn("Send twice", json.dumps(self.t.items[k]), "a change there is never overwritten")
                self.assertIn("1 updated", self.send(target, "--overwrite", "TC-SIGNUP-001")[1]); self.assertNotIn("Send twice", json.dumps(self.t.items[k]))
                self.n += 1; self.cases[0]["Title"] = f"Sign up {self.n}"; self.v(3 + self.n)
                self.assertIn("1 updated, 0 linked, 4 unchanged", self.send(target)[1]); self.assertIn(f"Sign up {self.n}", json.dumps(self.t.items[k]))
        with open(publish.LINKS, encoding="utf-8") as f: self.assertNotIn("secret", f.read())

    def test_a_stop_half_way_makes_no_copies(self):
        self.t.fail_after = 2; c, out = self.send("azure"); self.assertEqual(c, 1); self.assertIn("STOPPED after 2 cases", out); self.assertNotIn("pat-secret", out)
        self.t.fail_after = None; self.assertIn("3 created, 0 updated, 0 linked, 2 unchanged", self.send("azure")[1]); self.assertEqual(len(self.t.items), 5)
        self.assertIn("only https", self.pub("cases", "--to", "azure", "--preview", AZURE_ORG_URL="http://example.com/org")[1])
        self.assertIn("AZURE_PAT", self.pub("cases", "--to", "azure", "--preview", AZURE_PAT="")[1])

    def test_files_and_their_new_ids(self):
        self.assertIn("--area", self.pub("cases", "--to", "azure", "--export")[1])
        a = ("--to", "azure", "--export", "--area", "Shop\\Signup", "--assigned-to", "t@example.com"); c, out = self.pub("cases", *a); self.assertEqual(c, 0, out)
        with open("test-cases/export/SIGNUP/azure-v3.csv", encoding="utf-8", newline="") as f: rows = list(csv.reader(f))
        self.assertEqual(rows[0], ["ID", "Work Item Type", "Title", "Test Step", "Step Action", "Step Expected", "Area Path", "Assigned To", "State"])
        mine = [r for r in rows if "TC-SIGNUP-001" in r[2]]; self.assertEqual([(r[3], r[5]) for r in mine], [("1", ""), ("2", ""), ("3", ""), ("4", "The page opens")])
        self.assertEqual(mine[0][4], "Precondition: The mobile is new\nTest data: DATA-001 new user"); self.assertIn("سارة", mine[2][4]); self.assertNotIn("0500000001", str(rows), "values of an environment stay here")
        self.assertIn("would make copies", self.pub("cases", *a)[1])
        self.write("from-azure.csv", "ID,Work Item Type,Title\n" + "".join(f'{200 + i},Test Case,"[{c["ID"]}] x"\n' for i, c in enumerate(self.cases[:5])))
        self.assertIn("LINKED SIGNUP: 5 cases", self.pub("cases", "--to", "azure", "--link", "from-azure.csv")[1])
        self.pub("cases", *a)
        with open("test-cases/export/SIGNUP/azure-v3.csv", encoding="utf-8", newline="") as f: self.assertEqual(next(r for r in csv.reader(f) if "TC-SIGNUP-001" in r[2])[0], "200", "the next file updates")
        for t in ("xray", "zephyr", "csv"): self.assertEqual(self.pub("cases", "--to", t, "--export")[0], 0)
        self.cases[0]["Title"] = "x" * 120; self.v(4); self.assertIn("Azure takes 128", self.pub("cases", *a)[1])
        self.assertEqual([n for _, n in publish.write_files("out/x", ["h"], [[["a"]]] * 5, 2)], [2, 2, 1], "a limit splits the file")

    def test_bugs(self):
        self.write("reports/manual/SIGNUP/TC-SIGNUP-001/run-1/01.png", "PNG"); add = lambda *a: subprocess.run([sys.executable, "scripts/lib/report.py", "bug-add", "SIGNUP", *a, "--by", "Sara"], capture_output=True, text=True, encoding="utf-8").stdout
        add("--title", "Seven <characters>", "--severity", "Major", "--cases", "TC-SIGNUP-001", "--steps", "1. Open; 2. Send", "--actual", "accepted", "--evidence", "reports/manual/SIGNUP/TC-SIGNUP-001/run-1/01.png", "--version", "1.4")
        add("--title", "Slow", "--severity", "Minor", "--no-case", "noticed")
        reg = lambda: {b["ID"]: b["External"] for b in report.bugs("SIGNUP")}
        self.assertEqual(self.pub("bugs", "--to", "jira", "--export")[0], 0)
        with open("reports/export/SIGNUP-bugs-jira.csv", encoding="utf-8-sig", newline="") as f: r = list(csv.reader(f))
        self.assertEqual((r[0][-2:], r[1][0], "1. Open\n2. Send" in r[1][2]), (["Labels", "Labels"], "[BUG-SIGNUP-001] Seven <characters>", True))
        self.send("azure"); k = next(i for i, x in self.t.items.items() if "TC-SIGNUP-001" in str(x))
        for target in ("azure", "jira"):
            with self.subTest(target):
                rows = report.bugs(); [b.update(External="") for b in rows]; analysis.write_csv(report.BUG_FILE, report.BUG_COLS, rows); self.t.files.clear(); self.t.calls.clear()
                code, out = self.code("bugs", "--to", target); self.assertIn("PREVIEW 2 open bugs", out); self.assertEqual(self.t.writes(), [])
                go = ("--to", target, "--send", "--preview", code); self.assertNotEqual(self.pub("bugs", *go)[0], 0)
                c, out = self.pub("bugs", *go, "--approved-by", "Sara"); self.assertEqual(c, 0, out); self.assertIn("SENT 2 bugs", out); self.assertTrue(all(x.startswith("http") for x in reg().values()), reg())
                self.assertTrue(any("PNG" in str(b) for _, b in self.t.files), "the evidence is attached"); self.assertIn("PREVIEW 0 open bugs", self.code("bugs", "--to", target)[1])
                b = next(x for x in self.t.items.values() if "BUG-SIGNUP-001" in str(x))
                if target == "azure": self.assertIn("Seven <characters>", b["fields"]["System.Title"]); self.assertEqual((b["fields"]["Microsoft.VSTS.Common.Severity"], b["relations"][0]["url"].rsplit("/", 1)[1]), ("2 - High", k))
        n = len(self.t.items); rows = report.bugs(); [b.update(External="") for b in rows]; analysis.write_csv(report.BUG_FILE, report.BUG_COLS, rows)
        self.assertIn("already there as SHOP-", self.code("bugs", "--to", "jira")[1]); self.pub("bugs", "--to", "jira", "--send", "--preview", self.code("bugs", "--to", "jira")[0], "--approved-by", "Sara"); self.assertEqual(len(self.t.items), n, "found there, not sent twice")
        add("--title", "Leaks hunter22x", "--severity", "Minor", "--no-case", "x"); self.assertIn("A password or token", self.pub("bugs", "--to", "jira", "--preview", TEST_USER_PASSWORD="hunter22x")[1])


class Targets(unittest.TestCase):
    """Run targets: only valid entries, the BrowserStack keys only go to BrowserStack or 127.0.0.1, values are shell-quoted."""

    def setUp(self):
        self.old, self.dir = os.getcwd(), tempfile.mkdtemp(); os.chdir(self.dir)

    def tearDown(self):
        os.chdir(self.old); shutil.rmtree(self.dir, ignore_errors=True)
        for k in ("TH_BS_WS", "TH_BS_API"): os.environ.pop(k, None)

    def test_targets_and_the_keys(self):
        with open("targets.json", "w", encoding="utf-8") as f: json.dump({"targets": {
            "ok-web": {"kind": "web", "where": "browserstack", "browser": "chrome", "os": "Windows", "os_version": "11"},
            "bad-chan": {"kind": "web", "where": "local", "channel": "/bin/sh"}, "Bad Name": {"kind": "web", "where": "local", "channel": "msedge"},
            "inject": {"kind": "mobile", "where": "browserstack", "platform": "android", "device": "Pixel'; rm -rf /"}}}, f)
        self.assertEqual(list(targets.load()), ["ok-web"], "only valid targets")
        self.assertIn("export TH_BS_WS=wss://cdp.browserstack.com/playwright", targets.shell("ok-web", "web"))
        os.environ["TH_BS_WS"] = "wss://evil.example/playwright"
        with self.assertRaises(SystemExit): targets.shell("ok-web", "web")
        os.environ["TH_BS_WS"] = "ws://127.0.0.1:9999/"; self.assertIn("127.0.0.1:9999", targets.shell("ok-web", "web"))
        os.environ["TH_BS_API"] = "http://127.0.0.1.evil.example:80"
        with self.assertRaises(SystemExit): targets.endpoint("mobile")
        self.assertFalse(targets.keys_set())
        with open(".env", "w") as f: f.write("BROWSERSTACK_USERNAME=u" + chr(10))
        with open(".env.uat", "w") as f: f.write("BROWSERSTACK_ACCESS_KEY=k" + chr(10))
        self.assertEqual((targets.keys_set(), targets.keys_set("uat"), targets.keys_set("../uat")), (False, True, False))


def load(p):
    with open(p, encoding="utf-8") as f: return json.load(f)


class StageLock(Project):
    def test_lock_left_by_a_crash_is_taken_over(self):
        self.assertEqual(self.stage("init", "LOGIN").returncode, 0)
        self.write("workflow/state.json.lock", ""); os.utime("workflow/state.json.lock", (1, 1))
        r = self.stage("status", "LOGIN"); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists("workflow/state.json.lock"))


@unittest.skipUnless(os.path.isdir(os.path.join(ROOT, "web", "node_modules", "@playwright", "test")), "web tools not installed")
class ExploreLogin(unittest.TestCase):
    """Explore logs in with the test account from .env, never follows logout, and never writes the password down."""

    def explore(self, password):
        out = tempfile.mkdtemp(); site = os.path.join(ROOT, "tests", "fixtures", "login-site", "login.html")
        url = "file:///" + site.replace(os.sep, "/").lstrip("/")
        env = dict(os.environ, TH_LOGIN_USER="tester", TH_LOGIN_PASSWORD=password)
        subprocess.run(["node", os.path.join(ROOT, "web", "explore.mjs"), url, out], capture_output=True, text=True, env=env, cwd=os.path.join(ROOT, "web"), timeout=180)
        with open(os.path.join(out, "exploration.md"), encoding="utf-8") as f: md = f.read()
        shutil.rmtree(out, ignore_errors=True); return md

    def test_logs_in_and_explores_behind_the_login(self):
        md = self.explore("Secret-123")
        self.assertIn("Login: logged in with TEST_USER", md); self.assertIn("Welcome to the dashboard", md); self.assertIn("Settings page", md)
        self.assertNotIn("You are logged out", md, "the logout link is not followed"); self.assertNotIn("Secret-123", md)
        self.assertIn("not submitted while logged in", md); self.assertNotIn("Password changed", md, "the account's password form is left alone")

    def test_a_wrong_password_is_reported(self):
        md = self.explore("wrong-one")
        self.assertIn("Login: failed", md); self.assertNotIn("Welcome to the dashboard", md); self.assertNotIn("wrong-one", md)


class SharedData(unittest.TestCase):
    """One data file per environment with the same IDs, values worked out per run, and what may run on production."""
    CSV = "ID,Name,Type,Role,State,Values,Secret,Use,Cases,Status\n"

    def setUp(self):
        self.old, self.dir = os.getcwd(), tempfile.mkdtemp(); os.chdir(self.dir); os.makedirs("test-data"); self.env = dict(os.environ)
        self.write("uat", "DATA-001,New user,user,customer,new,name=سارة أحمد; mobile=05{digits 8}; born={today-18y},TEST_CUSTOMER_PASSWORD,Once,TC-A-001,Ready\n")
        self.write("staging", "DATA-001,New user,user,customer,new,name=Sara; mobile=05{digits 8}; born={today-18y},TEST_CUSTOMER_PASSWORD,Once,TC-A-001,Missing\n")

    def tearDown(self):
        os.chdir(self.old); shutil.rmtree(self.dir, ignore_errors=True); os.environ.clear(); os.environ.update(self.env)

    def write(self, env, rows):
        with open(f"test-data/{env}.csv", "w", encoding="utf-8", newline="\n") as f: f.write(self.CSV + rows)

    def test_rules(self):
        d = datetime.date(2028, 2, 29)
        self.assertEqual(data.date_rule("today-18y", d), "2010-02-28"); self.assertEqual(data.date_rule("today-18y+1d|DD/MM/YYYY", d), "01/03/2010")
        self.assertEqual(data.date_rule("yesterday", d), "2028-02-28"); self.assertEqual(data.date_rule("today+1m", datetime.date(2026, 1, 31)), "2026-02-28")
        self.assertRegex(data.resolve("05{digits 8}"), r"^05\d{8}$"); self.assertEqual(data.resolve("05{digits 8}", unique=False), "05{digits 8}")

    def test_same_ids_everywhere_and_no_secrets(self):
        self.assertEqual(data.problems()[0], [])
        self.write("prod", ""); self.assertEqual(data.problems()[0], [])  # production holds only the rows it needs
        self.write("staging", "DATA-002,Other,user,,new,password=x1; n={nope},abc,Shared,,Ready\n")
        err = "\n".join(data.problems()[0])
        for part in ("staging: DATA-001 (New user) is missing", "uat: DATA-002", "looks like a password", "unknown rule {nope}", "Secret is the name of a setting"): self.assertIn(part, err)

    def test_requests_get_the_environments_values(self):
        os.environ.update(TEST_CUSTOMER_PASSWORD="S3cret-uat", TEST_ADMIN_TOKEN="tok")
        item = {"name": "[TC-A-001] x", "request": {"body": {"raw": '{"name":"{{DATA-001.name}}","m":"{{DATA-001.mobile}}","p":"{{DATA-001.secret}}"}'}}}
        col, missing = data.fill_collection({"item": [item, item]}, "uat")
        a, b = (json.loads(i["request"]["body"]["raw"]) for i in col["item"])
        self.assertEqual((a["name"], a["p"], missing), ("سارة أحمد", "{{DATA-001.secret}}", set())); self.assertNotEqual(a["m"], b["m"])  # each request its own
        g = {v["key"]: v["value"] for v in data.api_globals("uat")["values"]}
        self.assertEqual((g["DATA-001.secret"], g["TEST_ADMIN_TOKEN"]), ("S3cret-uat", "tok"))
        self.assertEqual(data.fill_collection({"item": [{"n": "{{DATA-009.x}}"}]}, "uat")[1], {"DATA-009.x"})
        v = data.flow_values("uat"); self.assertEqual((v["DATA_001_name"], v["DATA_001_secret"]), ("سارة أحمد", "S3cret-uat"))

    def prod(self, *a, **env):
        return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "lib", "prod.py"), *a], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, TEST_ENV="prod", **env))

    def test_production_runs_only_what_is_allowed(self):
        os.makedirs("test-cases/baseline/A/v1")
        rows = []
        for i, t, p in (("001", "smoke;prod-safe", "API"), ("002", "smoke", "API"), ("003", "prod-safe", "Web")):
            c = dict.fromkeys(design.CASE_COLS, ""); c.update(ID=f"TC-A-{i}", Module="A", Platform=p, Tags=t, Status="Ready", Type="Positive"); rows.append(c)
        analysis.write_csv("test-cases/baseline/A/v1/TestCases.csv", design.CASE_COLS, rows)
        self.assertIn("--asked-by", self.prod("cases", "api", "A", "", "").stderr)
        self.assertEqual(self.prod("cases", "api", "A", "", "", TH_ASKED_BY="Sara").stdout, "TC-A-001\n")
        r = self.prod("cases", "api", "A", "", "TC-A-002", TH_ASKED_BY="Sara"); self.assertEqual(r.returncode, 2); self.assertIn("not allowed on production: TC-A-002", r.stderr)
        self.assertEqual(self.prod("approve", "A", "TC-A-002", "--env", "prod", "--by", "Sara", "--reason", "x", TH_JOB="1").returncode, 2)  # not an agent's decision
        self.assertEqual(self.prod("approve", "A", "TC-A-002", "--env", "prod", "--by", "Sara", "--reason", "test account").returncode, 0)
        self.assertEqual(self.prod("cases", "api", "A", "", "TC-A-002", TH_ASKED_BY="Sara").stdout, "TC-A-002\n")
        with open("execution/production.csv", encoding="utf-8") as f: t = f.read()
        with open("execution/production.csv", "w", encoding="utf-8", newline="") as f: f.write(re.sub(r"\d{4}-\d\d-\d\dT", "2020-01-01T", t))
        self.assertEqual(self.prod("cases", "api", "A", "", "TC-A-002", TH_ASKED_BY="Sara").returncode, 2)  # an approval lasts a day


if __name__ == "__main__":
    unittest.main()
