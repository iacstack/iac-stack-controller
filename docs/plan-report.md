# Add a plan report to your pipeline

In the same runner that creates the saved plan, use the same engine to show it.
This does not change the controller, the plan log, or the file used by apply.

```bash
set -euo pipefail
terraform plan -out=tfplan
terraform show -json tfplan | iacstack report plan --output plan.html
```

For OpenTofu, use `tofu` in both commands. If your pipeline already saves a plan,
add only the second command with your existing plan path. Without `--output`, the
command writes HTML to stdout. It reads Terraform/OpenTofu plan JSON 1.x from
stdin, up to 32 MiB, and does not need an IaCStack or Kubernetes credentials.

In Argo, declare the generated file as an output artifact on the plan template,
using its absolute path inside the runner and your configured artifact repository:

```yaml
outputs:
  artifacts:
    - name: plan-review
      path: /work/plan.html
```

Keep the working directory and output path consistent. Publish only the HTML as
a review artifact; do not publish or log the raw JSON. The compact summary shows
action counts and groups logical resource names. It omits instance keys and
attribute values; use the normal plan log to review the full diff. Keep the
original saved plan in the protected execution workspace for the actual apply.

The published v0.5.0 Terraform and OpenTofu runner images include this command. If you use a custom runner, include a matching version of the `iacstack` CLI.
