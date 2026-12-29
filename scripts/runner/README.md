# Reference adapters for 0.8.5

These are examples of the workflow side of the contract. Choose your own image, tools, directory layout and implementation. Only the published contract of your selected profile has to match the controller.

1. Check out this directory and the selected tool directory into one fresh workspace. Keep this code separate from the project supplied by the stack.
2. The Argo or Tekton plan adapter sources the tool's plan.sh. It must supply revision, binding, intent_hash, operation, token, status (0 for no changes or 2 for changes) and a review_text function. Restrict review output to non-sensitive text.
3. Argo calls argo/review.sh, suspends, then passes the decision to authorization.sh. Tekton calls tekton/publish.sh and tekton/signal.sh before its approval gate. Neither transports a saved binary plan in a Kubernetes result.
4. The tool's apply.sh must recheck the reviewed operation and obtain a successful technical claim before writing. A nonzero exit or an ambiguous response stops the run. Verify the target before publishing success.

See [Terraform](../terraform) and [Ansible](../ansible). Other examples under [profiles](../profiles) preserve the source and target checks of their individual exercises. Use the quickstart profiles for reusable Git projects.
