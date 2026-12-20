# Ansible + Nginx on Kind (IaC Stack v0.2.0 baseline)

This separate lab uses the public IaC Stack release, Argo Workflows and an actual
Ansible playbook, not Terraform state and not a VM. The runner only copies the
IaC Stack contract CLI from the published runner image; it does not copy or
execute an IaC engine. No AWS, EKS, SSH, credentials, or public endpoints.

The IaCStack CR lives in `platform-system`. Its explicitly registered Argo alias
uses a dedicated ServiceAccount in `argo-workflows`. Ansible talks to the
Kubernetes API in that namespace; it can create ConfigMaps only there, and can
get/patch only the demo ConfigMap. It cannot write elsewhere or create Secrets.
This disposable demo deliberately disables approval for its workflow; it does
not modify controller defaults or change a shared installation.

The lab fails unless it proves all three:

1. With no ConfigMap present, the stack starts Argo and Ansible creates the
   page. The fixture then starts Nginx, which mounts the ConfigMap and serves it.
2. The test manually edits the ConfigMap and verifies the drift over HTTP.
   An IaCStackReconcileRequest runs Ansible again. It restores the page in place.
   Nginx serves the corrected page without replacing or restarting its Pod.
3. Another reconciliation on the same intent returns `NoChanges`, the Ansible
   recap reports `changed=0`, and the API confirms the ConfigMap resourceVersion
   and Nginx Pod identity did not change.

## Run

Prerequisites: Python with PyYAML, Docker, Kind, kubectl, Helm, Git and registry
access. From a checkout of this branch:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install PyYAML==6.0.3
python labs/ansible-kind/run.py --release v0.2.0 --diagnostics /tmp/iacstack-ansible-diag
```

The dedicated GitHub Actions workflow runs on changes to this lab. Where the
workflow is registered for manual dispatch, pass the `release` input with an
exact published version. The same local command takes `--release v0.3.0`
after that version is published; `latest` and candidate tags are rejected.
Passing v0.2.0 does not imply validation on newer versions. The lab pins the
baseline Helm OCI digest and checks chart/app version for every run.

The temporary Kind cluster is removed on exit. Failure diagnostics contain
only lab objects, events and logs; credentials and kubeconfig are excluded
from CI artifacts. No release or image is published by this workflow.
