# Existing GitHub Actions pipeline

Illustrative diff for a controlled migration. Record the previous owner, repository and commit, tool and runner digest, backend identifier, workspace, lineage fingerprint, last serial and previous run ID privately. Retain only opaque correlation IDs in exports.

```diff
-  deploy:
-    runs-on: ubuntu-latest
-    steps:
-      - run: terraform apply reviewed.plan
+  verify-contract:
+    runs-on: ubuntu-latest
+    steps:
+      # Keep the existing pinned checkout and CLI installation.
+      - run: iacstack contract validate workflow.yaml --output json
```

1. Compare source and tool pins. Preserve the module and state backend. Validate the integration in read-only mode. If the plan proposes recreation, stop.
2. Freeze the prior writer and drain jobs. Inspect lock ownership, the final receipt, serial, lineage and actual resource. A pending apply blocks transfer.
3. Register under OnDemand with Retain. Verify Idle, then request one separately reviewed operation with a fenced writer. Require the exact saved plan digest, state identity and target before claim. Compare the final state and resource and run a fresh inspection.
4. To return, stop the new writer and drain it. Resolve every open receipt and exclude concurrent leases. Recheck state and target before reinstating the earlier authority. Never force unlock, restore stale state or replay an unknown effect.

The concurrency test in test_kit.py models two namespaces competing for state and a VM. Losing an epoch invalidates the old writer. A real backend must enforce fencing at the point of mutation. Where that guarantee is absent, allow one owner only.

The test_handover module transfers ownership of a provider-free local Terraform and OpenTofu state to a second session and back. It checks lineage, serial, resources, source and an empty plan. The previous epoch cannot reserve the target after transfer. An open receipt blocks return. This test keeps the same local backend and exercises a single-host lock. It cannot attest a remote lock, cloud resource or GitHub Actions deployment.
