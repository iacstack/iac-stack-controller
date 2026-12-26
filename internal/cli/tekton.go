package cli

import (
	"context"
	"crypto/sha256"
	"encoding/base64"
	"errors"
	"fmt"
	"io"
	"strings"

	"github.com/iacstack/iac-stack-controller/internal/execution/tekton"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/util/validation"
)

func tektonOperation(ctx context.Context, opt operatorOptions, stack operatorStack, kube kubeCall, out io.Writer) error {
	x := stack.Status.Execution
	ns := x.Integration.Namespace
	mismatch := errors.New("missing or mismatched Tekton evidence")
	read := func(kind, name string) (*tekton.Object, error) {
		if len(validation.IsDNS1123Subdomain(name)) != 0 {
			return nil, mismatch
		}
		resource := strings.ToLower(kind) + "s.tekton.dev"
		version := tekton.Native(kind).GetAPIVersion()
		if kind == "Pod" || kind == "Secret" {
			resource = strings.ToLower(kind) + "s"
			version = "v1"
		}
		raw, err := captureKube(ctx, kube, "-n", ns, "get", resource, name, "-o", "json")
		if err != nil {
			return nil, fmt.Errorf("cannot read %s %s", kind, name)
		}
		var o tekton.Object
		if o.UnmarshalJSON(raw) != nil || o.GetNamespace() != ns || o.GetName() != name || o.GetKind() != kind || o.GetAPIVersion() != version || o.GetUID() == "" || !o.GetDeletionTimestamp().IsZero() {
			return nil, mismatch
		}
		return &o, nil
	}
	pr, err := read("PipelineRun", x.Workflow)
	if err != nil {
		return err
	}
	if x.Integration.Kind != pr.GetKind() || x.Integration.APIVersion != pr.GetAPIVersion() || string(pr.GetUID()) != x.WorkflowUID || pr.GetAnnotations()["iacstack.io/uid"] != stack.Metadata.UID {
		return mismatch
	}
	if err := verifyNativeBinding(stack, kube, pr); err != nil {
		return err
	}
	spec, _, _ := unstructured.NestedMap(pr.Object, "spec", "pipelineSpec")
	if tekton.Digest(spec) != x.Integration.SHA256 {
		return mismatch
	}
	names, ok := tekton.EvidenceTaskNames(pr)
	if !ok {
		return mismatch
	}
	known := tekton.M{}
	for role, uid := range x.Children {
		known[role] = uid
	}
	byRole, err := tekton.Children(ctx, historyReader{ns, kube}, pr, known)
	if err != nil {
		return err
	}
	if byRole == nil || len(byRole) != len(known) {
		return mismatch
	}
	for role, child := range byRole {
		if known[role] != string(child.GetUID()) {
			return mismatch
		}
	}
	// Canonical selectors are stable even if a publisher uses a role word
	// as a native task name. Full child names and UIDs remain unambiguous.
	selected := func(role string) bool {
		o := byRole[role]
		if o == nil || opt.node != "" && opt.node != string(o.GetUID()) {
			return false
		}
		switch opt.step {
		case "plan", "approval", "apply":
			return opt.step == role
		default:
			return opt.step == "" || opt.step == o.GetName() || opt.step == names[role]
		}
	}
	if opt.action == "steps" {
		if opt.verbose {
			fmt.Fprintln(out, "STEP\tNAME\tSUCCEEDED\tNODE_ID\tTYPE")
		} else {
			fmt.Fprintln(out, "STEP\tSUCCEEDED")
		}
		for _, role := range []string{"plan", "approval", "apply"} {
			if selected(role) {
				o := byRole[role]
				if !opt.verbose {
					fmt.Fprintf(out, "%s\t%s\n", role, terminalCell(tekton.State(o)))
					continue
				}
				fmt.Fprintf(out, "%s\t%s\t%s\t%s\t%s\n", role, o.GetName(), terminalCell(tekton.State(o)), o.GetUID(), o.GetKind())
			}
		}
		return nil
	}
	if opt.action == "logs" {
		var task *tekton.Object
		for _, role := range []string{"plan", "apply"} {
			if selected(role) {
				if task != nil {
					return mismatch
				}
				task = byRole[role]
			}
		}
		if opt.step != "" && opt.step != "approval" && opt.step != "apply" && opt.step != "plan" {
			// Auxiliary objects are fetched only by explicit name and under the
			// caller's RBAC. They can never supply review or approval evidence.
			refs, _, _ := unstructured.NestedSlice(pr.Object, "status", "childReferences")
			for _, v := range refs {
				ref, _ := v.(map[string]any)
				label, _ := ref["pipelineTaskName"].(string)
				full, _ := ref["name"].(string)
				if label == names["plan"] || label == names["approval"] || label == names["apply"] || opt.step != label && opt.step != full {
					continue
				}
				if task != nil {
					return errors.New("ambiguous task, use the full TaskRun name")
				}
				if ref["kind"] != "TaskRun" || ref["apiVersion"] != "tekton.dev/v1" {
					return mismatch
				}
				aux, err := read("TaskRun", full)
				if err != nil {
					return err
				}
				sa, _, _ := unstructured.NestedString(aux.Object, "spec", "serviceAccountName")
				if opt.node != "" && opt.node != string(aux.GetUID()) || ref["uid"] != nil && ref["uid"] != string(aux.GetUID()) || !tekton.Owned(aux, pr) || aux.GetLabels()["tekton.dev/pipelineTask"] != label || sa != x.Integration.ServiceAccountName {
					return mismatch
				}
				for _, child := range byRole {
					if child.GetUID() == aux.GetUID() {
						return mismatch
					}
				}
				task = aux
			}
		}
		if task != nil {
			name, _, _ := unstructured.NestedString(task.Object, "status", "podName")
			pod, err := read("Pod", name)
			if err != nil {
				return err
			}
			if !tekton.Owned(pod, task) {
				return mismatch
			}
			container := opt.container
			if container == "main" {
				container = "step-main"
			}
			steps, _, _ := unstructured.NestedSlice(task.Object, "status", "steps")
			if !opt.explicitContainer && len(steps) > 1 {
				return errors.New("select one Tekton step with --container step-NAME")
			}
			if !opt.explicitContainer && len(steps) == 1 {
				item, _ := steps[0].(map[string]any)
				container, _ = item["container"].(string)
			}
			observed := 0
			for _, v := range steps {
				item, _ := v.(map[string]any)
				if item["container"] == container {
					observed++
				}
			}
			// Retained v0.6 TaskRuns can lack status.steps. Resolve only the
			// single, literal step-main from their digest-bound inline spec.
			if len(steps) == 0 && container == "step-main" && !opt.explicitContainer {
				for role, child := range byRole {
					if task == child && tekton.LegacyMain(pr, role) {
						observed++
					}
				}
			}
			if observed != 1 || !strings.HasPrefix(container, "step-") || len(validation.IsDNS1123Label(container)) != 0 {
				return errors.New("select a Tekton step container")
			}
			return streamLogs(ctx, kube, out, opt.raw, "-n", ns, "logs", "pod/"+name, "-c", container)
		}
		return errors.New("select an observed TaskRun with a pod")
	}
	if !selected("plan") || x.Review.UID == "" || x.Review.TaskUID != x.Children["plan"] || tekton.State(byRole["plan"]) != "True" || opt.artifact != "" && opt.artifact != "plan" {
		return mismatch
	}
	if opt.action == "artifacts" && opt.artifact == "" {
		_, err := fmt.Fprintf(out, "STEP\tNODE_ID\tARTIFACT\nplan\t%s\tplan\n", x.Review.TaskUID)
		return err
	}
	if opt.action == "approve" && (x.Approval.PlanID != x.Review.PlanID || x.Approval.NodeID != x.Children["approval"] || byRole["approval"] == nil || tekton.State(byRole["approval"]) != "Unknown") {
		return mismatch
	}
	secret, err := read("Secret", "review-"+x.Workflow)
	if err != nil {
		return err
	}
	immutable, _, _ := unstructured.NestedBool(secret.Object, "immutable")
	encoded, _, _ := unstructured.NestedString(secret.Object, "data", "plan")
	review, err := base64.StdEncoding.DecodeString(encoded)
	if err != nil || len(review) == 0 || len(review) > 512*1024 || !immutable || string(secret.GetUID()) != x.Review.UID || secret.GetAnnotations()["iacstack.io/plan-id"] != x.Review.PlanID || secret.GetAnnotations()["iacstack.io/run-uid"] != x.WorkflowUID || fmt.Sprintf("%x", sha256.Sum256(review)) != x.Review.Digest {
		return mismatch
	}
	if p := x.Approval.Preview; p != nil && (!p.Matches(review, x.WorkflowUID) || p.Digest != x.Review.Digest || x.Approval.PlanID != x.Review.PlanID || x.Approval.ArtifactNodeID != x.Review.TaskUID) {
		return mismatch
	}
	_, err = out.Write(review)
	return err
}
