#!/usr/bin/env python3
"""Offline tests of the ordinary release gate; no credentials, cluster or registry."""
import importlib.util
from pathlib import Path
import copy
import tempfile
from types import SimpleNamespace
import unittest
import zipfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("gate", ROOT / ".github/ci/release-gate.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
S = {"candidateSHA": "a"*40, "candidateTree": "b"*40}
H = "c"*64
D = {t: "sha256:" + "d"*64 for t in g.TARGETS}
V = "v0.7.1"


class CapturedJobLogs(unittest.TestCase):
    def test_ansi_only_in_private_log_pipe(self):
        blocked = g.subprocess.CalledProcessError(1, ["gh"], stderr=b"pass --allow-escape-sequences")
        payload = b"\\x1b[32m[eks] engine=tofu case=setup status=PASS\\x1b[0m"
        with patch.object(g.subprocess, "check_output", side_effect=[blocked, payload]) as reader:
            self.assertEqual(g.github_read("actions/jobs/12/logs"), payload)
            first, second = reader.call_args_list
            self.assertNotIn("--allow-escape-sequences", first.args[0])
            self.assertEqual(second.args[0], first.args[0] + ["--allow-escape-sequences"])
            self.assertEqual(second.kwargs["stderr"], g.subprocess.PIPE)
        with patch.object(g.time, "sleep"), patch.object(g.subprocess, "check_output", side_effect=blocked) as reader:
            with self.assertRaisesRegex(ValueError, "evidence read failed"):
                g.github_read("actions/jobs/12")
            self.assertTrue(all("--allow-escape-sequences" not in call.args[0] for call in reader.call_args_list))


def fixture():
    q = [dict(id=f"{e}-{m}-{t}-lifecycle", environment=e, engine=m, tool=t, branch="test/eks" if e=="EKS" else "test/kind", event="workflow_dispatch", caseName="lifecycle", jobName="session")
         for e in ("Kind","EKS") for m in ("argo","tekton") for t in ("terraform","tofu")]
    a = [dict(id=f"{m}-{t}-install", engine=m, tool=t, mode="install")
         for m in ("argo", "tekton") for t in ("terraform", "tofu")]
    a += [dict(id=f"argo-{t}-upgrade", engine="argo", tool=t, mode="upgrade-rollback") for t in ("terraform","tofu")]
    scope = dict(S, schema=1, status="approved", gate="G1", version=V, previousVersion="v0.7.0",
                 distributionModel="free-self-hosted-no-linked-paid-service-support", qualification=q, acceptance=a)
    manifest = dict(version=V, source_sha=S["candidateSHA"], source_tree=S["candidateTree"], digests=D,
                    chart_archive_sha256=H, source_archive_sha256=H, source_oci_digest="sha256:"+H,
                    upstream_sources=dict(sha256=H, source_index_sha256=H))
    verified = dict(status="PASS", assertionsComplete=True, cleanupComplete=True, reportSHA256=H)
    rows = [dict(c, **verified, session="test-session", runID=123, runAttempt=1, jobID=456, jobName="session",
                 testedSHA=S["candidateSHA"]) for c in q]
    report = dict(S, schema=1, cases=rows, eksCleanup=[dict(verified, session="test-session", runID=124, runAttempt=1,
                                   jobID=457, jobName="session", testedSHA=S["candidateSHA"], branch="test/eks", event="workflow_dispatch")])
    common = dict(S, schema=1, version=V, manifestSHA256=H, status="PASS")
    accept = dict(common, cases=[dict(c, **verified, digests=D, previousVersion=scope["previousVersion"],
                                       identityPreserved=True, rollbackComplete=True) for c in a])
    security = dict(common, codeStatus="PASS", codeReportSHA256=H, images={
        t: dict(digest=D[t], status="PASS", critical=0, highFixable=0, reportSHA256=H) for t in g.TARGETS-{"chart"}})
    docs = dict(common, languages=["en", "pt-br"], contractReviewed=True, upgradeReviewed=True, reportSHA256=H)
    packet = dict(S, version=V, manifestSHA256=H, bundleIndexSHA256=H, scopeSHA256=H)
    review = dict(packet, schema=1, gate="G2", status="approved", unresolved=[], packetSHA256=H,
                  **{k: True for k in ("legalInputsReviewed", "actualPayloadAndNoticesReviewed",
                    "applicableUpstreamSourceVerified", "distributionModelUnchanged", "qualificationReviewed",
                    "acceptanceReviewed", "securityReviewed", "documentationReviewed", "approveSourceThenBinary")})
    return scope, manifest, report, accept, security, docs, packet, review


def eks_fixture(row, failed=False, cleanup=True):
    lines = [f"  EKS_OPERATION: test", f"  EKS_SESSION_ID: {row['session']}",
             f"  EKS_TEST_RUN_ID: {row['runID']}-{row['runAttempt']}", f"  EKS_CANDIDATE_SHA: {S['candidateSHA']}",
             f"  EKS_EXPECTED_CANDIDATE_TREE: {S['candidateTree']}", "  EKS_TEST_SUITE: tekton-native" if row["engine"] == "tekton" else "  EKS_TEST_SUITE: full",
             f"  EKS_TEST_ENGINE: {row['tool']}"]
    for name, status in (("setup","PASS"),(row["caseName"],"PASS"),("other-case","FAIL" if failed else "PASS"),("cleanup","PASS" if cleanup else "FAIL")):
        lines.extend([f"[eks] engine={row['tool']} case={name} status=START",f"[eks] engine={row['tool']} case={name} status={status} elapsed_s=1.0"])
    lines.extend([f"[eks] stage=suite-{row['tool']} status={'FAIL' if failed else 'PASS'} elapsed_s=4 exit={1 if failed else 0}",
                  "[eks] stage=restore-private-endpoint status=PASS elapsed_s=1 exit=0"])
    return "\n".join(lines)


class ReleaseGate(unittest.TestCase):
    def test_native_accept_receipt_survives_temporary_plugin_cleanup(self):
        for arch in g.CPUS:
            with self.subTest(arch=arch), tempfile.TemporaryDirectory() as root:
                folder = Path(root) / "v0.8.7" / S["candidateSHA"]
                args = SimpleNamespace(private=folder, candidate=ROOT, version="v0.8.7")
                platform = "linux/" + arch
                path = folder / "bundle/kubectl-plugin" / g.plugin["filename"]("v0.8.7", platform)
                path.parent.mkdir(parents=True)
                payload = b"fixture-" + arch.encode()
                with zipfile.ZipFile(path, "w") as archive:
                    archive.writestr("kubectl-iacstack", payload)
                g.write(folder / "producer.json", dict(producerRunID=12, producerAttempt=1))
                chart = folder / "bundle/chart.tgz"
                chart.write_bytes(b"chart")
                tools = Path(root) / "tools"
                tools.mkdir()
                (tools / "argo-workflows-2.0.20.tgz").write_bytes(b"argo")
                env = dict(GITHUB_RUN_ID="34", GITHUB_RUN_ATTEMPT="2")
                receipt = {}

                def exercise(command, *, env, cwd, check, stdout, stderr):
                    binary = Path(env["RUNNER_TEMP"]) / "kubectl-iacstack"
                    self.assertEqual(binary.read_bytes(), payload)
                    stdout.write(command[-1].encode() + b"\n")

                with patch.dict(g.plugin, verify_archive=lambda *args: None), patch.object(
                        g.subprocess, "run", side_effect=exercise):
                    g.native_accept(args, arch, S, env, receipt, {}, chart)
                self.assertFalse(Path(env["RUNNER_TEMP"]).exists())
                report = b"accept\noffline\nkind\n"
                self.assertEqual((folder / "reports" / g.digest(report)).read_bytes(), report)
                self.assertEqual(receipt, dict(platform=platform, nativeReportSHA256=g.digest(report),
                                               pluginSHA256=g.digest(payload), pluginArchiveSHA256=g.sha(path),
                                               acceptanceRunID=34, acceptanceAttempt=2))


    def test_exact_oci_config_and_scanner_pin(self):
        a,b,c = ("sha256:" + x*64 for x in ("a","b","c"))
        fake = {a[7:]: {"manifests":[{"digest":b,"platform":{"os":"linux","architecture":"amd64"}}]},
                b[7:]: {"config":{"digest":c}}, c[7:]: {"os":"linux","architecture":"amd64"}}
        with patch.object(g,"sha",side_effect=lambda p:p.name), patch.object(g,"read",side_effect=lambda p:fake[p.name]):
            self.assertEqual(g.linux_image_config(Path("."),a),c)
            fake[a[7:]]["manifests"].append(fake[a[7:]]["manifests"][0])
            with self.assertRaises(ValueError): g.linux_image_config(Path("."),a)
        with patch.object(Path,"read_text",return_value="TRIVY_VERSION: '0.76.2'\nTRIVY_SHA256: "+"a"*64):
            self.assertEqual(g.scanner_pin(Path(".")),("0.76.2","a"*64))
        with patch.object(Path,"read_text",return_value="TRIVY_VERSION: '0.76.2'"):
            with self.assertRaises(ValueError): g.scanner_pin(Path("."))

    def test_chart_crds_match_git_objects_and_published_baseline(self):
        import io
        import tarfile
        import tempfile
        root = "charts/iacstack-controller/crds"
        files = {path.name: path.read_bytes() for path in (ROOT / root).glob("*.yaml")}
        original = next(iter(files))
        baseline = "refs/tags/v1.0.0:" + root
        current = S["candidateSHA"] + ":" + root

        def show(args, cwd):
            self.assertEqual(args[:2], ["git", "show"])
            tree, name = args[2].rsplit("/", 1)
            self.assertIn(tree, (baseline, current))
            return files[name]

        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "test.tgz"
            def check(entries, prior=files):
                with tarfile.open(archive,"w:gz") as out:
                    for name, raw in entries:
                        item = tarfile.TarInfo("iacstack-controller/crds/" + name)
                        item.size = len(raw)
                        out.addfile(item, io.BytesIO(raw))
                refs = {current: files, baseline: prior}
                with patch.object(g, "git", side_effect=lambda *args: "\n".join(refs[args[-1]])), \
                        patch.object(g.subprocess, "check_output", side_effect=show):
                    return g.crd_inventory(ROOT, S["candidateSHA"], "v1.0.0", archive)
            inventory = check(files.items())
            self.assertEqual(inventory["crdNames"], inventory["previousCRDNames"])
            self.assertEqual(len(inventory["crdNames"]), len(files))
            self.assertEqual(len(check(files.items(), list(files)[:4])["previousCRDNames"]), 4)
            for entries in (list(files.items())[1:], list(files.items()) + [(original, files[original])],
                            {**files, original: files[original] + b"# changed"}.items()):
                with self.assertRaisesRegex(ValueError, "packaged CRD|Packaged CRD"):
                    check(entries)

    def test_exact_acceptance_cannot_substitute_rebuilt_bits(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            (base/"reports").mkdir()
            cli,chart=base/"acceptance-cli/iacstack",base/"bundle/iacstack-controller-0.7.3.tgz"
            cli.parent.mkdir()
            chart.parent.mkdir(exist_ok=True)
            cli.write_bytes(b"binary")
            chart.write_bytes(b"archive")
            manifest=dict(version="v0.7.3",chart_archive_sha256=g.sha(chart),digests=D)
            observed={f"kind{n}.iacstack.io":f"uid-{n}" for n in range(7)}
            inventory=dict(crdNames=sorted(observed),previousCRDNames=sorted(observed))
            inp=dict(S,**inventory,cli="/producer/cli",chart="/producer/chart",chartSHA256=g.sha(chart),cliSHA256=g.sha(cli),
                     images={k:dict(digest=v,config="sha256:"+H) for k,v in D.items()},manifestSHA256=H)
            g.write(base/"acceptance-inputs.json",inp)
            old=dict(uid="stack",lineage="lineage",stateSHA256=H)
            case=dict(id="compat",mode="upgrade-rollback",engine="argo",tool="terraform",digests=D,previousVersion="v1.0.0")
            rec=dict(case,inputsSHA256=g.sha(base/"acceptance-inputs.json"),manifestSHA256=H,ready=True,
                     crds=7,previousCRDs=7,cleanupComplete=True,rollbackReady=True,exitCode=0,
                     crdUIDs=observed,previousCRDUIDs=observed,rolledBackCRDUIDs=observed,restoredCRDUIDs=observed,
                     before=old,upgraded=old,rolledBack=old,restored=old,cliSHA256=g.sha(cli),
                     chartSHA256=g.sha(chart),observedConfigs={k:"sha256:"+H for k in D})
            def check(**changes):
                proof=dict(rec,**changes)
                sha=g.digest(g.encode(proof))
                (base/"reports"/sha).write_bytes(g.encode(proof))
                with patch.object(g,"linux_image_config",return_value="sha256:"+H):
                    g.check_acceptance_receipts(base,dict(cases=[dict(case,reportSHA256=sha)]),manifest,H,S,inventory)
            check()
            replaced = {**observed, "kind0.iacstack.io":"uid-new"}
            wrong = dict(observed)
            wrong["other.iacstack.io"] = wrong.pop("kind0.iacstack.io")
            for changes in (dict(rolledBack=dict(old,uid="other")), dict(cliSHA256=H),dict(crds=4),
                            dict(previousCRDs=4), dict(crdUIDs=wrong), dict(previousCRDUIDs=wrong),
                            dict(previousCRDUIDs=replaced), dict(rolledBackCRDUIDs=replaced), dict(restoredCRDUIDs=replaced),
                            dict(cleanupComplete=False),dict(observedConfigs={"controller":"other"})):
                with self.assertRaises(ValueError): check(**changes)
            cli.write_bytes(b"rebuilt")
            with self.assertRaises(ValueError): check()

    def test_squash_requires_trusted_review_pr_and_exact_git_tree(self):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=Test", "-c",
                    "user.email=local@example.invalid", *args], cwd=root, text=True).strip()
            git("init", "-q", "-b", "main")
            def commit(name, content):
                (root / name).write_text(content)
                git("add", name)
                git("commit", "-qm", name)
                return git("rev-parse", "HEAD")
            commit("go.mod", "module test")
            git("checkout", "-qb", "candidate")
            source = commit("controller.go", "frozen")
            tree = git("rev-parse", "HEAD^{tree}")
            git("checkout", "-q", "main")
            commit("AGENTS.md", "control")
            git("merge", "-q", "--squash", "candidate")
            git("commit", "-qm", "integrate")
            merged = git("rev-parse", "HEAD")
            current = commit("README.md", "release")
            data = dict(candidateSHA=source, candidateTree=tree, packetSHA256=H, version=V,
                        squashIntegration=dict(pr=1, sha=merged))
            repo = dict(full_name=g.REPO)
            pr = dict(merged=True,merge_commit_sha=merged,base=dict(ref="main",repo=repo),
                      head=dict(sha=source,repo=repo))
            def api(key):return pr if key=="pulls/1" else dict(status="diverged")
            def check(ref=current):g.integrated_product(root,data,ref,api)
            check()
            for bad in (dict(merged=False),dict(merge_commit_sha=current),dict(head=dict(sha=current,repo=repo))):
                with patch.dict(pr,bad),self.assertRaises(ValueError): check()
            with patch.dict(data,candidateTree=current),self.assertRaises(ValueError): check()
            with patch.dict(data,squashIntegration=None),self.assertRaises(ValueError): check()
            changed=commit("controller.go", "different")
            with self.assertRaises(ValueError): check(changed)

    def test_087_requires_native_scope_and_four_images(self):
        scope, manifest, *_ = fixture()
        scope.update(version="v0.8.7", previousVersion="v0.8.5",
                     platforms=["linux/amd64", "linux/arm64"], cliPlatforms=sorted(g.plugin["SUPPORTED"]),
                     cloudScope=dict(decision="out-of-scope", providerInputsChanged=False, reason="Distribution only"),
                     qualification=[case for case in scope["qualification"] if case["environment"] == "Kind"])
        g.scope_check(scope, "v0.8.7", S)
        for change in (dict(platforms=["linux/amd64"]), dict(previousVersion="v0.8.0"),
                       dict(cliPlatforms=["linux/amd64"]), dict(cloudScope={})):
            with self.assertRaises(ValueError):
                g.scope_check(dict(scope, **change), "v0.8.7", S)
        manifest.update(version="v0.8.7")
        with self.assertRaises(ValueError):
            g.manifest_check(manifest, "v0.8.7", S)
        manifest["digests"] = dict(manifest["digests"], **{"runner-ansible": "sha256:" + H})
        g.manifest_check(manifest, "v0.8.7", S)

    def test_generic_next_version(self):
        scope, manifest, report, accept, security, docs, packet, review = fixture()
        g.scope_check(scope,V,S)
        g.manifest_check(manifest,V,S)
        g.qualification(report,scope,S,Path("."),verify=lambda *a: None)
        g.packet_checks(accept,security,docs,scope,S,manifest,H)
        g.review_check(review,H,packet)

    def test_scope_approved_and_complete(self):
        for mutation in (lambda s: s.update(status="pending"),lambda s: s.update(version="v3.1.1"),
                         lambda s: s.update(candidateSHA="f"*40),
                         lambda s: s.update(distributionModel="paid"),
                         lambda s: s["qualification"].pop(),
                         lambda s: s["acceptance"].pop()):
            scope = fixture()[0]
            mutation(scope)
            with self.assertRaises(ValueError):
                g.scope_check(scope,V,S)

    def test_qualification_cases_invalid(self):
        for mutation in (lambda s: s["cases"].pop(), lambda s: s["cases"].append(s["cases"][0]),
                         lambda s: s["cases"][0].update(status="FAIL"),
                         lambda s: s["cases"][0].update(assertionsComplete=False),
                         lambda s: s.update(eksCleanup=[]),
                         lambda s: s["eksCleanup"][0].update(cleanupComplete=False)):
            scope, _, report, *_=fixture()
            mutation(report)
            with self.assertRaises(ValueError):
                g.qualification(report,scope,S,Path("."),verify=lambda *a: None)

    def test_remote_job_identity_and_failure(self):
        scope, _, report, *_ = fixture()
        row = report["cases"][0]
        run = dict(id=123, run_attempt=1, repository={"full_name":g.REPO}, head_repository={"full_name":g.REPO},
                   path=".github/workflows/iacstack-kind-e2e.yml",status="completed",conclusion="success",head_sha=S["candidateSHA"], head_branch=row["branch"], event=row["event"])
        job = dict(id=456, run_id=123, run_attempt=1, head_sha=S["candidateSHA"], name="session",
                   status="completed", conclusion="success")
        def api(p): return run if "/runs/" in p else job
        g.verified_job(Path("."),row,S,api,lambda *a: None)
        for field,value in (("conclusion","failure"),("run_attempt",2),("head_sha","f"*40),("head_branch","unreviewed"),("event","pull_request")):
            with patch.dict(run,{field:value}):
                with self.assertRaises(ValueError): g.verified_job(Path("."),row,S,api,lambda *a: None)
        with patch.dict(job,{"run_attempt":2}):
            with self.assertRaises(ValueError): g.verified_job(Path("."),row,S,api,lambda *a: None)

    def test_separate_eks_harness_pins_exact_candidate(self):
        _, _, report, *_ = fixture()
        row = next(r for r in report["cases"] if r["environment"] == "EKS")
        row["harnessSHA"] = "f"*40
        run = dict(id=123, run_attempt=1, repository={"full_name":g.REPO}, head_repository={"full_name":g.REPO},
                   path=".github/workflows/eks-homologation.yml",status="completed",conclusion="success",head_sha=row["harnessSHA"], head_branch=row["branch"], event=row["event"])
        job = dict(id=456, run_id=123, run_attempt=1, head_sha=row["harnessSHA"], name="session",
                   status="completed", conclusion="success", steps=[dict(name=name, conclusion="success") for name in ("Verify dispatch identity, branch, and inputs", "Verify candidate identity before contacting AWS", "Store private diagnostics and publish a sanitized status")])
        def api(p): return run if "/runs/" in p else job
        workflow = f"EKS_CANDIDATE_SHA: '{S['candidateSHA']}'\nEKS_EXPECTED_CANDIDATE_TREE: '{S['candidateTree']}'\npath: candidate-source\nenv.EKS_CANDIDATE_SHA\nrev-parse HEAD\nHEAD^{{tree}}\nEKS_CANDIDATE_DIR"
        with patch.object(g,"git",return_value=workflow):
            g.verified_job(Path("."),row,S,api,fetch_log=lambda _: eks_fixture(row),require_receipt=False)
        with patch.object(g,"git",return_value=workflow.replace(S["candidateTree"],"e"*40)):
            with self.assertRaises(ValueError):
                g.verified_job(Path("."),row,S,api,fetch_log=lambda _: eks_fixture(row),require_receipt=False)

    def test_partial_eks_pass_is_verified_directly_and_failed_case_retested(self):
        _, _, report, *_ = fixture()
        row = next(r for r in report["cases"] if r["environment"] == "EKS")
        log = eks_fixture(row, failed=True)
        proof = g.eks_log_proof(log,row,S,"failure")
        self.assertEqual(proof["failedOtherCases"],["other-case"])
        for altered in (log.replace(f"case={row['caseName']} status=PASS",f"case={row['caseName']} status=FAIL"),
                        log.replace(f"case={row['caseName']} status=PASS",f"case={row['caseName']} status=NOT_RUN"),
                        log+"\n"+f"[eks] engine={row['tool']} case={row['caseName']} status=PASS elapsed_s=1",
                        log.replace("case=cleanup status=PASS","case=cleanup status=FAIL"),
                        log.replace(row["session"],"wrong-session"), log.replace("EKS_OPERATION: test","EKS_OPERATION: down")):
            with self.assertRaises(ValueError):
                g.eks_log_proof(altered,row,S,"failure")
        with self.assertRaises(ValueError):
            g.eks_log_proof(log,dict(row,caseName="other-case"),S,"failure")
        with self.assertRaises(ValueError):
            g.eks_log_proof(log, row, S,"cancelled")

    def test_kind_local_uses_pinned_native_receipts(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            (root/"reports").mkdir()
            scope=dict(environment="Kind",engine="tekton",scenarios=["direct"],testedSHA="e"*40)
            row=dict(testedSHA=scope["testedSHA"],tool="tofu")
            raw=dict(product=row["testedSHA"],tool="tofu",engine="tekton",schema=1,cluster="lab",
                     cleanup='Deleted nodes: ["lab-control-plane"]',cases={"direct":"PASS tofu direct 12.5"},
                     native=[dict(uid="uid",children=[dict(kind="TaskRun"),dict(kind="CustomRun")])])
            def record():
                key=g.digest(g.encode(raw))
                scope["reportSHA256"]=row["reportSHA256"]=key
                (root/"reports"/key).write_bytes(g.encode(raw))
            def check(diff="README.md"):
                with patch.object(g,"git",return_value=diff):
                    g.local_kind(root,root,scope,row,S)
            record()
            check()
            with self.assertRaises(ValueError): check("internal/engine.go")
            with patch.dict(row,reportSHA256="0"*64),self.assertRaises(ValueError): check()
            for changes in (dict(cleanup=""),dict(cases={}),dict(product="a"*40),dict(native=[]),
                            dict(cases={"direct":"PASS terraform direct 12.5"})):
                with patch.dict(raw,changes),self.assertRaises(ValueError):
                    record()
                    check()

    def test_eks_down_needs_actual_down_and_absence(self):
        _, _, report, *_=fixture()
        row=dict(report["eksCleanup"][0], cleanupOperation=True)
        log="\n".join(["  EKS_OPERATION: down",f"  EKS_SESSION_ID: {row['session']}",
                      f"  EKS_TEST_RUN_ID: {row['runID']}-{row['runAttempt']}",
                      f"  EKS_CANDIDATE_SHA: {S['candidateSHA']}", f"  EKS_EXPECTED_CANDIDATE_TREE: {S['candidateTree']}",
                      *[f"[eks] stage={name} status=PASS elapsed_s=1 exit=0" for name in
                        ("verify-session","inventory-owned-resources","cloudformation-delete","cloudformation-wait-delete","verify-cluster-absent","verify-owned-compute-network-absent","cleanup-transient-workspace")]])
        self.assertTrue(g.eks_log_proof(log,row,S,"success")["cleanupComplete"])
        row.update(environment="EKS")
        run=dict(id=row["runID"],run_attempt=1,repository={"full_name":g.REPO},head_repository={"full_name":g.REPO},
                 path=".github/workflows/eks-homologation.yml",status="completed",conclusion="success",
                 head_sha=S["candidateSHA"],head_branch=row["branch"],event=row["event"])
        job=dict(id=row["jobID"],run_id=row["runID"],run_attempt=1,head_sha=S["candidateSHA"],name="session",
                 status="completed",conclusion="success",steps=[dict(name=name,conclusion="success") for name in
                 ("Verify dispatch identity, branch, and inputs","Store private diagnostics and publish a sanitized status",
                  "Verify actual account, session role and protected OIDC trust","Execute requested session operation")])
        job["steps"].append(dict(name="Verify candidate identity before contacting AWS",conclusion="skipped"))
        def check(raw,case=row):
            return g.verified_job(Path("."),case,S,lambda p:run if "/runs/" in p else job,
                                  fetch_log=lambda _:raw,require_receipt=False)
        self.assertEqual(check(log)["inventoryMode"],"owned")
        with self.assertRaises(ValueError):
            check(log,dict(row,cleanupOperation=False))
        for bad in (log.replace("inventory-owned-resources","other"),log.replace("OPERATION: down","OPERATION: test"),
                    log.replace(row["session"],"foreign")):
            with self.assertRaises(ValueError):
                check(bad)
        for step in job["steps"]:
            with patch.dict(step,conclusion="failure"), self.assertRaises(ValueError):
                check(log)
        for altered in (log.replace("OPERATION: down","OPERATION: test"),
                        log.replace("verify-cluster-absent status=PASS","verify-cluster-absent status=FAIL")):
            with self.assertRaises(ValueError): g.eks_log_proof(altered,row,S,"success")

    def test_exact_source_or_harness_only(self):
        g.source_correspondence(Path("."),S["candidateSHA"],S["candidateSHA"])
        with patch.object(g.subprocess,"check_output",return_value=b"tests/e2e/fixture.py\0.github/workflows/eks-homologation.yml\0"):
            g.source_correspondence(Path("."),S["candidateSHA"],"f"*40)
        for name in (b"internal/controller/controller.go\0",b"Dockerfile\0",b"go.sum\0",b"new-unknown-file\0"):
            with patch.object(g.subprocess,"check_output",return_value=name):
                with self.assertRaises(ValueError):
                    g.source_correspondence(Path("."),S["candidateSHA"],"f"*40)

    def test_artifact_acceptance_and_security(self):
        for mutation in (lambda a,s,d: a["cases"][0].update(digests={}),
                         lambda a,s,d: a["cases"][-1].update(rollbackComplete=False),
                         lambda a,s,d: a.update(manifestSHA256="f"*64),
                         lambda a,s,d: s["images"]["controller"].update(highFixable=1),
                         lambda a,s,d: s["images"].pop("controller"),
                         lambda a,s,d: d.update(contractReviewed=False)):
            scope, manifest, _, accept, security, docs, *_ = fixture()
            mutation(accept,security,docs)
            with self.assertRaises(ValueError):
                g.packet_checks(accept,security,docs,scope,S,manifest,H)

    def test_no_premature_publication_and_g2_binding(self):
        for field,value in (("status","pending"),("approveSourceThenBinary",False),("legalInputsReviewed",False),
                            ("actualPayloadAndNoticesReviewed",False),("unresolved",["source unresolved"]),
                            ("candidateTree","f"*40),("packetSHA256","f"*64),("bundleIndexSHA256","f"*64),
                            ("scopeSHA256","f"*64),("manifestSHA256","f"*64)):
            *_, packet, review = fixture()
            review[field] = value
            with self.assertRaises(ValueError): g.review_check(review,H,packet)
        # Actual orchestrator refuses approval before promotion call.
        # The only registry write entry is promote; all other phases are read-only/private.
        import inspect
        main = inspect.getsource(g.main)
        self.assertLess(main.index("review_check(review, h, data)"),main.index("promote(args, approval, approved_main)"))
        promote = inspect.getsource(g.promote)
        self.assertLess(promote.index("integrated_product("), promote.index("transfer_verified("))
        transfer = inspect.getsource(g.transfer_verified)
        self.assertLess(transfer.index("helper.verify(manifest_path"), transfer.index('"oras", "cp"'))
        self.assertNotIn("upload-artifact", inspect.getsource(g.stage))


if __name__ == "__main__":
    unittest.main()
