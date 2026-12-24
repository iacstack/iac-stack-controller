#!/usr/bin/env python3
"""Offline tests of the ordinary release gate; no credentials, cluster or registry."""
import importlib.util
from pathlib import Path
import copy
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("gate", ROOT / ".github/ci/release-gate.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
S = {"candidateSHA": "a"*40, "candidateTree": "b"*40}
H = "c"*64
D = {t: "sha256:" + "d"*64 for t in g.TARGETS}
V = "v3.2.1"


def fixture():
    q = [dict(id=f"{e}-{m}-{t}-lifecycle", environment=e, engine=m, tool=t, branch="test/eks" if e=="EKS" else "test/kind", event="workflow_dispatch", caseName="lifecycle", jobName="session")
         for e in ("Kind","EKS") for m in ("argo","tekton") for t in ("terraform","tofu")]
    a = [dict(id=f"{m}-{t}-install", engine=m, tool=t, mode="install")
         for m in ("argo", "tekton") for t in ("terraform", "tofu")]
    a += [dict(id=f"argo-{t}-upgrade", engine="argo", tool=t, mode="upgrade-rollback") for t in ("terraform","tofu")]
    scope = dict(S, schema=1, status="approved", gate="G1", version=V, previousVersion="v3.2.0",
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

    def test_eks_down_needs_actual_down_and_absence(self):
        _, _, report, *_=fixture()
        row=dict(report["eksCleanup"][0], cleanupOperation=True)
        log="\n".join(["  EKS_OPERATION: down",f"  EKS_SESSION_ID: {row['session']}",
                      f"  EKS_TEST_RUN_ID: {row['runID']}-{row['runAttempt']}",
                      f"  EKS_CANDIDATE_SHA: {S['candidateSHA']}", f"  EKS_EXPECTED_CANDIDATE_TREE: {S['candidateTree']}",
                      *[f"[eks] stage={name} status=PASS elapsed_s=1 exit=0" for name in
                        ("verify-session","verify-cluster-absent","verify-owned-compute-network-absent","cleanup-transient-workspace")]])
        self.assertTrue(g.eks_log_proof(log,row,S,"success")["cleanupComplete"])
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
        self.assertLess(promote.index("helper.verify(manifest_path"),promote.index('"oras", "cp"'))
        self.assertNotIn("upload-artifact", inspect.getsource(g.stage))


if __name__ == "__main__":
    unittest.main()
