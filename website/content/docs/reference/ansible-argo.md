---
title: "Ansible · Argo and Tekton"
description: "Runner, playbook, check, apply"
weight: 42
---

Follow [Kind + Ansible]({{< relref "/docs/getting-started/ansible-kind" >}}) for a complete example using Argo Workflows or Tekton Pipelines. Bring your own runner if preferred. The local playbook manages a page on the volume served by NGINX.

## Reference files

| File | Responsibility |
| --- | --- |
| [Dockerfile](https://github.com/iacstack/iac-stack-controller/blob/5123a9127b85f82a4cc05403095db8d275a4002f/examples/ansible-nginx/Dockerfile) | Builds a local image with Ansible Core, Git, jq and the 0.8.5 CLI. Add your collections and plugins at build time. |
| [playbook.yml](https://github.com/iacstack/iac-stack-controller/blob/5123a9127b85f82a4cc05403095db8d275a4002f/examples/ansible-nginx/playbook.yml) | Takes `inputs.message` and manages `/site/index.html` with `ansible.builtin.copy`. |
| [Ansible scripts](https://github.com/iacstack/iac-stack-controller/tree/5123a9127b85f82a4cc05403095db8d275a4002f/scripts/ansible) | Check source, revision and target. Run syntax check, check, apply and verification. |
| [Review adapters](https://github.com/iacstack/iac-stack-controller/tree/5123a9127b85f82a4cc05403095db8d275a4002f/scripts/runner) | Publish the engine-specific review. The example requires separate human approval and technical authorization. |

## Example contract

The trusted project uses an immutable Git revision, a `playbook.yml` for `localhost` and variables nested under `inputs`. The check step mounts the site volume read-only and writes only a local report at `/tmp/review.json`. The summary must be deterministic, include a boolean `changed` and identify the change without exposing private data.

An unchanged target yields `NoChanges`. When a change is needed the token binds revision, target, intent and summary. After approval the runner repeats the check, compares the token and obtains a claim. A changed prediction stops the apply. After writing it requires a fresh check with `changed: false` before reporting `Verified`.

Ansible check mode is a prediction. Review module support for `check_mode`. Allow only one writer per target. This example supports `apply` only, with no remote inventory or automatic removal.

## Other profiles

The [integration tutorial]({{< relref "/docs/tutorials/ansible" >}}) covers inventory and transport. The [Web Server lab]({{< relref "/docs/labs/web-server" >}}) uses a custom runner with SSM and removal. The [PR 177 proposal](https://github.com/iacstack/iac-stack-controller/tree/9934f6ea4be319b7f1429dfb18400f6f482bcba7/references/workflows/ansible/argo) is separate. At the linked revision it has technical authorization without a human approval step.
