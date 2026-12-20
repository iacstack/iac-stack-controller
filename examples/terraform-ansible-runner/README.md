# Optional Terraform + Ansible runner

One example image. It extends the published Terraform runner and retains the
Terraform binary, the IaC Stack contract CLI, Bash entrypoint and non-root
UID/GID `10001:10001`. It adds only Ansible Core, the `amazon.aws` collection,
the AWS Python SDK and the Session Manager plugin. It is not the standard
runner, an OpenTofu variant, a complete Ansible distribution, or a new IaC
Stack feature. Nothing is published by this example.

## Build and verify

Run from the repository root, using Docker with BuildKit. The build needs access
to GHCR, Debian, PyPI, Ansible Galaxy and AWS's public installer distribution.
The test runs without network or AWS credentials.

```bash
src=ghcr.io/iacstack/iacstack-runner-terraform
digest="$(docker buildx imagetools inspect "$src:v0.3.0" |
  awk '$1 == "Digest:" && !found {print $2; found=1}')"
[[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]] || exit 1
docker build --platform linux/amd64 --build-arg "TERRAFORM_RUNNER=$src@$digest" \
  -t iacstack-terraform-ansible:example examples/terraform-ansible-runner
docker run --rm -i --network none iacstack-terraform-ansible:example -s \
  < examples/terraform-ansible-runner/smoke.sh
```

The build uses pinned Python and collection versions. The installer uses an
exact AWS version, and the build verifies the downloaded Debian package
signature against the published signer fingerprint before installing it. The
Debian OS packages are from the parent image's package sources; this is not a
claim of byte-for-byte reproducibility. The Dockerfile selects the Debian
installer by architecture, but the CI smoke targets Linux/amd64.

## What a real EC2/SSM workflow would need

- On the EC2 instance: SSM Agent running and enrolled as a managed node, an
  instance profile with the required Systems Manager permissions, Python for
  Ansible modules, and `curl` for file transfers.
- On the workflow Pod: a dedicated short-lived AWS identity (for example EKS Pod
  Identity associating a ServiceAccount with a role). Allow starting sessions
  only on the intended managed instances and with the intended SSM session
  document, opening the data channel as required and ending the runner's own
  sessions. Don't use node credentials or bake in access keys. The image
  disables EC2 metadata credential fallback. If Terraform and Ansible steps
  need different privileges, give each workflow step its own authorized
  identity even if both use the same image.
- The `amazon.aws.aws_ssm` connection uses a **separate private transfer bucket**,
  not a Terraform state bucket. Give the runner only the necessary bucket and
  object operations, require transport encryption and constrain scope when
  designing the policy. Use a short cleanup lifecycle, including noncurrent
  versions if versioning is enabled; plan for leftover files from interrupted
  sessions. The connection sends presigned URLs so the instance doesn't need
  independent S3 credentials for those transfers. Both the runner and instance
  must be able to reach S3; configure SSM endpoints and other egress in line with
  the environment's policy. No inbound SSH is needed for this connection.
- This example does not install the AWS CLI. Ansible uses its SDK and launches
  the Session Manager plugin directly; manual `aws ssm` commands remain a
  separate operator tool. The build smoke discovers the connection plugin and
  checks binaries and idempotence offline, not a real SSM session.

Sources: [AWS Debian installer](https://docs.aws.amazon.com/systems-manager/latest/userguide/install-plugin-debian-and-ubuntu.html),
[AWS package signature and public key](https://docs.aws.amazon.com/systems-manager/latest/userguide/install-plugin-linux-verify-signature.html),
[Amazon AWS collection SSM connection requirements](https://docs.ansible.com/projects/ansible/latest/collections/amazon/aws/aws_ssm_connection.html).

## Upstream licensing

The [AWS plugin source is Apache-2.0](https://github.com/aws/session-manager-plugin/blob/1.2.896.0/LICENSE).
[Ansible Core](https://github.com/ansible/ansible/blob/v2.20.12/COPYING) and
[amazon.aws](https://github.com/ansible-collections/amazon.aws/blob/12.1.0/COPYING)
are GPL-licensed; Python wheels and collection retain their upstream license
material. The base contains Terraform and the upstream notices from its
published runner. This recipe is for local builds and CI only. Before any
third-party distribution, review the specific installed packages, notices,
source-availability obligations and Terraform license terms.
