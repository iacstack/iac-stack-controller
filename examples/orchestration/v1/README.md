# Orchestration lab v1

Development examples for local evaluation. A clean inspection is the only positive outcome of the sample runner. It has no cluster client, claim, approval, write permission or production trust anchor.

## Start here

From the repository root, with Go and Python 3, use an empty directory for the binary.

```sh
lab=$(mktemp -d)
go build -mod=readonly -o "$lab/iacstack" ./cmd/iacstack
export PATH="$lab:$PATH"
iacstack contract validate examples/typed-inputs/argo.yaml --output json
iacstack contract test examples/typed-inputs/tekton.yaml --case C09 --output json
cd examples/orchestration/v1
python3 -B -m unittest -v test_kit test_integrations test_measure
```

Check the exit code and proof level. Code 2 means invalid input, 5 operational failure and 6 insufficient evidence. Offline contract checks use no network, shell or engine. The [separate opt-in lab mode](cluster.md) is limited to enrolled plan-only fixtures. The separate tests invoke installed tools. Missing optional executables produce skips. The local module has no provider or backend. Terraform and OpenTofu use separate temporary directories. Ansible uses only localhost, a temporary marker and two passes. Shell writes one temporary setting. The tests remove the working directories on exit. Remove the local CLI when finished.

Edit [the on-demand stack](../../day2-ondemand/stack.yaml) at spec.inputs.instance_id and operation for the existing local example. Keep its allowlist and Retain. Registration should leave it Idle. Use the paired [workflow](../../day2-ondemand/workflow.yaml) and [instructions](../../day2-ondemand/README.md) only after reviewing its local permissions. Check the request UID, generation, native UID and closure. Lost response requires a read of the exact request, including its spec. Stop on uncertain effect.

## Adapt a step

Each entry in [recipes.json](recipes.json) has action, opaque target, expected observation and allowed scope in that order. The version is the hash of the entry. [runner.py](runner.py) accepts one exact synthetic request per recipe. Replace read_back with a bounded team reader. Keep values as data. A missing observation fails even after a zero exit. The Python example uses a fixed ASCII-only domain and cannot canonicalize arbitrary production inputs. The controller CLI handles intent, resolve, progress, approval, authorization and result for general runners. Supply an immutable image digest before registration. The local typed examples use development images with pull disabled. Their source hashes in [sources.json](sources.json) cover files only.

| Recipe | Local evidence | Before enabling writes |
|---|---|---|
| Terraform | Provider-free typed plan and readback | Match backend, workspace, lineage, reviewed saved plan and exclusive lock |
| OpenTofu | Same module, isolated plan and readback | Match immutable source and binding, reject unexpected replacements |
| Ansible | Local marker, readback and second run | Allowlisted private inventory, reachable host and independent service health |
| Shell | Fixed configure and inspect commands | Bounded target, readback after action, stop on mismatch |
| AWS CLI | Synthetic account, region, enrollment and VM identity | Dedicated test account and region, enrollment tag, exact instance and initial power state |
| Azure CLI | Synthetic tenant, subscription, group and VM identity | Dedicated tenant, subscription, group, exact VM and initial power state |
| Custom | Versioned intent and independent observation | Reviewed version, exact target, attempt-scoped deduplication and recovery |

Cloud cases are synthetic. For each engine keep provider evidence separate. A future permitted exercise must observe the initial state, authorize one action, read it back, restore the initial state under independent authorization and record cleanup. Unreachable or stale observations stop the exercise. No cloud commands are installed here.

The two engine envelopes are compared for each recipe. [Argo](../../typed-inputs/argo.yaml) and [Tekton](../../typed-inputs/tekton.yaml) are plan-only examples. Use the [composable examples](../../composable-pipeline/README.md) to compare direct, manual and conditional paths. The sample direct profile disables technical authorization. A direct policy can still require a claim. Never infer authority from the route name.

## Protection and recovery

| Profile | Decision | Writer and evidence |
|---|---|---|
| Inspection | Dedicated check capability or plan-only contract | Read-only identity, no write grant. A zero exit alone proves nothing |
| Direct, governed | Policy allows the exact proposal | Separate authorization and successful claim before mutation |
| Manual | Current pending review and independent decision | Same technical claim after re-reading identity and eligibility |
| Conditional | Deny, review or automatic path from policy | Deny on missing or conflicting evidence. No fallback from failed policy |
| Legacy without claim | Explicit trust in the registered workflow | Report missing enforcement. Keep out of governed targets |

Keep the reviewer separate from the runner. Pin proposal, target, version, action, attempt and postcondition. Examples include certificate rotation and active version, agent installation and health, restart and new instance, package update and version, recovery and functional probe, VM stop and power state. Preserve the same attempt after a lost response. Confirm terminal closure and check the target before retrying. Report auxiliary failures separately. A notification failure never authorizes another apply.

[events/translate.py](events/translate.py) takes a principal already authenticated by the caller. Preconfigure routes on the server. The sample creates Check requests only. The local rate cap is separate from the controller queue. A received UID proves request creation only. [evidence/export.py](evidence/export.py) advances a checkpoint after sink acknowledgment. Its local database is a fixture. It lacks a durable watch, identity attestation and production storage controls.

See [migration](migration.md) and the [evaluation protocol](evaluation.md) for handover, coverage, operating costs and adoption measurements.
