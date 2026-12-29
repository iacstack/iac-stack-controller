# Local Ansible example

The [sample image and project](../../examples/ansible-nginx) illustrate one implementation. Any compatible runner can supply the tools, collections and contract client. The example runs trusted projects with an exact Git SHA on a single Kind node.

Set IAC_TOOL=ansible, WORK_DIR and TARGET_PVC (namespace/claim). The runner passes intent inputs as a nested JSON object named inputs. A compatible playbook.yml supports localhost, syntax check and check mode. In check mode it writes a deterministic, non-sensitive /tmp/review.json object containing boolean changed and the observed and desired file identities. The runner compares its digest before claiming, applies and requires a final check with changed=false. No Terraform state, destroy or remote inventory is involved. A check is a prediction. Only the lab's local report may be written during check mode. Keep one owner per target and do not edit the target between review and apply.
