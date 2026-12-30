# SPDX-License-Identifier: Apache-2.0
"""Dry-run fixtures. No release store, GitHub, Docker, cluster or cloud calls."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cycle as c
import package as pkg


class Delivery(unittest.TestCase):
    def test_diagnostic_is_bounded(self):
        import hosted
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "output.log"
            summary = Path(tmp) / "summary"
            log.write_text("FAIL case=setup engine=tekton binary=tofu child=none check=line_84\n"
                           "FAIL case=cleanup engine=tekton binary=tofu child=none check=secret_data\n"
                           "SOURCE lab_123-assertion\nSOURCE secret_data\n")
            with patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)):
                hosted.diagnostic("tekton/tofu", ["setup", "cleanup"], log, 1, True,
                                  dict(candidateSHA="a"*40, candidateTree="b"*40))
            report = summary.read_text()
            self.assertIn("lab_123-assertion", report)
            self.assertIn("line_84", report)
            self.assertNotIn("secret_data", report)
            log.write_text('  File "/private/tests/e2e/run.py", line 341, in setup\n'
                           'RuntimeError: helm upgrade secret_data\n')
            self.assertEqual(c.profiles.safe_trace(log), "run_341-helm-upgrade")
            log.write_text("SCENARIO run_1123\nFAIL managed-approval: Tempo esgotado: secret_data\n")
            self.assertEqual(c.profiles.safe_trace(log), "run_1123-timeout")
            log.write_text("Managed test diagnostics: compose-manual secret_data\n"
                           "node private apply Failed private\nmain Toolchain preparation private\n"
                           "FAIL managed-approval: private\n")
            self.assertEqual(c.profiles.safe_trace(log), "manual-apply-toolchain")
            log.write_text("Managed test diagnostics: compose-manual private\n"
                           "node private apply Failed private\nmain claim rejeitado private\n"
                           "FAIL managed-approval: private\n")
            self.assertEqual(c.profiles.safe_trace(log), "manual-apply-claim-rejected")
            log.write_text("FAIL quickstart: secret_data\nFAIL another: timeout\n")
            self.assertEqual(c.profiles.failure_detail(log, ["quickstart"]), ("quickstart", "scenario"))

    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.inputs = self.root / "inputs"
        self.inputs.write_bytes(b"synthetic tool, dependency and fixture identities")
        self.slot = self.root / "slot"
        self.version = ["--version", "v1.2.3", "--previous", "v1.2.2"]
        self.binding = ["--inputs", str(self.inputs), "--slot", str(self.slot)]

    def cli(self, *args, succeeds=True):
        result = subprocess.run([sys.executable, "-B", c.__file__, *args], cwd=c.ROOT,
                                text=True, capture_output=True)
        if succeeds:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0)

    def test_dev_routes_and_real_catalog(self):
        dev = self.cli("dev", "internal/controller/sample.go")
        self.assertEqual(dev["profile"], "smoke")
        self.assertTrue({"go", "contract", "smoke"} <= set(dev["checks"]))
        self.assertFalse(dev["qualification"])
        self.assertEqual(set(self.cli("dev", "unknown")["checks"]), set(c.ROUTER["KEYS"]))
        plan = self.cli("plan", *self.version)
        self.assertEqual(plan["eks"], dict(status="NOT_RUN", phases=[]))
        for driver in c.DRIVERS:
            actual = json.loads(subprocess.check_output([sys.executable, "-B", "tests/e2e/parity/suite.py",
                                  "inventory", "--execution-engine", driver], cwd=c.ROOT))
            for tool in c.TOOLS:
                group = driver + "/" + tool
                self.assertTrue(set(actual) <= set(plan["kind"][group]))
                self.assertIn("helm-uninstall", plan["kind"][group])
        for profile in c.profiles.PROFILES:
            if not profile.startswith("tekton-"):
                self.assertEqual(set(plan["kind"]["supplement/" + profile]), c.profiles.required(profile))
        eks = self.cli("plan", *self.version, "--eks")["eks"]
        self.assertEqual(eks["status"], "NOT_RUN")
        self.assertEqual(eks["phases"][-2:], ["down", "absence"])

    def test_slot_and_inputs(self):
        self.cli("freeze", *self.version, *self.binding)
        self.cli("freeze", *self.version, *self.binding, succeeds=False)
        result = self.cli("coverage", *self.binding)
        self.assertEqual(set(result["cases"].values()), {"NOT_RUN"})
        self.assertEqual(result["kind"], "INCOMPLETE")
        self.assertEqual(result["publication"], "DISABLED")
        normal = self.cli("schedule", *self.binding)
        self.assertEqual(normal["groups"], c.catalog())
        partial = self.cli("schedule", *self.binding, "--case", "tekton/tofu/window")
        self.assertEqual(partial["namespace"], "diagnostic")
        self.assertEqual(partial["groups"]["tekton/tofu"], ["setup", "impact", "window", "cleanup"])
        self.assertEqual(self.cli("schedule", *self.binding, "--retry", "failed")["groups"], {})
        self.cli("schedule", *self.binding, "--case", "argo/tofu/window", succeeds=False)
        self.inputs.write_bytes(b"changed")
        self.cli("coverage", *self.binding, succeeds=False)

    def test_build_request_is_idempotent_and_bound(self):
        self.cli("freeze", *self.version, *self.binding)
        result = self.cli("build-plan", *self.binding)
        request = c.read(self.slot / "request.json")
        self.assertEqual(result, self.cli("build-plan", *self.binding))
        self.assertEqual(len({tuple(cmd) for cmd in request["native"]}), 8)
        self.assertEqual(request["execution"], "DISABLED")
        self.assertTrue(all("--push" not in cmd for cmd in request["native"]))
        self.assertEqual(request["plan"]["afterReview"], [])
        frozen = c.read(self.slot / "candidate.json")
        frozen["plan"] = pkg.recipe("v1.2.3", "v1.2.2", "release")
        states = dict.fromkeys(c.ids(c.catalog()), "NOT_RUN")
        with self.assertRaises(ValueError):
            c.request(frozen, states, "a" * 64)
        passed = dict.fromkeys(states, "PASS")
        with self.assertRaises(ValueError):
            c.reserve(self.slot, frozen, passed, "b" * 64)
        with self.assertRaises(ValueError):
            c.request(dict(frozen, eksRequested=True), passed, "a" * 64)

    def test_immutable_identity(self):
        for field in ("candidateSHA", "candidateTree", "harnessSHA", "catalogSHA256"):
            with self.subTest(field=field):
                frozen = c.snapshot("v1.2.3", "v1.2.2", "diagnostic", self.inputs, False)
                slot = self.root / field
                c.freeze(slot, {**frozen, field: "changed"})
                with self.assertRaises(ValueError):
                    c.binding(slot, self.inputs)

    def test_dependencies_and_disjoint_selection(self):
        expected = c.select(["tekton/terraform/helm-uninstall"])
        self.assertEqual(expected["tekton/terraform"], ["setup", "quickstart", "helm-uninstall", "cleanup"])
        command = c.command("tekton/terraform", expected["tekton/terraform"], self.root)
        self.assertEqual(command[-1], "quickstart")
        groups = c.schedule({}, ["supplement/continuous/admission"], "affected")
        self.assertEqual(groups["supplement/continuous"], c.catalog()["supplement/continuous"])
        self.assertEqual(c.select(["argo/tofu/quickstart"])["argo/tofu"], ["quickstart", "helm-uninstall"])
        with self.assertRaises(ValueError):
            c.schedule({}, [], "affected")
        with self.assertRaises(ValueError):
            c.schedule({}, ["argo/tofu/governed"], "failed")

    def test_real_adapter_with_simulated_process_and_retest(self):
        frozen = c.snapshot("v1.2.3", "v1.2.2", "diagnostic", self.inputs, False)
        c.freeze(self.slot, frozen)
        group = "argo/terraform"
        selection = c.select([group + "/retries"])
        original = subprocess.run
        outputs = [(1, b"FAIL retries: fixture\n"), (0, b"PASS retries\n"), (0, b"PASS retries\n")]

        def simulate(argv, **kwargs):
            if "tests/e2e/parity/suite.py" not in argv:
                return original(argv, **kwargs)
            self.assertEqual(argv[-2:], ["--scenario", "retries"])
            code, log = outputs.pop(0)
            kwargs["stdout"].write(log)
            return subprocess.CompletedProcess(argv, code)

        with patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True), \
                patch.object(c, "empty", return_value=True), patch.object(subprocess, "run", side_effect=simulate):
            states = c.execute(self.slot, self.inputs, frozen, "regression", selection)
            self.assertEqual(states[group + "/retries"], "FAIL")
            retry = c.schedule(states, [], "failed")
            self.assertEqual(retry, selection)
            c.execute(self.slot, self.inputs, frozen, "diagnostic", retry)
            self.assertEqual(c.history(self.slot, frozen, "regression")[0], states)
            states = c.execute(self.slot, self.inputs, frozen, "regression", retry)
            self.assertEqual(states[group + "/retries"], "PASS")
            self.assertEqual(c.coverage(states, frozen)["kind"], "INCOMPLETE")
        (self.slot / "regression/000001/output.log").write_bytes(b"PASS retries\n")
        with self.assertRaises(ValueError):
            c.history(self.slot, frozen, "regression")

    def test_failed_or_missing_cleanup_and_mixed_results(self):
        log = self.root / "raw"
        log.write_text("PASS retries\nFAIL retries: conflict\n")
        self.assertEqual(c.status("argo/tofu", ["retries"], log, 0, True), "FAIL")
        log.write_text("PASS retries\n")
        self.assertEqual(c.status("argo/tofu", ["retries"], log, 0, False), "BLOCKED")
        self.assertEqual(c.status("argo/tofu", ["retries"], log, 1, True), "FAIL")
        self.assertEqual(c.status("argo/tofu", ["retries", "governed"], log, 0, True), "FAIL")
        states = dict.fromkeys(c.ids(c.catalog()), "PASS")
        frozen = dict(eksRequested=True)
        self.assertEqual(c.coverage(states, frozen)["kind"], "COMPLETE")
        self.assertEqual(c.coverage(states, frozen)["eks"], "NOT_RUN")
        states["argo/tofu/retries"] = "BLOCKED"
        self.assertEqual(c.coverage(states, frozen)["kind"], "INCOMPLETE")
        states.pop("argo/tofu/retries")
        with self.assertRaises(ValueError):
            c.coverage(states, frozen)

    def test_verdict_rejects_absent_canceled_skipped_or_incomplete(self):
        frozen = {"eksRequested": False}
        clean = dict.fromkeys(c.ids(c.catalog()), "PASS")
        accepted = c.result(clean, frozen)
        self.assertEqual((accepted["kind"], accepted["eks"], accepted["verdict"]), ("PASS", "NOT_RUN", "PASS"))
        self.assertEqual(c.result(clean, {"eksRequested": True})["verdict"], "FAIL")
        for status in ("FAIL", "BLOCKED", "NOT_RUN", "SKIPPED", "CANCELED", "cancelled", None):
            partial = dict(clean)
            partial["tekton/tofu/window"] = status
            self.assertEqual(c.result(partial, frozen)["verdict"], "FAIL")
        del clean["argo/terraform/quickstart"]
        self.assertEqual(c.result(clean, frozen)["missing"], ["argo/terraform/quickstart"])
        self.assertEqual(c.result(clean, frozen)["verdict"], "FAIL")

    def test_always_report_and_exclusive_candidate(self):
        def blocked():
            p = subprocess.run([sys.executable, "-B", c.__file__, "result", *self.binding],
                               cwd=c.ROOT, text=True, capture_output=True)
            self.assertNotEqual(p.returncode, 0)
            result = json.loads(p.stdout)
            self.assertEqual((result["kind"], result["eks"], result["verdict"]), ("FAIL", "NOT_RUN", "FAIL"))
            return result
        blocked()
        self.cli("freeze", *self.version, *self.binding)
        self.assertEqual(blocked()["passed"], 0)
        with c.lease(self.slot):
            self.assertIn("reason", blocked())
            self.cli("build-plan", *self.binding, succeeds=False)
        (self.slot / "regression/000001").mkdir(parents=True)
        self.assertIn("reason", blocked())

    def test_preview_and_queues_are_isolated(self):
        import yaml
        workflow = yaml.safe_load((c.ROOT / ".github/workflows/delivery-preview.yml").read_bytes())
        trigger = workflow.get("on", workflow.get(True))
        self.assertEqual(set(trigger), {"pull_request", "push"})
        self.assertEqual(trigger["push"]["branches"], [c.BRANCH])
        self.assertIn(c.BRANCH, trigger["pull_request"]["branches"])
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        self.assertIn("always()", workflow["jobs"]["preview"]["steps"][-1]["if"])
        queues = c.queues()
        self.assertFalse(workflow["concurrency"]["cancel-in-progress"])
        for name in ["delivery-homologation", "delivery-diagnostic", "github.run_id", "github.run_attempt"]:
            self.assertIn(name, workflow["concurrency"]["group"])
        self.assertIn("github.run_id", queues["diagnostic"]["group"])
        self.assertNotIn("kind-parity", {q["group"] for q in queues.values()})
        self.assertEqual(len({q["group"] for q in queues.values()}), 3)
        for lane in ("homologation", "publication"):
            self.assertEqual(queues[lane]["queue"], "max")
            self.assertFalse(queues[lane]["cancel-in-progress"])
        self.assertEqual(queues["publication"]["group"], "publish-release")
        for outcome in ("", "failure", "cancelled", "skipped", "success"):
            p = subprocess.run([sys.executable, "-B", c.__file__, "preview-result"],
                               env=dict(os.environ, REHEARSAL_OUTCOME=outcome), text=True, capture_output=True)
            self.assertEqual(p.returncode == 0, outcome == "success")
            record = json.loads(p.stdout)
            self.assertEqual((record["kind"], record["eks"], record["publication"]),
                             ("NOT_RUN", "NOT_RUN", "DISABLED"))

    def test_complete_ledger_through_the_operator_cli(self):
        self.cli("freeze", *self.version, *self.binding)
        frozen = c.binding(self.slot, self.inputs)
        chain = c.digest(c.encode(frozen))
        for number, (group, cases) in enumerate(c.catalog().items(), 1):
            folder = self.slot / "regression" / f"{number:06d}"
            folder.mkdir(parents=True)
            driver, tool = group.split("/")
            markers = []
            self.assertEqual(c.select([group + "/" + name for name in cases]), {group: cases})
            for case in cases:
                if driver == "argo":
                    markers.append("PASS " + case)
                    continue
                if tool == "argo-contracts":
                    markers.append(c.profiles.marker("PASS " + case, tool, "argo", "terraform"))
                    continue
                engine, binary, child, check = driver, tool, "TaskRun", "verified"
                if driver == "supplement":
                    engine, binary, _ = c.profiles.plan(tool, folder)
                    child = "Workflow"
                    if tool == "typed-inputs":
                        if case in ("setup", "cleanup"):
                            child = "none"
                            check = "both_ready" if case == "setup" else "lab_removed"
                        else:
                            engine, case = case.split("/")
                            binary, child = c.profiles.TYPED[engine]
                            check = "plan"
                markers.append(f"PASS case={case} engine={engine} binary={binary} child={child} check={check}")
            log = folder / "output.log"
            log.write_text("\n".join(markers) + "\n")
            receipt = folder / "receipt.json"
            c.gate["write"](receipt, dict(previous=chain, namespace="regression", group=group,
                            cases=cases, attempt=number, logSHA256=c.sha(log), exitCode=0, clean=True))
            chain = c.sha(receipt)
        result = self.cli("result", *self.binding)
        self.assertEqual(result["passed"], len(c.ids(c.catalog())))
        self.assertEqual(result["kind"], "PASS")
        self.assertEqual(result["publication"], "DISABLED")
        self.assertEqual(result["eks"], "NOT_RUN")
        self.assertEqual(self.cli("schedule", *self.binding, "--retry", "failed")["groups"], {})
        log.write_text("FAIL missing cleanup")
        self.cli("result", *self.binding, succeeds=False)

    def test_channels_and_scope(self):
        for version in ("v01.2.3", "latest", "v1.2.3-rc.0", "v1.2.2", "v1.2.3+foo"):
            self.cli("plan", "--version", version, "--previous", "v1.2.2", succeeds=False)
        rc = self.cli("plan", "--version", "v1.2.3-rc.1", "--previous", "v1.2.2", "--mode", "release")
        self.assertEqual(rc["package"]["afterReview"][-1], "prerelease-without-latest")
        stable = self.cli("plan", *self.version, "--mode", "release")["package"]
        self.assertEqual(stable["afterReview"][-1], "stable-then-latest")
        self.assertEqual(stable["publication"], "DISABLED")
        self.assertEqual(len(stable["build"]), 8)
        self.assertEqual(len(stable["clients"]), 6)
        self.assertEqual(len(stable["acceptance"]), 28)
        self.assertEqual(self.cli("plan", *self.version)["package"]["afterReview"], [])

    def test_exact_payload_and_acceptance(self):
        plan = pkg.recipe("v1.2.3", "v1.2.2", "release")
        bundle = self.root / "bundle"
        bundle.mkdir()
        data = bundle / "artifact"
        data.write_bytes(b"synthetic package")
        record = dict(recipeSHA256=c.digest(c.encode(plan)), files=c.gate["inventory"](bundle))
        reports = {}
        for case in plan["acceptance"]:
            report = dict(case=case, payloadSHA256=c.digest(c.encode(record)), status="PASS", cleanupComplete=True,
                          previousVersion="v1.2.2", identityPreserved=True, rollbackComplete=True)
            path = self.root / case.replace("/", "__")
            c.gate["write"](path, report)
            reports[case] = path
        self.assertEqual(len(pkg.rehearsal(plan, record, record, reports)), 64)
        data.write_bytes(b"different package")
        with self.assertRaises(ValueError):
            pkg.rehearsal(plan, record, dict(record, files=c.gate["inventory"](bundle)), reports)
        with self.assertRaises(ValueError):
            pkg.rehearsal(dict(plan, mode="diagnostic"), record, record, reports)
        path = reports["upgrade-rollback/argo/tofu"]
        path.write_bytes(c.encode(dict(c.read(path), rollbackComplete=False)))
        with self.assertRaises(ValueError):
            pkg.rehearsal(plan, record, record, reports)
        reports.pop("upgrade-rollback/argo/tofu")
        with self.assertRaises(ValueError):
            pkg.rehearsal(plan, record, record, reports)


class Hosted(unittest.TestCase):
    def test_coverage_preserves_receipts_when_admission_fails(self):
        import hosted as h
        import urllib.error
        scope = dict(attempt="1", candidateTree="ab")
        outputs = {h.key(g): json.dumps(dict(group=g, cases=cases, scope=scope, state="PASS",
                                            code=0, clean=True, logSHA256="a"*64))
                   for g, cases in c.catalog().items()}
        env = dict(RECEIPTS=json.dumps(outputs), MATRIX_RESULT="success",
                   PREFLIGHT_RESULT="success", ARCHIVES_RESULT="success")
        error = urllib.error.HTTPError("private", 403, "private", {}, None)
        with patch.dict(os.environ, env), patch.object(h, "scope", return_value=scope), \
                patch.object(h, "admission", side_effect=error):
            report = h.coverage()
            self.assertEqual(report["passed"], report["required"])
            self.assertEqual(report["scope"], scope)
            self.assertEqual(report["matrix"], "success")
            self.assertEqual(report["failurePhase"], "admission")
            self.assertEqual(report["reason"], "github-http-403")
            self.assertEqual(report["verdict"], "FAIL")
            self.assertEqual(report["evidence"], "unverified")
            self.assertEqual(report["publication"], "DISABLED")
            self.assertNotIn("private", json.dumps(report))
            os.environ["RECEIPTS"] = "invalid"
            report = h.coverage()
            self.assertEqual((report["failurePhase"], report["passed"], report["verdict"]),
                             ("receipts", 0, "FAIL"))
        with patch.object(h, "scope", side_effect=ValueError("private")):
            self.assertEqual(h.coverage()["failurePhase"], "checkout")

    def test_transient_read_budget(self):
        import origin
        import urllib.error
        for code, expected in ((403, 1), (404, 1), (503, 3), (429, 3)):
            error = urllib.error.HTTPError("private", code, "private", {}, None)
            with patch("urllib.request.urlopen", side_effect=error) as get, patch("time.sleep"):
                with self.assertRaises(urllib.error.HTTPError):
                    origin.api("branches/test")
                self.assertEqual(get.call_count, expected)

    def test_aggregate(self):
        import hosted as h
        import yaml
        jobs = yaml.safe_load((c.ROOT / ".github/workflows/delivery-preview.yml").read_bytes())["jobs"]
        groups = c.catalog()
        self.assertEqual(set(jobs["integration"]["strategy"]["matrix"]["group"]), set(groups))
        self.assertEqual(set(jobs["integration"]["outputs"]), set(map(h.key, groups)))
        self.assertIn("always()", jobs["coverage"]["if"])
        scope = dict(attempt="1", candidateTree="ab")
        outputs = {h.key(g): json.dumps(dict(group=g, cases=cases, scope=scope, state="PASS",
                                            code=0, clean=True, logSHA256="a"*64))
                   for g, cases in groups.items()}
        good = h.aggregate(scope, "success", outputs)
        self.assertEqual((good["kind"], good["eks"], good["publication"]), ("PASS", "NOT_RUN", "DISABLED"))
        for result in ["skipped", "cancelled", "failure"]:
            self.assertEqual(h.aggregate(scope, result, outputs)["verdict"], "FAIL")
        key = next(iter(outputs))
        row = json.loads(outputs.pop(key))
        self.assertEqual(h.aggregate(scope, "success", outputs)["kind"], "FAIL")
        for change in [dict(clean=False), dict(state="skipped"), dict(code=1), dict(cases=[]),
                       dict(scope=dict(scope, attempt="2")), dict(logSHA256=""), dict(group="other")]:
            outputs[key] = json.dumps(dict(row, **change))
            self.assertEqual(h.aggregate(scope, "success", outputs)["kind"], "FAIL")


class Migration(unittest.TestCase):
    def test_inventory_and_callers(self):
        import re
        import yaml
        from collections import Counter
        inventory = (c.ROOT / "docs/delivery-workflows.md").read_text()
        rows = re.findall(r"^\| ([-a-z0-9]+\.yml) \|", inventory, re.M)
        workflows = {p.name: yaml.safe_load(p.read_text()) for p in
                     (c.ROOT / ".github/workflows").glob("*.y*ml")}
        preview = workflows.pop("delivery-preview.yml")
        self.assertCountEqual(rows, list(workflows))
        calls = Counter()
        timers = {}
        for name, flow in workflows.items():
            events = flow.get("on", flow.get(True))
            if isinstance(events, dict) and "schedule" in events:
                timers[name] = events["schedule"]
            for job in flow["jobs"].values():
                target = job.get("uses", "")
                if target.startswith("./.github/workflows/"):
                    calls[name, Path(target).name] += 1
        self.assertEqual(timers, {"security.yml": [{"cron": "30 5 * * *"}],
                                  "iacstack-kind-e2e.yml": [{"cron": "0 5 * * *"}]})
        expected = {"validate": ["security", "image-build", "documentation-check", "iacstack-kind-e2e"],
                    "container-images": ["validate", "security", "image-build", "iacstack-kind-e2e"],
                    "release-candidate": ["validate", "security", "security"]}
        self.assertEqual(calls, Counter((caller + ".yml", item + ".yml")
                                        for caller, targets in expected.items() for item in targets))
        self.assertEqual(workflows["validate.yml"]["jobs"]["gate"]["name"], "CI gate")
        for job in preview["jobs"].values():
            self.assertEqual(job["runs-on"], "ubuntu-24.04")
            self.assertFalse({"environment", "permissions", "secrets", "uses"} & set(job))
            for step in job["steps"]:
                if "uses" in step:
                    self.assertIn(step["uses"].split("@")[0], {"actions/checkout", "actions/setup-go"})
        self.assertNotRegex(json.dumps(preview).lower(), r"secrets\.|github\.actor|maintainers|codex|openai")

    def test_human_plan(self):
        clean = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}
        plan = json.loads(subprocess.check_output(
            [sys.executable, "-B", "tools/delivery/cycle.py", "plan", "--version", "v1.2.3",
             "--previous", "v1.2.2"], env=clean, cwd=c.ROOT))
        self.assertEqual(plan["kind"], c.catalog())
        self.assertEqual(plan["eks"]["status"], "NOT_RUN")
        self.assertEqual(plan["package"]["publication"], "DISABLED")


class ProtectedSource(unittest.TestCase):
    def test_dev_and_homologation_checks(self):
        for head, base in [("dev/example", "main"), ("fix/example", c.BRANCH), (c.BRANCH, "main")]:
            result = c.ROUTER["required_pr_checks"]({"security": True}, head, base)
            self.assertTrue(all(result[k] for k in ("go", "contract", "smoke", "security")))

    def test_event_boundary(self):
        import hosted
        import origin
        env = dict(GITHUB_REPOSITORY=origin.REPO, GITHUB_EVENT_NAME="pull_request")
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(hosted.admission(), "pr-diagnostic-only")
        sha = c.gate["source_id"](c.ROOT)["candidateSHA"]
        env.update(GITHUB_EVENT_NAME="push", GITHUB_REF=origin.REF, GITHUB_REF_PROTECTED="true",
                   GITHUB_WORKFLOW_REF=origin.REPO + "/" + origin.PATH + "@" + origin.REF,
                   GITHUB_SHA=sha, GITHUB_WORKFLOW_SHA=sha)
        with patch.object(origin, "current") as remote, patch.dict(os.environ, env, clear=True):
            self.assertEqual(hosted.admission(), "protected-source-only")
            remote.assert_called_once()
            for key in env:
                with patch.dict(os.environ, {key: "other"}), self.assertRaises(ValueError):
                    hosted.admission()

    def test_source_reuse(self):
        import origin
        sha, tree = "a"*40, "b"*40
        source = dict(candidateSHA=sha, candidateTree=tree)
        repo = dict(full_name=origin.REPO)
        run = dict(id=35, run_attempt=2, event="push", repository=repo, head_repository=repo,
                   path=origin.PATH, head_branch=c.BRANCH, head_sha=sha, status="completed", conclusion="success")
        names = ["preview", "coverage", "archives"] + ["integration (" + g + ")" for g in c.catalog()]
        jobs = [dict(id=i+1, name=n, run_id=35, run_attempt=2, head_sha=sha, labels=["ubuntu-24.04"],
                     status="completed", conclusion="success") for i, n in enumerate(names)]
        branch = dict(name=c.BRANCH, protected=True, commit=dict(sha=sha))
        policy = c.read(c.ROOT / "tools/delivery/homologation-ruleset.json")
        self.assertEqual(policy["conditions"], {"ref_name": {"include": [origin.REF], "exclude": []}})
        self.assertEqual(policy["bypass_actors"], [])
        self.assertEqual(policy["enforcement"], "active")
        rules = policy["rules"]
        data = {"actions/runs/35": run, "actions/runs/35/attempts/2/jobs?per_page=100":
                dict(jobs=jobs, total_count=len(jobs)), "branches/test%2Frelease-homologation": branch,
                "git/commits/" + sha: dict(tree=dict(sha=tree)), "rules/branches/test%2Frelease-homologation": rules}

        def verify():
            return origin.verify(source, 35, 2, data.__getitem__)

        self.assertEqual(verify()["cases"], c.ids(c.catalog()))
        for target, change in [(branch, dict(protected=False)), (branch, dict(commit=dict(sha="e"*40))),
                               (run, dict(event="pull_request")), (run, dict(run_attempt=3)),
                               (run, dict(head_repository=dict(full_name="fork/project"))),
                               (jobs[3], dict(conclusion="skipped")), (jobs[1], dict(run_attempt=1)),
                               (jobs[2], dict(name="preview")), (jobs[1], dict(id=1)),
                               (source, dict(candidateTree="c"*40))]:
            with patch.dict(target, change), self.assertRaises(ValueError):
                verify()
        rules.pop()
        with self.assertRaises(ValueError):
            verify()


if __name__ == "__main__":
    unittest.main()
