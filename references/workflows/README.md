# Workflow references

Versioned, reusable native execution patterns. The **intention** carries the selected module repository, path, revision and typed inputs. A **workflow** carries the execution contract and lifecycle, not a particular cloud service, application or module.

| Tool | Engine | Reference |
| --- | --- | --- |
| Terraform / OpenTofu | Argo and Tekton | [Existing workflow generator and reference kit](../../docs/generate-workflow.md) · [v1 orchestration kit](../../examples/orchestration/v1/workflow/) |
| Ansible | Argo | [Generic prepare → check → authorization → apply](ansible/argo/README.md) (draft reference, requires runtime qualification) |
| Day-2 | Argo | [Existing local OnDemand reference](../../examples/day2-ondemand/README.md) |

This index adds a common place to discover references; it does not move existing files or change the Quickstarts. The Ansible reference is applied as native Kubernetes YAML and is not a new CLI generator preset. Existing registered workflow names and source paths remain unchanged. The platform owns enrollment of exact sources, runner images, credentials, approved input schema and permissions.

Examples of actual cloud modules and custom playbooks are independent projects. Do not copy those modules into a generic workflow.

