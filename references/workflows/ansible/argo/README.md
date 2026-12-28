# Generic Ansible workflow (Argo)

[Português](README.pt-BR.md)

**Reference candidate: execution contract v0.8.5, runtime qualification pending.** No AWS, Azure, EC2 or workload-specific behavior is built into this workflow.

```text
IaCStack intent --> Prepare --> Check --> Authorization --> Apply
 module + inputs      source     check       claim          playbook
```

- **Prepare:** fetch the approved project by exact Git commit; place typed inputs under `deployment`; install its optional requirements in a private attempt PVC; publish execution binding.
- **Check:** run the reviewed playbook in check mode only when the platform has qualified its behavior. Otherwise perform syntax validation. Neither a heuristic check nor skipped tasks proves convergence.
- **Authorization:** bind the prepared content, intent/Workflow identity and check evidence to a technical authorization token.
- **Apply:** verify the same token and prepared bundle, obtain the exclusive ControllerClaimV1 grant, execute once with Ansible Runner, and publish Verified only when the playbook succeeds (including its own verification tasks). The runner never infers health from the HTTP protocol or an application name; the playbook owns that responsibility.

This is a **technical authorization** pattern, not a business/human approval UI. If the organization requires business approval or an exact reviewed change, add the approved corresponding workflow policy/review stage before the claim. A check-mode prediction is not an immutable apply plan. This reference does not skip apply based on predicted change counts, does not claim read-only drift support and does not implement destroy. Use OnDemand / Retain. Do not treat a successful idempotent Ansible run as a no-change Terraform plan.

## 1. Prepare an Ansible project

Use a directory in a reviewed Git repository at a full commit SHA containing:

- `playbook.yml` with the desired state and postcondition checks; a failed postcondition must fail the playbook.
- `inventory.yml` with the platform's reviewed inventory and target binding. It may consume `deployment.instance_id` or other declared values, without exposing Ansible's top-level connection/control variables to requesters.
- Optional `requirements.yml` (map containing `roles` and/or `collections`) and `requirements.txt` (Python dependencies). Pin and review their versions and transitive sources. Dependencies are installed once into the per-attempt workspace, not built into the generic image.

The Ansible Runner, Core, Python, pip, Git and the matching execution CLI must already be in the reviewed runner image. Transport-specific SDKs, executables, credentials and network access are platform requirements, not automatic workflow features. The initial example handles public HTTPS Git only. A private repository requires a separately reviewed scoped reader configuration. Review custom inventories, callbacks, dependencies and every task before enrollment, especially check mode: arbitrary playbook code can perform effects despite check mode, and dependency installation is executable code. The controller's claim is not a sandbox for untrusted content.

A minimal illustrative project is in [examples/local-project](examples/local-project/). It asserts its inputs on localhost inside the runner; it performs no cloud or host changes. Replace the intent's repository/revision with a reviewed version of that project or your own.

## 2. Enroll a source and deploy the workflow

Review the destination Kubernetes context. The platform must preconfigure a private attempt StorageClass (RWO, across sequential Pods), a trusted Argo native profile with technical authorization/ControllerClaimV1, and the existing runner ServiceAccount with the minimum claim permissions in the stack namespace. Use [authorized profiles](../../../../docs/adr/0020-authorized-execution-profiles.md) and [claim RBAC](../../../../website/content/docs/reference/execution-cli.md). No RBAC or identity is automatically granted by these files. Protect workflow and ConfigMap writers, private PVCs, and engine Pods; never enroll unreviewed code or grant a requester the ability to replace the runner or its policy.

Copy this reference directory into your platform configuration and edit **platform.json**. It begins with an empty allowlist and therefore cannot run any source by default. A reviewed source entry is, for illustration:

```json
{
  "approvedSources": [{
    "sourceRef": {
      "repository": "https://github.com/iacstack/iac-stack-controller.git",
      "path": "references/workflows/ansible/argo/examples/local-project",
      "version": "1111111111111111111111111111111111111111"
    },
    "requiredInputs": ["title"],
    "optionalInputs": [],
    "bindingInputs": [],
    "checkMode": true
  }]
}
```

