---
title: Run an existing Ansible playbook
description: Bring a playbook and its inventory into an IaC Stack workflow without rewriting them.
weight: 62
---

The controller does not run Ansible itself. Use an Argo WorkflowTemplate with a runner that packages Ansible and the collections your playbook needs. Register the template as an alias, then select it with `spec.workflowRef.name` in the stack.

1. **Choose an owned test target.** Keep the playbook and inventory in Git. Have the workflow resolve a reviewed revision and an explicit target from the stack inputs; do not accept arbitrary inventories or credentials from those inputs.
2. **Give the runner its own identity.** A Kubernetes playbook gets only the ServiceAccount permissions for the target namespace. A remote playbook needs credentials for its configured transport and targets, separate from the controller.
3. **Run and verify.** In the WorkflowTemplate, run the playbook, then verify the expected configuration (for example, an HTTP response from Nginx). A second run is a useful idempotence check. Ansible check mode is not a Terraform plan; don't use it as proof that Apply cannot change anything.
4. **Report the outcome.** Keep approval and verification explicit. Report the execution result using the IaC Stack contract; an Ansible exit code by itself is not the controller's result. A failed verification must not report success.

You can keep provisioning and configuration as separate stacks. A dependency can order them; provide the configuration workflow with the exact target through a trusted output or inventory. Do not point both workflows at the same state writer.

**Next:** [Register your workflow and map its outputs]({{< relref "/docs/tutorials/create-workflow" >}}).
