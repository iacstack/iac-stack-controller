# Terraform runner scripts

Check out this directory at a reviewed commit in the execution workspace.
Keep the checkout separate from the module selected by the stack. Use a fresh
workspace for each run. Only trusted users should choose modules or edit it.

* Set `WORK_DIR` to the shared workspace and `BACKEND` to `pvc` or `s3`.
  Set `STATE_PVC` to the namespace/claim for the volume mounted at `/state`
  with PVC. For S3 use Pod Identity and supply `account_id`, `region` and
  `state_bucket` in the intent. Only `state_bucket` is stripped from inputs.
* Pass the controller's `INTENT`, `WORKFLOW` and `IACSTACK_WORKFLOW_UID` to
  the runner. Run `bash argo/plan.sh` or `bash tekton/plan.sh`. Each adapter
  sources `plan.sh`, which loads the context, checks out the requested module,
  runs `validate.sh` and saves a binary plan. The adapter publishes the review.
* Argo uses `argo/review.sh` and `authorization.sh` with the manual decision.
  Tekton uses `tekton/publish.sh`, `tekton/signal.sh` and the approval gate.
  Pass the approved `TOKEN` to `bash apply.sh`; set `RESULT_PATH` for a Tekton result.
  Apply checks the revision, binding and plan, claims authorization and verifies the result.

To add a policy step in an image with a shell and OPA, mount the same workspace
and provide your policy and JSON input. For example, run
`sh "$WORK_DIR/tools/scripts/terraform/opa.sh" /policy /input.json data.lab.allow`.
An undefined or false rule fails the step. The quickstarts use manual approval
and do not install OPA. Add other scripts to the same directory, review the new
commit, update the checkout SHA and refresh the admitted Tekton Pipeline digest.
