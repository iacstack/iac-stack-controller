# Beta API migration guide

**[0.8.7 release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.7).** The earlier 0.8.5 baseline requires path and rejects dot. A beta API does not imply v1 stability.

### Contract and migration

| Field | Behavior |
|---|---|
| sourceRef.repository and path | Repository is required. Omit path or use dot for root. Keep existing module subdirectories. |
| workflowRef and pipelineRef | Same authorized name and profile. Supply at most one. An explicit name is required without a static default. Generators emit workflowRef. |
| inputs and inputRefs | Typed JSON. Local references require a declared dependency, provenance and freshness. |
| outputs | Only declared and verified public values. |
| executionData | Bounded informative evidence. It never triggers a run or grants approval. |
| allowedOverrides | Constrains existing keys in individual requests. It grants no access. |

Block new syntax, export effective configuration and record attempts, plans, UIDs, claims, backend and locking before upgrade. Explicitly apply all seven CRDs and confirm both served versions with alpha storage. Upgrade the controller, readers, runners and finally writers. Changing only apiVersion must preserve UID, generation and run count. Verify in isolation before proceeding. Roll back only when every object and binding is representable by the previous version and no incompatible execution is active. Otherwise retain compatible readers and roll forward. Never delete CRDs.

On a fresh packaged chart installation, install Argo separately in argo, create the external iacstack-runner account and publish authorized templates. Wildcards stay inside the watch scope. Static aliases precede exact profiles and then global profiles. Resolution errors stop selection. On upgrade supply the previous configuration explicitly. examples/legacy-085-values.yaml covers the original implicit default only. Changing target requires explicit migration.

### Operator flow

This local example requires review. Do not submit it to a shared cluster. Inspect the plan first, then choose exactly one decision using the displayed ID. For uncertain outcomes observe the target before considering a retry.

```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStack
metadata: {name: demo, namespace: team}
spec:
  sourceRef: {repository: fixture, version: v1}
  pipelineRef: {name: demo}
  suspend: true
```

```sh
kubectl iacstack contract validate stack.yaml
kubectl iacstack doctor -n team --workflow demo
kubectl iacstack status demo -n team
kubectl iacstack describe demo -n team
kubectl iacstack plan demo -n team
# kubectl iacstack approve demo -n team --plan-id "$PLAN_ID"
# kubectl iacstack reject demo -n team --plan-id "$PLAN_ID"
```

The suspended manifest is for syntax validation only. Plan commands require a separate active reviewable attempt. Use status --legacy, -o json or plan --raw for scripts. AGE measures stack age. doctor observes resources without executing a workflow or proving backend access. For Tekton use --engine tekton --engine-namespace NS --account SA. Confirm the effective profile separately for custom configurations.

### Reference runners

Prepare installs an exact version on the attempt volume. Set TERRAFORM_VERSION=1.17.3 or OPENTOFU_VERSION=1.13.13, or ANSIBLE_CORE_VERSION=2.21.7 together with ANSIBLE_RUNNER_VERSION=2.4.3. For example, TERRAFORM_VERSION=1.17.2 selects the second pin. IACSTACK_OFFLINE_MIRROR points to a local directory of verified official packages. Keep the digest outside the writable volume and reuse the same toolchain and saved plan across steps. The source version is independent.

> **Reference runners:** These images are designed to simplify adoption and experimentation. Terraform, OpenTofu, Ansible Core and Ansible Runner are downloaded and installed at execution time, using the configured versions. This can increase workflow execution time and requires access to an approved distribution source or verified cache. For production environments, we recommend using a dedicated, versioned runner image with the required tools and dependencies already installed, tested and maintained by your platform team. IaC Stack supports both approaches through the same execution contract.
