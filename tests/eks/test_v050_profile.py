"""Protected companion ordering, fail-closed reporting and namespace scope."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "suite"))
import run
from v050.profile import COMPANIONS, Qualification, selected_cases, assert_nochanges, assert_immutable_rejection, assert_prepare_rejection
from v050 import observability

class Companions(unittest.TestCase):
    def test_unknown_before_first_rule_evaluation_is_not_success_or_error(self):
        row = {"type":"alerting", "name":"ProductAlert", "health":"unknown"}
        data = {"data":{"groups":[{"rules":[row]}]}}
        expected = {"ProductAlert"}
        self.assertFalse(observability.evaluated_rules(data, expected))
        row["health"] = "ok"
        self.assertTrue(observability.evaluated_rules(data, expected))
        with self.assertRaises(AssertionError):
            observability.evaluated_rules(data, {"different"})
        row["health"] = "err"
        with self.assertRaises(AssertionError):
            observability.evaluated_rules(data, expected)

    def test_missing_unknown_or_partial_metrics_never_count_as_readable(self):
        for rows in [[], [{"value":[0,"1"]}], [{"value":[0,"1"]},{"value":[0,"0"]}], [{},{}]]:
            self.assertFalse(observability.known_readable(rows))
        self.assertTrue(observability.known_readable([{"value":[0,"1"]},{"value":[0,"1"]}]))

    def test_nochanges_requires_real_nodes_uid_result_and_unchanged_target(self):
        request = {"status":{"workflow":{"uid":"workflow-uid"},"intentHash":"intent-hash"}}
        target = {"metadata":{"uid":"target-uid","resourceVersion":"42"},"data":{"agent":"installed"}}
        context = {"needs_change":False,"target_uid":"target-uid","resource_version":"42"}
        workflow = {"metadata":{"uid":"workflow-uid"},"status":{"phase":"Succeeded","nodes":{
            "p":{"displayName":"prepare","phase":"Succeeded","outputs":{"parameters":[{"name":"context","value":json.dumps(context)}]}},
            "a":{"displayName":"authorize","phase":"Skipped"},"m":{"displayName":"apply","phase":"Skipped"},
            "v":{"displayName":"verify","phase":"Succeeded"}},"outputs":{"parameters":[{"name":"execution-result","value":json.dumps({"outcome":"NoChanges","intentHash":"intent-hash"})}]}}}
        assert_nochanges(request,workflow,target)
        for changed in [workflow | {"status":{"phase":"Succeeded","nodes":{}}}, workflow | {"metadata":{"uid":"wrong"}}]:
            with self.assertRaises(AssertionError):assert_nochanges(request,changed,target)
        with self.assertRaises(AssertionError):
            assert_nochanges(request,workflow,target | {"metadata":{"uid":"target-uid","resourceVersion":"43"}})

    def test_immutable_assertion_checks_actual_cel_message_and_preserved_spec(self):
        before = {"stackRef":{"uid":"same"}}
        response = subprocess.CompletedProcess([],1,"", "A submitted run request cannot be changed; create a different request.")
        assert_immutable_rejection(response,before,before)
        for result, after in [(subprocess.CompletedProcess([],0,"",""), before), (response, {"different":True}), (subprocess.CompletedProcess([],1,"","Forbidden"), before)]:
            with self.assertRaises(AssertionError): assert_immutable_rejection(result,before,after)

    def test_early_domain_refusal_requires_positive_failed_prepare_and_no_effect(self):
        request = {"status":{"phase":"Blocked","reason":"InvalidExecutionContract","workflow":{"uid":"wf"}}}
        workflow = {"metadata":{"uid":"wf"},"status":{"phase":"Failed","nodes":{"p":{"displayName":"prepare","phase":"Failed"}}}}
        target = {"metadata":{"uid":"target-uid","resourceVersion":"42"},"data":{"agent":"absent"}}
        assert_prepare_rejection(request,workflow,target,target)
        for broken, changed in [(workflow | {"status":{"phase":"Failed","nodes":{}}}, target), (workflow | {"status":{"phase":"Running","nodes":workflow["status"]["nodes"]}}, target), (workflow, {"data":{"agent":"installed"}})]:
            with self.assertRaises(AssertionError):assert_prepare_rejection(request,broken,target,changed)

    def test_absent_agent_does_not_hide_recreated_or_modified_target(self):
        request = {"status":{"phase":"Blocked","reason":"InvalidExecutionContract","workflow":{"uid":"wf"}}}
        workflow = {"metadata":{"uid":"wf"},"status":{"phase":"Failed","nodes":{"p":{"displayName":"prepare","phase":"Failed"}}}}
        before = {"metadata":{"uid":"original","resourceVersion":"42"},"data":{"agent":"absent"}}
        for after in [before | {"metadata":{"uid":"recreated","resourceVersion":"42"}}, before | {"metadata":{"uid":"original","resourceVersion":"43"}}, before | {"data":{"agent":"absent","other":"unexpected"}}]:
            with self.assertRaises(AssertionError):assert_prepare_rejection(request,workflow,before,after)

    def test_named_request_conflict_is_not_a_generic_client_error(self):
        from v050.profile import assert_conflict
        original = {"metadata":{"uid":"a"}, "spec":{"operation":"verify"}}
        reply = SimpleNamespace(returncode=5, stdout="", stderr="iacstack: Conflict: existing request payload or stack preconditions differ")
        assert_conflict(reply, original, original)
        for rc, error, after in [(2,reply.stderr,original),(5,"Forbidden",original),
                                 (5,reply.stderr,dict(original, spec={})),(5,reply.stderr,dict(original, metadata={"uid":"b"}))]:
            with self.assertRaises(AssertionError):
                assert_conflict(SimpleNamespace(returncode=rc, stdout="", stderr=error), original, after)

    def test_full_preserves_all_fifteen_before_features(self):
        baseline = run.CASES["full"]
        self.assertEqual(len(baseline), 15)
        self.assertEqual(len(set(baseline)), 15)
        selected = selected_cases(baseline, "full", "v050")
        self.assertEqual(selected[:-2], baseline)
        self.assertEqual(selected[-2:], COMPANIONS)
        self.assertEqual(selected_cases(run.CASES["smoke"], "smoke", "v050"), run.CASES["smoke"])

    def test_failure_still_runs_finally_cleanup_and_keeps_later_not_run(self):
        calls = []
        feature = SimpleNamespace(ondemand=Mock(side_effect=RuntimeError("bounded fixture failure")), observability=Mock())
        class FakeLab:
            namespace_created = True
            qualification = feature
            def setup(self): calls.append("setup")
            def pipeline(self, name): calls.append(name)
            def __getattr__(self, name): return lambda: calls.append(name.replace("_", "-"))
            def diagnostics(self): calls.append("diagnostics")
            def close(self): calls.append("cleanup")
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results.tsv"
            env = {"EKS_TEST_ENGINE": "terraform", "EKS_TEST_SUITE": "full", "EKS_QUALIFICATION_PROFILE": "v050", "EKS_PUBLIC_RESULTS": str(results)}
            with patch.dict(os.environ, env), patch.object(run, "Lab", FakeLab), patch.object(run.traceback, "print_exc"):
                self.assertEqual(run.main(), 1)
            self.assertEqual(calls[1:16], list(run.CASES["full"]))
            self.assertEqual(calls[-2:], ["diagnostics", "cleanup"])
            self.assertIn("terraform-v050-ondemand\tFAIL", results.read_text())
            self.assertIn("terraform-v050-observability\tNOT_RUN", results.read_text())
            self.assertIn("terraform-cleanup\tPASS", results.read_text())
            feature.observability.assert_not_called()

    def qualifier(self, directory):
        lab = SimpleNamespace(run_id="12345678-1-terraform", ns="iacstack-e2e-12345678-1-terraform", output=Path(directory))
        with patch.dict(os.environ, {"EKS_CANDIDATE_DIR": directory}): return Qualification(lab)

    def test_namespace_preexistence_and_changed_ownership_are_not_adopted(self):
        with tempfile.TemporaryDirectory() as tmp:
            q = self.qualifier(tmp)
            with patch("v050.profile.command", return_value=subprocess.CompletedProcess([], 0, json.dumps({"metadata":{"labels":{}}}), "")) as command:
                with self.assertRaisesRegex(AssertionError, "adopt"): q.namespace("day2-operations")
                self.assertEqual(command.call_count, 1)
            q.created = ["day2-operations"]
            q.get = Mock(return_value={"metadata": {"labels": {"iacstack.io/eks-test-run": "another-run"}}})
            q.k = Mock()
            with self.assertRaisesRegex(AssertionError, "cleanup incomplete"): q.close()
            q.k.assert_not_called()

    def test_alias_namespaces_are_created_before_chart_install_and_cleanup_owns_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            q = self.qualifier(tmp)
            source = Path(tmp) / "examples/day2-ondemand"
            source.mkdir(parents=True)
            (source / "controller-values.yaml").write_text('workflows: [{name: local-day2, namespace: day2-operations}]')
            calls = []
            def namespace(name):
                calls.append(("namespace",name));q.created.append(name)
            q.namespace = namespace
            values = {"controller":{"watchAllNamespaces":True}, "replicaCount":2, "workflows":[]}
            q.configure(values)
            def helm_install():
                self.assertTrue(all(alias["namespace"] in q.created for alias in values["workflows"]))
                calls.append(("helm", "install"))
            helm_install()
            self.assertEqual(calls, [("namespace","day2-operations"),("namespace","day2-targets"),("helm","install")])
            self.assertEqual(q.created, ["day2-operations","day2-targets"])

    def test_only_a_namespace_created_by_this_object_can_be_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            q = self.qualifier(tmp)
            owned = json.dumps({"metadata":{"labels":q.labels}})
            with patch("v050.profile.command", return_value=subprocess.CompletedProcess([],0,owned,"")) as command:
                with self.assertRaisesRegex(AssertionError,"adopt"):q.namespace("day2-operations")
                q.created.append("day2-operations")
                q.namespace("day2-operations")
                self.assertEqual(command.call_count,2)

    def test_workflows_stop_before_owned_target_namespace_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            q = self.qualifier(tmp);q.created = ["day2-operations", "day2-targets"]
            q.get = Mock(return_value={"metadata": {"labels": q.labels}})
            calls = []
            q.k = lambda *args, **kwargs: calls.append(args) or subprocess.CompletedProcess([], 0, "", "")
            q.close()
            stop = next(i for i,x in enumerate(calls) if x[:3] == ("day2-operations", "delete", "workflows"))
            target = next(i for i,x in enumerate(calls) if x[:4] == ("day2-targets", "delete", "namespace", "day2-targets"))
            self.assertLess(stop, target)

    def test_opt_in_observation_renders_only_local_bounded_receivers(self):
        with tempfile.TemporaryDirectory() as tmp:
            q = self.qualifier(tmp)
            assets = Path(tmp) / "examples/observability";assets.mkdir(parents=True)
            (assets / "prometheus-rules.yaml").write_text('groups: [{name: fixture, rules: [{alert: CandidateAlert, expr: "vector(0)"}]}]')
            (assets / "grafana-dashboard.json").write_text('{"uid":"fixture","panels":[]}')
            q.namespace = Mock();q.k = Mock();objects = []
            q.apply = lambda *docs: objects.extend(docs)
            with patch.object(observability, "forward", side_effect=RuntimeError("stop before HTTP")):
                with self.assertRaisesRegex(RuntimeError, "stop before HTTP"): observability.observe(q)
            services = [x for x in objects if x["kind"] == "Service"]
            self.assertEqual(len(services), 4)
            self.assertTrue(all(x["spec"]["type"] == "ClusterIP" for x in services))
            config = next(x for x in objects if x["kind"] == "ConfigMap" and x["metadata"]["name"] == "alertmanager-config")
            routing = yaml.safe_load(config["data"]["alertmanager.yaml"])
            self.assertEqual(routing["receivers"], [{"name":"local-only", "webhook_configs":[{"url":"http://receiver:8080/alerts", "send_resolved":True}]}])
            discovery = next(x for x in objects if x["kind"] == "Role")
            self.assertEqual(discovery["metadata"]["namespace"], q.lab.ns)
            self.assertEqual(discovery["rules"], [{"apiGroups":[""], "resources":["pods"], "verbs":["get","list","watch"]}])
            deployments = [x for x in objects if x["kind"] == "Deployment"]
            self.assertEqual(len(deployments), 4)
            self.assertTrue(all(x["spec"]["replicas"] == 1 for x in deployments))
            self.assertTrue(all("@sha256:" in x["spec"]["template"]["spec"]["containers"][0]["image"] for x in deployments))

if __name__ == "__main__": unittest.main()
