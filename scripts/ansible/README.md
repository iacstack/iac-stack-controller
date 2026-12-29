# Local Ansible example

The [sample image and project](../../examples/ansible-nginx) illustrate one implementation. Any compatible runner can supply the tools, collections and contract client. The example runs trusted projects with an exact Git SHA on a single Kind node.

Set IAC_TOOL=ansible, WORK_DIR and TARGET_PVC (namespace/claim). The runner passes intent inputs as a nested JSON object named inputs. A compatible playbook.yml supports localhost, syntax check and check mode. In check mode it writes a deterministic, non-sensitive /tmp/review.json object containing boolean changed and the observed and desired file identities. The runner compares its digest before claiming, applies and requires a final check with changed=false. No Terraform state, destroy or remote inventory is involved. A check is a prediction. Only the lab's local report may be written during check mode. Keep one owner per target and do not edit the target between review and apply.

## Ansible Runner

The [local Dockerfile](../../examples/ansible-nginx/Dockerfile) uses the project's pinned Core and Runner dependencies with the 0.8.5 contract CLI. Use a compatible image with Python 3.12, ansible-runner, ansible-core, PyYAML, Git, Bash, jq and the contract CLI to run these same scripts. This example is local to Kind.

After checkout, the plan step installs optional requirements from the trusted project into the attempt workspace. Use requirements.yml for Galaxy collections and roles and requirements.txt for Python packages. Pin the versions. Install system libraries and transport tools in the image. Dependency installation and check mode can already execute project code before approval. Use only reviewed projects. The prepared tree must contain ordinary files and directories. The runner verifies its digest before each phase and includes it in the approval token.

Runner executes syntax, check, recheck, apply and verify. Its event callback emits JSON lines with the phase, event counter and change flag. The phase summary includes completion status, return code and elapsed milliseconds. Raw Runner files are temporary and private to the Pod. The deterministic public review stays separate. The NGINX sample uses only built-in modules and needs no Galaxy download.
