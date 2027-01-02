---
title: "Ansible · Argo and Tekton"
description: "Runner, playbook, check, apply"
weight: 42
---

Follow [Kind + Ansible]({{< relref "/docs/getting-started/ansible-kind" >}}) for a complete example using Argo Workflows or Tekton Pipelines. Bring your own runner if preferred. The local playbook manages a page on the volume served by NGINX.

## Reference files

| File | Responsibility |
| --- | --- |
| [Dockerfile](https://github.com/iacstack/iac-stack-controller/blob/daa025414ec68fb51ab88b837c9263c28aa75b81/examples/ansible-nginx/Dockerfile.092) | Uses the [project lock file](https://github.com/iacstack/iac-stack-controller/blob/e458ac07a136b4e1b9da9a6b3f597e9683edd2a0/licensing/native/ansible.lock) to install Ansible Runner 2.4.3 and Core 2.21.7 alongside the 0.9.2 CLI. |
| [playbook.yml](https://github.com/iacstack/iac-stack-controller/blob/fd0e102696a45594bf64928359b0e491782e6b8e/examples/ansible-nginx/playbook.yml) | Takes `inputs.message` and manages `/site/index.html` with `ansible.builtin.copy`. |
| [Ansible scripts](https://github.com/iacstack/iac-stack-controller/tree/fd0e102696a45594bf64928359b0e491782e6b8e/scripts/ansible) | Check source, revision and target. Run syntax check, check, apply and verification. |
| [Review adapters](https://github.com/iacstack/iac-stack-controller/tree/fd0e102696a45594bf64928359b0e491782e6b8e/scripts/runner) | Publish the engine-specific review. The example requires separate human approval and technical authorization. |

## Project dependencies {#requirements}

The image provides Ansible Runner and Core. The planning step checks out the project at `spec.sourceRef.path` and calls [runner.py](https://github.com/iacstack/iac-stack-controller/blob/fd0e102696a45594bf64928359b0e491782e6b8e/scripts/ansible/runner.py). You can supply two optional files alongside `playbook.yml`.

| File | Content | Installation |
| --- | --- | --- |
| `requirements.yml` | Lists of `collections` and/or `roles` | `ansible-galaxy` installs each group into a separate directory. |
| `requirements.txt` | Python libraries such as a module's SDK | `pip` installs packages into a workspace directory. |

Naming a module in a playbook does not trigger a download. Pin project versions and install system and transport tools in the image. The NGINX example only uses built-in modules.

Use trusted projects and package sources. Installation and check mode can run code before approval. The runner prepares files once per attempt, rejects symbolic links in installed dependencies and checks the digest before each phase. Apply reuses the same workspace files.

## Runner events {#events}

The script uses the [Ansible Runner Python API](https://docs.ansible.com/projects/runner/en/latest/python_interface/) to validate syntax, predict a change, repeat the prediction, apply and verify. Pod output includes JSON lines with the phase, event, counter and change flag. Each completed phase reports `status`, `rc` and `duration_ms`.

The callback selects only metadata. It omits arguments, task result contents and full Runner output. Raw files stay in a private temporary directory in the Pod. Use cluster log collection for retention. See the [Quickstart]({{< relref "/docs/getting-started/ansible-kind" >}}#verified) for log commands. The separate approval summary must contain only deterministic, public data.

## Example contract

The trusted project uses an immutable Git revision, a `playbook.yml` for `localhost` and variables nested under `inputs`. The check step mounts the site volume read-only and writes a local report at `/tmp/review.json`. The summary must be deterministic, include a boolean `changed` and identify the change without exposing private data.

An unchanged target yields `NoChanges`. When a change is needed the token binds revision, target, intent, dependencies and summary. After approval the runner repeats the check, compares the token and obtains a claim. A changed prediction stops the apply. After writing it requires a fresh check with `changed: false` before reporting `Verified`.

Ansible check mode is a prediction. Review module support for `check_mode`. Allow only one writer per target. This example supports `apply` only, with no remote inventory or automatic removal.

## Other profiles

The [integration tutorial]({{< relref "/docs/tutorials/ansible" >}}) covers inventory and transport. The [Web Server lab]({{< relref "/docs/labs/web-server" >}}) uses a custom runner with SSM and removal. The [PR 177 proposal](https://github.com/iacstack/iac-stack-controller/tree/9934f6ea4be319b7f1429dfb18400f6f482bcba7/references/workflows/ansible/argo) is separate. At the linked revision it has technical authorization without a human approval step.
