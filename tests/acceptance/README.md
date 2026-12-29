# Documentation consumer acceptance

This suite is separate from development E2E. It verifies the real consumer experience against the public Helm chart, release images, and GitHub Pages downloads. No GHCR credentials or source image builds are used. The PR check runs the Checkov plan-only exercise from repository assets; the manual workflow runs against the published site.

After publishing the release and matching documentation, choose **Actions → Documentation consumer acceptance → Run workflow**, set `version` to the published release, and enable `run_infracost` only after configuring the repository Actions secret `INFRACOST_CLI_AUTHENTICATION_TOKEN`. Infracost is otherwise skipped, not passed. The consumer matrix exercises both engines on independent disposable clusters.

| Tutorial | Acceptance |
| --- | --- |
| Getting started | Anonymous chart/image pulls, create and verify ConfigMap |
| Direct apply | Changed input and verified update |
| Manual approval | Published policy-free manual template: reject before mutation, change input, approve and verify |
| OPA governance | Published Kind OPA workflow: AutoApply and Deny; target checks. The regression suite separately covers RequireApproval. |
| Direct drift | Change the published quickstart ConfigMap out of band; verify DriftCheck restores the declared value |
| Checkov | Known encryption finding, explicit block, corrected plan passes that gate |
| Infracost | Authenticated scan and inspect for both plan sizes; inspect numerical estimates |

The final two are plan-only, not proof of full integration in Argo. Neither executes AWS apply. Infracost requires an account token; no token is sent to PR jobs. Full Argo review integrations, independent usability review and visual site inspection remain separate acceptance criteria. Consumer test diagnostics contain only the disposable example stack and workflows; do not use these scripts against production. On a local Linux/amd64 host with Docker, Kind, Helm, kubectl, curl and jq:

```bash
VERSION=v0.1.0-alpha.2 ENGINE=tofu bash tests/acceptance/consumer.sh
VERSION=v0.1.0-alpha.2 ENGINE=terraform bash tests/acceptance/consumer.sh
bash tests/acceptance/reviews.sh checkov
# With the authenticated Infracost CLI installed:
bash tests/acceptance/reviews.sh infracost
```

Check the job conclusions and diagnostics, not just the workflow build. The suite is initially unverified until the first successful run.

## Cluster coverage

Kind is a reproducible Kubernetes environment, not a product dependency. The automated consumer job intentionally creates and deletes only its own Kind cluster. Do not point it at an existing cluster. Repeat the documented Helm and tutorial commands in a separate authorized Kubernetes sandbox for distribution-level acceptance. EKS additionally needs an explicit AWS integration test covering workload identity, backend, network, state and cleanup. No EKS deployment is attempted by this workflow.

The EKS reference architecture uses separate S3 state and artifact storage with native state locking and workflow identity. Its acceptance must exercise artifact upload/download and exact saved-plan integrity without relying on a shared PVC. These cloud integrations are not validated by the Kind acceptance workflow.

## Local Ansible Runner checks

From the repository root, build the same image used by the Kind Ansible guide and run the offline checks. The build needs network access. The test container runs without a network or a Kubernetes cluster.

```bash
docker build -t iacstack-ansible-runner:0.8.5 - < examples/ansible-nginx/Dockerfile
bash tests/acceptance/ansible-runner.sh
```

The test runs the sample playbook, checks the event fields and failure path, and loads a local role, collection and Python package through the optional requirements files. It also verifies that changed dependency files stop the runner. Use the Kind Quickstart to test the approval, claim, NGINX response and drift cycle on each engine.
