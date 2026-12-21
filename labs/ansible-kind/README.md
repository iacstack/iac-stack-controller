# First Nginx with Ansible on Kind

IaC Stack starts an Argo Workflow; Ansible creates the ConfigMap that contains
a web page. Nginx mounts it and serves it over HTTP. That's the entire first
exercise. Everything runs in a disposable local Kind cluster with the
published IaC Stack v0.3.0. No cloud account, EC2, SSH, or Terraform apply.

[Leia em português](README.pt-BR.md)

## 1. Get the lab

Have Docker running and accessible to your user, plus Git, Python 3 with
`venv`, Kind, kubectl and Helm on `PATH`. The first run downloads the
Kubernetes and application images, two Helm charts and Python libraries,
so it needs network access. Those prerequisites must already be installed;
the lab itself uses no `sudo`, doesn't install OS packages, and doesn't
need your existing kubeconfig.

```bash
git clone --depth 1 --branch lab/ansible-kind \
  https://github.com/iacstack/iac-stack-controller.git iacstack-ansible-lab
cd iacstack-ansible-lab
python3 -m venv .venv
. .venv/bin/activate
python -m pip install PyYAML==6.0.3
```

Use the clone rather than downloading a ZIP or copying a single file: the
lab records its Git revision in the IaCStack and reuses the repository's
Kind and Argo test helpers.

## 2. Serve your first page

```bash
python labs/ansible-kind/run.py
```

Look for `PASS create` and `PASS HTTP contains managed-by-ansible`. The
script creates an isolated kubeconfig, installs Argo and the published
controller, and submits an IaCStack in `platform-system`. Argo runs
[the playbook](playbook.yaml) with its own ServiceAccount in `argo-workflows`.
The playbook creates the ConfigMap; the lab starts the Nginx Deployment and
checks the HTTP response from inside the Pod. The default run removes the
cluster when it exits.

To see the page in your own browser, repeat with `--keep-cluster`. Use the
printed `kubectl port-forward` command and open `http://127.0.0.1:8080`.
The forward binds to loopback only. Stop it with Ctrl+C, then run the
printed `kind delete cluster` command. The isolated kubeconfig is local,
not a file to share.

## 3. Optional: repair drift, then prove the repeat is a no-op

```bash
python labs/ansible-kind/run.py --profile full
```

This starts a fresh cluster and repeats the first exercise. Then it changes
the page and confirms HTTP serves `manually-drifted`. An
`IaCStackReconcileRequest` asks Argo and Ansible to restore the intended page.
Look for `PASS repair`, then `PASS noop` on the next request. The test
checks that Nginx serves the restored content without restarting, and that
the last run leaves the ConfigMap's Kubernetes resource version unchanged.

## Scope and troubleshooting

- Flags: `--release v0.3.0` (default) selects an exact published stable version;
  `--diagnostics ./lab-logs` chooses where to keep failure diagnostics. Try
  `--help` for the complete interface. The v0.2.0 compatibility run remains
  [available as prior evidence](https://github.com/iacstack/iac-stack-controller/actions/runs/50630753045).
- This lab uses a workflow alias authorized **without approval**, scoped to
  the disposable ConfigMap example. The runner can create ConfigMaps in its
  workflow namespace, but can get and patch only this named ConfigMap. The
  harness checks that the runner cannot create ConfigMaps across namespaces or
  create Secrets. Don't copy the example's approval settings into a shared
  workflow.
- If nothing runs, confirm Docker is up and Kind, kubectl and Helm are on
  `PATH`. If the workflow fails, the command prints a short Pod log and
  writes stack, Argo and event diagnostics for the disposable cluster.
  Don't publish kubeconfig or credentials. No cloud validation is implied.
