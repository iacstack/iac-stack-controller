package generator

import (
	_ "embed"
	"encoding/json"
	"strings"
)

//go:embed checkout.py
var bootstrap string

func named(name, value string) object { return object{"name": name, "value": value} }
func params(items ...object) object   { return object{"parameters": items} }
func volumes(c object) ([]object, []object) {
	var vols, mounts []object
	add := func(name string, claim any) {
		vols = append(vols, object{"name": name, "persistentVolumeClaim": object{"claimName": claim}})
		mounts = append(mounts, object{"name": name, "mountPath": "/" + name})
	}
	add("work", c["workClaim"])
	if claim := c["backend"].(object)["claim"]; claim != nil {
		add("state", claim)
	}
	return vols, mounts
}

func container(c object, phase string, env ...object) object {
	data, _ := json.Marshal(c)
	_, mounts := volumes(c)
	return object{"image": c["runnerImage"], "imagePullPolicy": "IfNotPresent",
		"command": []string{"python3", "-I", "-B", "-c", strings.ReplaceAll(bootstrap, "\r\n", "\n"), phase},
		"env":     append(env, named("RECIPE", string(data))), "volumeMounts": mounts,
		"securityContext": object{"runAsNonRoot": true, "allowPrivilegeEscalation": false, "capabilities": object{"drop": []string{"ALL"}}}}
}

func native(c object) object {
	doc := object{"metadata": object{"name": c["name"], "annotations": object{"iacstack.io/runner-service-account": c["serviceAccount"], "iacstack.io/recipe": c["recipe"]}}}
	if c["engine"] == "argo" {
		doc["apiVersion"], doc["kind"], doc["spec"] = "argoproj.io/v1alpha1", "WorkflowTemplate", argoSpec(c)
	} else {
		doc["apiVersion"], doc["kind"], doc["spec"] = "tekton.dev/v1", "Pipeline", tektonSpec(c)
	}
	return doc
}

func output(name, file, global string) object {
	o := object{"name": name, "valueFrom": object{"path": "/tmp/" + file}}
	if global != "" {
		o["globalName"] = global
	}
	return o
}

func argoSpec(c object) object {
	const id = "{{inputs.parameters.plan-id}}"
	const saved = "{{steps.plan.outputs.parameters.plan-id}}"
	const route = "{{steps.plan.outputs.parameters.route}}"
	const action = "{{steps.approval.outputs.parameters.approval}}"
	needsID := params(object{"name": "plan-id"})
	var templates []object
	add := func(t object) { templates = append(templates, t) }
	job := func(phase string, outputs object) {
		t := object{"name": phase, "outputs": outputs}
		env := []object{named("INTENT", "{{workflow.parameters.intent}}"), named("WORKFLOW", "{{workflow.name}}"), named("IACSTACK_WORKFLOW_UID", "{{workflow.uid}}")}
		if phase != "plan" && phase != "finish" {
			t["inputs"] = needsID
			env = append(env, named("PLAN_ID", id))
		}
		t["container"] = container(c, phase, env...)
		add(t)
	}
	step := func(name, when, token string) []object {
		t := object{"name": name, "template": name}
		if when != "" {
			t["when"] = when
		}
		if token != "" {
			t["arguments"] = params(named("plan-id", token))
		}
		return []object{t}
	}
	result := params(output("execution-result", "execution-result", "execution-result"))
	job("plan", params(output("route", "route", ""), output("plan-id", "plan-id", ""), output("execution-binding", "resolved-source", "execution-binding")))
	job("finish", result)
	job("authorize", params(output("authorization-request", "authorization-request", "authorization-request")))
	job("apply", result)
	add(object{"name": "commit-plan", "inputs": needsID, "steps": [][]object{step("authorize", "", id), step("apply", "", id)}})
	main := [][]object{step("plan", "", ""), step("finish", route+" == Deny || "+route+" == NoChanges", "")}
	if c["preset"] != "manual-approval" {
		main = append(main, step("commit-plan", route+" == Allow", saved))
	}
	if c["preset"] != "direct-apply" {
		main = append(main, step("review-plan", route+" == RequireApproval", saved))
		review := params(output("approval-envelope", "iacstack-approval-request", "approval-request"), output("execution-progress", "execution-state", "execution-progress"))
		review["artifacts"] = []object{{"name": "plan", "path": "/tmp/review.txt", "archive": object{"none": object{}}}}
		job("review", review)
		job("reject", result)
		add(object{"name": "approval", "suspend": object{"duration": "1h"},
			"inputs":  params(object{"name": "approval", "enum": []string{"Reject", "Approve"}, "default": "Reject"}, object{"name": "iacstack-approval-request"}),
			"outputs": params(object{"name": "approval", "valueFrom": object{"supplied": object{}, "default": "Reject"}})})
		gate := step("approval", "", "")
		gate[0]["arguments"] = params(named("iacstack-approval-request", "{{steps.review.outputs.parameters.approval-envelope}}"))
		add(object{"name": "review-plan", "inputs": needsID, "steps": [][]object{step("review", "", id), gate, step("reject", action+" != Approve", id), step("commit-plan", action+" == Approve", id)}})
	}
	add(object{"name": "run", "steps": main})
	vols, _ := volumes(c)
	return object{"serviceAccountName": c["serviceAccount"], "entrypoint": "run", "arguments": params(object{"name": "intent"}), "volumes": vols, "templates": templates}
}

func tektonSpec(c object) object {
	const saved = "$(tasks.plan.results.plan-id)"
	when := func(values ...string) []object {
		return []object{{"input": "$(tasks.plan.results.decision)", "operator": "in", "values": values}}
	}
	field := func(n string) object { return object{"name": n, "type": "string"} }
	vols, _ := volumes(c)
	job := func(phase string, results ...object) object {
		args := []object{named("iacstack-contract-role", "v1."+phase), named("intent", "$(params.intent)"), named("uid", "$(context.pipelineRun.uid)"), named("workflow", "$(context.pipelineRun.name)")}
		fields := []object{field("iacstack-contract-role"), field("intent"), field("uid"), field("workflow")}
		env := []object{named("INTENT", "$(params.intent)"), named("WORKFLOW", "$(params.workflow)"), named("IACSTACK_WORKFLOW_UID", "$(params.uid)")}
		if phase == "apply" {
			args = append(args, named("plan-id", saved))
			fields = append(fields, field("plan-id"))
			env = append(env, named("PLAN_ID", "$(params.plan-id)"))
		}
		s := container(c, phase, env...)
		s["name"] = "main"
		return object{"name": phase, "params": args, "taskSpec": object{"params": fields, "volumes": vols, "results": results, "steps": []object{s}}}
	}
	tasks := []object{job("plan", field("signal"), field("decision"), field("plan-id"))}
	after := "plan"
	routes := []string{"Allow"}
	if c["preset"] != "direct-apply" {
		after = "approval"
		tasks = append(tasks, object{"name": after, "when": when("RequireApproval"), "taskRef": object{"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStackApprovalGate"}, "timeout": "2h", "params": []object{named("iacstack-contract-role", "v1.approval"), named("plan-id", saved)}})
		if c["preset"] == "manual-approval" {
			routes = nil
		}
		routes = append(routes, "RequireApproval")
	}
	apply := job("apply", field("result"))
	apply["runAfter"], apply["when"] = []string{after}, when(routes...)
	return object{"params": []object{field("intent")}, "tasks": append(tasks, apply)}
}
