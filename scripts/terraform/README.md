# Terraform example runner

Use these scripts with a trusted image or replace them with your own implementation of the [execution contract](../../docs/iacstack-execution-contract.md). The supplied image is optional. Install your own providers, plugins and tools as needed.

Check out `scripts/runner` and `scripts/terraform` at the same reviewed revision under `$WORK_DIR/tools`. Use a new shared workspace per run. The module selected by the stack lives under `$WORK_DIR/source`. Restrict writers to the trusted team.

* Supply the envelope in `INTENT`, the execution name in `WORKFLOW`, its UID in `IACSTACK_WORKFLOW_UID`, `IAC_TOOL=terraform` and the workspace in `WORK_DIR`.
* For `BACKEND=pvc`, mount the volume at `/state` and supply `STATE_PVC=namespace/claim`. Every intent input is a module variable. For `BACKEND=s3`, the sample uses Pod Identity, account_id, region and state_bucket. Only state_bucket is removed before passing the JSON variables to Terraform. Use a dedicated state prefix and a single writer.
* The [engine adapters](../runner) call plan.sh, which initializes and validates the module before saving the private plan. Argo publishes review text via an artifact. Tekton publishes it in an immutable Secret. apply.sh checks the revision and plan token, claims the grant and verifies the result. Set RESULT_PATH for Tekton.
* To add OPA, use a step with the shared workspace and a shell-enabled OPA image. Supply your own policy and JSON document and run `sh "$WORK_DIR/tools/scripts/terraform/opa.sh" /policy /input.json data.lab.allow`. The manual quickstarts do not install OPA.

After changing the scripts, pin the new commit in the workflows and update the digest of the **admitted** Tekton Pipeline.
