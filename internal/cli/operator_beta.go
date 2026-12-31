package cli

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"strings"
	"text/tabwriter"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/summary"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/util/duration"
)

func display(v map[string]any, key string) string {
	s, _ := v[key].(string)
	switch s {
	case "":
		return "Unknown"
	case "None", "NotApplicable":
		return "—"
	case "InSync":
		return "In sync"
	}
	return terminalCell(s)
}
func compactStatus(out io.Writer, v stackView) error {
	w := tabwriter.NewWriter(out, 0, 0, 2, ' ', 0)
	fmt.Fprintln(w, "NAME\tSTATUS\tAPPROVAL\tDRIFT\tNEXT ACTION\tAGE")
	age := "-"
	if created, err := time.Parse(time.RFC3339Nano, v.created); err == nil && !created.After(v.ObservedAt) {
		age = duration.HumanDuration(v.ObservedAt.Sub(created))
	}
	cells := []string{v.Name, display(v.Summary, "status"), display(v.Summary, "approval"), display(v.Summary, "drift"), display(v.Summary, "nextAction"), age}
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
	fmt.Fprintln(out, "Operational status")
	field := func(key, value string) { fmt.Fprintf(out, "  %-24s %s\n", key, terminalCell(value)) }
	for _, f := range [][2]string{
		{"Status", "status"}, {"Reason", "reason"}, {"Owner", "owner"}, {"Next action", "nextAction"}, {"Evidence", "evidence"},
		{"Human decision", "approval"}, {"Review", "review"}, {"Decision delivery", "delivery"}, {"Write authorization", "authorization"},
		{"Execution phase", "phase"}, {"Closure", "closure"}, {"Effect", "effect"}, {"Drift", "drift"}, {"Retry", "retry"}, {"Policy", "policy"},
		{"Public outputs", "outputs"}, {"Output comparison", "comparison"}, {"Execution data", "executionData"},
	} {
		field(f[0], display(v.Summary, f[1]))
	}
	age := func(raw string) string {
		at, err := time.Parse(time.RFC3339Nano, raw)
		if err != nil || at.IsZero() || at.After(v.ObservedAt) {
			return "Unknown"
		}
		return duration.HumanDuration(v.ObservedAt.Sub(at))
	}
	if v.Summary["driftCondition"] == "DriftDetected" {
		field("Drift condition", "DriftDetected")
	}
	field("Stack age", age(v.created))
	if v.ConditionSince != nil {
		field("Condition age", age(v.ConditionSince.Format(time.RFC3339Nano)))
	}
	if at, err := time.Parse(time.RFC3339Nano, v.lastObservation); err == nil && !at.After(v.ObservedAt) {
		field("Last drift observation", at.UTC().Format(time.RFC3339Nano))
	}
	if start, err := time.Parse(time.RFC3339Nano, v.scheduled); err == nil && !start.IsZero() {
		if end, err := time.Parse(time.RFC3339Nano, v.finished); err == nil && !end.Before(start) && !end.After(v.ObservedAt) && v.Summary["closure"] == "Confirmed" {
			field("Execution duration", end.Sub(start).String())
		}
	}
	fmt.Fprintln(out, "\nIdentity")
	statusFields(v, func(key, value string) {
		switch key {
		case "EXECUTION", "DRIFT", "NEXT_ACTION":
			return
		case "STATE":
			key = "FLEET_STATE"
		case "APPROVAL":
			key = "GATE_STATE"
		case "CLOSURE":
			key = "RECORDED_CLOSURE"
		case "REASON":
			key = "CONDITION_REASON"
		case "CHECK":
			key = "CHECK_REQUEST"
		case "WAITING_FOR":
			key = "BLOCKING_EXECUTION"
		case "EXECUTION_PHASE":
			key = "RECORDED_PHASE"
		case "EXECUTION_POLICY":
			key = "POLICY_CODE"
		case "DERIVED_REQUEST":
			key = "RECONCILE_REQUEST"
			if value == "Accepted" {
				value = "Reserved"
			}
		case "LAST_ACCEPTED":
			key = "LAST_RESERVED_REQUEST"
		case "RETRY_ELIGIBLE":
			key = "MANUAL_RETRY_ELIGIBLE"
		}
		if value == "" {
			value = "-"
		}
		value = terminalCell(value)
		switch key {
		case "RECORDED_CLOSURE":
			fmt.Fprintln(out, "\nExecution")
		case "REVIEW BINDING":
			fmt.Fprintln(out, "\nReview")
		case "WORKFLOW", "WORKFLOW_REF", "ALIAS":
			fmt.Fprintln(out, "\nWorkflow")
		case "RECONCILE_REQUEST":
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
	if v.Summary["effect"] == "Uncertain" || v.Execution.Closure == "OutcomeUncertain" || v.Reason == "OutcomeUncertain" {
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
	now := time.Now()
	if !execution.ReviewAvailable(live.projected, run, now) || summary.Read(live.source, now)["nextAction"] != "Review plan" {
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
