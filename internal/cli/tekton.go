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
	if x.Integration.Registration != nil {
		if err := verifyNativeBinding(stack, kube, pr); err != nil {
			return err
		}
	}
	spec, _, _ := unstructured.NestedMap(pr.Object, "spec", "pipelineSpec")
	if tekton.Digest(spec) != x.Integration.SHA256 {
		return mismatch
	}
	refs, _, _ := unstructured.NestedSlice(pr.Object, "status", "childReferences")
	byRole := map[string]*tekton.Object{}
	for _, entry := range refs {
		ref, _ := entry.(map[string]any)
		role, _ := ref["pipelineTaskName"].(string)
		name, _ := ref["name"].(string)
		kind := "TaskRun"
		if role == "approval" {
			kind = "CustomRun"
		} else if role != "plan" && role != "apply" {
			return mismatch
		}
		if byRole[role] != nil || ref["kind"] != kind {
			return mismatch
		}
		child, err := read(kind, name)
		if err != nil {
			return err
		}
		if !tekton.Owned(child, pr) || x.Children[role] != string(child.GetUID()) {
			return mismatch
		}
		byRole[role] = child
	}
	selected := func(role string) bool {
		return byRole[role] != nil && (opt.step == "" || opt.step == role || opt.step == byRole[role].GetName()) && (opt.node == "" || opt.node == string(byRole[role].GetUID()))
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
		for _, role := range []string{"plan", "apply"} {
			if !selected(role) {
				continue
			}
			task := byRole[role]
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
			if !strings.HasPrefix(container, "step-") {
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
