package cli

import (
	"context"
	"encoding/json"
	"fmt"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"io"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/util/duration"
	"strings"
	"text/tabwriter"
	"time"
)

func compactStatus(out io.Writer, v stackView) error {
	w := tabwriter.NewWriter(out, 0, 0, 2, ' ', 0)
	fmt.Fprintln(w, "NAME\tPHASE\tDRIFT\tAPPROVAL\tREASON\tAGE")
	age := "-"
	if created, err := time.Parse(time.RFC3339Nano, v.created); err == nil && !created.After(v.ObservedAt) {
		age = duration.HumanDuration(v.ObservedAt.Sub(created))
	}
	cells := []string{v.Name, v.executionDisplay, v.driftDisplay, v.Execution.ApprovalState, v.Reason, age}
	for i, s := range cells {
		if s == "" {
			s = "-"
		}
		cells[i] = terminalCell(s)
	}
	fmt.Fprintln(w, strings.Join(cells, "\t"))
	return w.Flush()
}

func describeStatus(out io.Writer, v stackView) error {
	fmt.Fprintln(out, "Identity")
	statusFields(v, func(key, value string) {
		if value == "" {
			value = "-"
		}
		value = terminalCell(value)
		switch key {
		case "EXECUTION":
			fmt.Fprintln(out, "\nExecution")
		case "REVIEW BINDING":
			fmt.Fprintln(out, "\nReview")
		case "WORKFLOW", "WORKFLOW_REF", "ALIAS":
			fmt.Fprintln(out, "\nWorkflow")
		case "DERIVED_REQUEST":
			fmt.Fprintln(out, "\nRequests")
		}
		words := strings.Fields(strings.ReplaceAll(key, "_", " "))
		for i, w := range words {
			if w != "UID" && w != "ID" && w != "UTC" && w != "API" {
				words[i] = w[:1] + strings.ToLower(w[1:])
			}
		}
		if key == "REVIEW BINDING" && v.reviewReason != "" {
			value += " (" + terminalCell(v.reviewReason) + ")"
		}
		fmt.Fprintf(out, "  %-24s %s\n", strings.Join(words, " "), strings.TrimSpace(value))
	})
	if v.Execution.Closure == "OutcomeUncertain" || v.Reason == "OutcomeUncertain" {
		fmt.Fprintln(out, "Inspect the target and execution evidence before considering a retry.")
	}
	return nil
}

// Only offer commands for the very bytes just read, with a fresh, matching
// pending gate. A second GET can invalidate a hint, never select a newer plan.
func planHints(ctx context.Context, opt operatorOptions, kube kubeCall, out io.Writer, original operatorStack, plan []byte) error {
	x := original.Status.Execution
	g := x.Approval
	if g.Preview == nil || !g.Preview.Matches(plan, x.WorkflowUID) || !g.Valid(g.Identity) {
		return nil
	}
	raw, err := captureKube(ctx, kube, "-n", opt.namespace, "get", "iacstacks.iacstack.io", opt.stack, "-o", "json")
	if err != nil {
		return nil
	}
	var live fleetStack
	var stack operatorStack
	if json.Unmarshal(raw, &live) != nil || live.projected == nil || live.Metadata.UID != original.Metadata.UID || live.Metadata.Name != opt.stack || live.Metadata.Namespace != opt.namespace || json.Unmarshal(raw, &stack) != nil {
		return nil
	}
	next := stack.Status.Execution
	if next.WorkflowUID != x.WorkflowUID || next.Sequence != x.Sequence || next.IntentHash != x.IntentHash || next.Approval.NodeID != g.NodeID || next.Approval.PlanID != g.PlanID || next.Approval.Preview == nil || *next.Approval.Preview != *g.Preview || !equalFields(next.Approval.Required, g.Required) {
		return nil
	}
	run, _, _ := unstructured.NestedMap(live.projected.Object, "status", "execution")
	if !execution.ReviewAvailable(live.projected, run, time.Now()) {
		return nil
	}
	fmt.Fprintf(out, "\nPlan ID: %s\nApproval: Pending\n", g.PlanID)
	for _, action := range []string{"approve", "reject"} {
		fmt.Fprintf(out, "kubectl iacstack %s %s -n %s --plan-id %s", action, opt.stack, opt.namespace, g.PlanID)
		if action == "approve" {
			for _, field := range g.Required {
				fmt.Fprintf(out, " --field '%s=<VALUE>'", field)
			}
		}
		fmt.Fprintln(out)
	}
	return nil
}
func equalFields(a, b []string) bool { return strings.Join(a, "\x00") == strings.Join(b, "\x00") }