Substitute the placeholder SHA with the exact reviewed commit containing the local example. For a cloud project, choose `bindingInputs` to cover the stable target identity. The binding also includes the repository, path and reviewed inventory content. A binding change stops the run; a resource-target migration requires a separate reviewed procedure. The platform must enforce matching input types/values and tenant target permissions at admission, and the enrolled project's inventory must use those bound inputs. An empty binding list is appropriate only for a fixed local target. Source versions can be updated without moving the target, but every new revision needs enrollment. For a cloud transport, constrain the actual permissions and target externally too.

Set the real runner image **by digest** in kustomization.yaml (`newName`, `digest`, remove `newTag`); replace the placeholder `localhost/ansible-reference-runner:configure-me`. The workflow uses only the `intent` parameter so it fits the existing Argo native profile. If needed patch the ServiceAccount and StorageClass deliberately; use matching profile configuration. Kustomize names the kit ConfigMap by content and renders it immutable. Install a new version and drain dependent attempts before removing an old kit ConfigMap. Do not permit other writers to the work PVC.

```sh
# From this directory, render to a new file and validate the full workflow object:
kubectl kustomize . > rendered.yaml
# Select its WorkflowTemplate document (e.g. with your normal YAML tooling), then:
iacstack contract validate workflow.yaml --profile contract-profile.json
iacstack contract test workflow.yaml --profile contract-profile.json
# Register workflow and immutable kit together in the authorized execution namespace:
kubectl apply -k . -n EXECUTION_NAMESPACE
kubectl iacstack workflows list -n EXECUTION_NAMESPACE --engine argo
```

The static contract commands above validate the source WorkflowTemplate using this profile; if you patch any template settings, validate the extracted, rendered WorkflowTemplate with a matching profile as well. They do not exercise the playbook, Kubernetes, PVC provisioning or actual claim.

## 3. Submit an intention

Adapt [examples/stack.example.yaml](examples/stack.example.yaml) to your actual stack namespace, reviewed full Git revision and selected inputs. OnDemand and Retain are intentional: creation is not an apply, and deletion does not run a generic destroy playbook. Register it and request an authorized run using the normal operator procedure. Keep sourceRef, typed inputs and any stack-to-stack `inputRefs` in the intention, not in the workflow.

The workflow stores raw Ansible artifacts in a private per-attempt PVC, not in Kubernetes status. The reference logs only coarse phase results and counts. Ensure appropriate storage retention/cleanup: the Workflow requests volume claim GC on completion; confirm the actual cluster behavior, especially interrupted attempts. A failed or ambiguous claim prevents apply; investigate partial outcomes rather than replaying them. A Verified result follows successful playbook verification and is not independent proof of real resource health.

## Qualification scope

The static template and offline envelope tests can be run with the commands above. The included unit tests exercise frozen inputs, revision/binding checks and claim ordering with substituted external tools:

```sh
python -m unittest discover -s . -p 'test_runner.py'
```

An optional real, harmless localhost playbook test can be enabled with `IACSTACK_LOCAL_ANSIBLE_TEST=1` in an environment with the published runner toolchain. It requires normal local process/socket support. This does **not** constitute live Kind or EKS qualification. Validate actual Kustomize/PVC/Argo execution, the published runner and compatible project dependencies, check-mode behavior, claim rejection, postcondition failure, and a successful authorized run before operational promotion. No full AWS/web-server test is claimed. The CLI generator, Controller code, reference runners and existing Quickstarts are unchanged.


Initial offline evidence: seven deterministic unit cases passed; the source WorkflowTemplate passed both contract validation and the synthetic envelope test; the illustrative local project passed `ansible-playbook --syntax-check` on Core 2.21.7. The optional actual localhost Runner case could not complete in the cloud development environment because Ansible Core's local RPC server failed to start. This remains a qualification item rather than a passing runtime test. The Kustomize-rendered bundle and native cluster behavior also remain to be qualified.
