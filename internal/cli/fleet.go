package cli

import (
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"github.com/iacstack/iac-stack-controller/internal/summary"
	"io"
	"sort"
	"strconv"
	"strings"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/fleet"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/labels"
	"k8s.io/apimachinery/pkg/util/validation"
	strictjson "sigs.k8s.io/json"
)

const fleetUsage = `Usage: kubectl iacstack list [-n NAMESPACE | -A] [-l SELECTOR] [--state STATE] [-o json]
States: ready, running, waiting, approval, pending, suspended, drift, failed, blocked, destroyed, idle, unknown.
`

type fleetOptions struct {
	namespace, selector, state, output string
	allNamespaces                      bool
}

func parseFleetOptions(args []string) (fleetOptions, error) {
	var opt fleetOptions
	f := flag.NewFlagSet("iacstack list", flag.ContinueOnError)
	f.SetOutput(io.Discard)
	f.StringVar(&opt.namespace, "n", "", "")
	f.StringVar(&opt.namespace, "namespace", "", "")
	f.BoolVar(&opt.allNamespaces, "A", false, "")
	f.BoolVar(&opt.allNamespaces, "all-namespaces", false, "")
	f.StringVar(&opt.selector, "l", "", "")
	f.StringVar(&opt.selector, "selector", "", "")
	f.StringVar(&opt.state, "state", "", "")
	f.StringVar(&opt.output, "o", "table", "")
	f.StringVar(&opt.output, "output", "table", "")
	invalid := errors.New("invalid list options; see list --help")
	if f.Parse(args) != nil || f.NArg() != 0 || (opt.allNamespaces && opt.namespace != "") ||
		(opt.namespace != "" && len(validation.IsDNS1123Label(opt.namespace)) != 0) {
		return opt, invalid
	}
	if _, err := labels.Parse(opt.selector); err != nil {
		return opt, errors.New("invalid Kubernetes label selector")
	}
	if opt.output != "json" && opt.output != "table" {
		return opt, invalid
	}
	switch opt.state {
	case "", "ready", "running", "waiting", "approval", "pending", "suspended", "drift", "failed", "blocked", "destroyed", "idle", "unknown":
		return opt, nil
	default:
		return opt, invalid
	}
}

type driftObservationView struct {
	Version, StackUID, Source, EvidenceUID, State, Reason, LastObservedAt string
	ObservedGeneration                                                    int64
}

type fleetStack struct {
	source           *unstructured.Unstructured
	projected        *unstructured.Unstructured
	Kind, APIVersion string
	Metadata         struct {
		Name, Namespace, UID string
		CreationTimestamp    string
		Generation           int64
	}
	Status struct {
		Capabilities         *capabilityView
		Check                *checkReceipt
		LastReconcileRequest *requestReceipt
		Result               struct {
			Reason  string
			Details struct{ PolicyDecision, PolicyReportRef, PolicyWorkflowUID string }
		}
		Conditions       []metav1.Condition
		DriftPending     *bool
		DriftObservation json.RawMessage
		Execution        struct {
			execution.StepFailure
			Reason                                                                                                                                 string
			Children                                                                                                                               map[string]string
			Workflow, WorkflowUID, Closure, FinishedAt, ApprovalState, Phase, Trigger, Origin, WindowPolicy, NextAllowedWindow, RetryBlockedReason string
			RetryEligible                                                                                                                          *bool
			Sequence                                                                                                                               int64
			Attempt                                                                                                                                *int64
			Intent                                                                                                                                 struct{ UID string }
			Integration                                                                                                                            struct {
				Namespace, Engine, APIVersion, Kind, TemplateRef string
				Registration                                     map[string]any
			}
			Approval           struct{ Pending bool }
			Drift              json.RawMessage
			RunRequest         json.RawMessage
			ObservationEndedAt json.RawMessage
		}
	}
}

func (s *fleetStack) UnmarshalJSON(raw []byte) error {
	type plain fleetStack
	var v plain
	if e := json.Unmarshal(raw, &v); e != nil {
		return e
	}
	*s = fleetStack(v)
	var body map[string]any
	if err := strictjson.UnmarshalCaseSensitivePreserveInts(raw, &body); err != nil {
		return err
	}
	s.source = &unstructured.Unstructured{Object: body}
	if _, ok, _ := unstructured.NestedFieldNoCopy(body, "status", "execution", "reviewBinding"); ok {
		s.projected = s.source
	}
	return nil
}

type fleetWorkflow struct {
	Namespace string `json:"namespace"`
	Name      string `json:"name"`
}

type fleetRow struct {
	Summary                        summary.Data   `json:"summary,omitempty"`
	executionDisplay, driftDisplay string         // Display cells only. JSON exposes the validated summary separately.
	ReviewState                    string         `json:"reviewState,omitempty"`
	Namespace                      string         `json:"namespace"`
	Name                           string         `json:"name"`
	State                          string         `json:"state"`
	Condition                      string         `json:"condition,omitempty"`
	Reason                         string         `json:"reason,omitempty"`
	ConditionSince                 *time.Time     `json:"conditionSince,omitempty"`
	ConditionCurrent               *bool          `json:"conditionCurrent,omitempty"`
	ConditionAgeSeconds            *int64         `json:"conditionAgeSeconds,omitempty"`
	DriftPending                   *bool          `json:"driftPending,omitempty"`
	Workflow                       *fleetWorkflow `json:"workflow,omitempty"`
}

func fleetState(c metav1.Condition, approvalPending bool) string {
	return fleet.State(c, approvalPending)
}

func summarizeFleetStack(s fleetStack, now time.Time) fleetRow {
	row := fleetRow{Namespace: s.Metadata.Namespace, Name: s.Metadata.Name, State: "unknown", DriftPending: s.Status.DriftPending}
	x := s.Status.Execution
	if len(validation.IsDNS1123Label(x.Integration.Namespace)) == 0 && len(validation.IsDNS1123Subdomain(x.Workflow)) == 0 {
		row.Workflow = &fleetWorkflow{Namespace: x.Integration.Namespace, Name: x.Workflow}
	}
	if c := fleetCurrentCondition(s); c != nil {
		pending := x.FinishedAt == "" && x.Approval.Pending && x.ApprovalState == "Pending"
		if s.projected != nil {
			run, _, _ := unstructured.NestedMap(s.projected.Object, "status", "execution")
			pending = pending && execution.ReviewAvailable(s.projected, run, now)
			row.ReviewState = "Unknown"
			if pending {
				row.ReviewState = "Current"
			} else if execution.ReviewBinding(s.projected, run, now)["state"] == "Invalid" {
				row.ReviewState = "Invalid"
			}
		}
		row.State = fleetState(*c, pending)
		row.Condition, row.Reason = c.Type, c.Reason
		if s.Metadata.Generation > 0 && c.ObservedGeneration > 0 {
			current := s.Metadata.Generation == c.ObservedGeneration
			row.ConditionCurrent = &current
		}
		if !c.LastTransitionTime.IsZero() {
			since := c.LastTransitionTime.UTC()
			age := int64(max(0, now.Sub(since)/time.Second))
			row.ConditionSince, row.ConditionAgeSeconds = &since, &age
		}
	}
	row.executionDisplay, row.driftDisplay = executionPresentation(row, s), driftPresentation(row, s, now)
	if s.source != nil {
		if _, ok, _ := unstructured.NestedFieldNoCopy(s.source.Object, "status", "summary"); ok {
			row.Summary = summary.Read(s.source, now)
			row.executionDisplay, row.driftDisplay = display(row.Summary, "status"), display(row.Summary, "drift")
			if row.State == "approval" && row.Summary["approval"] != "Pending" {
				row.State = "waiting"
			}
			if row.State == "ready" && row.Summary["drift"] == "Detected" {
				row.State = "drift"
			}
			if row.Summary["evidence"] != "Current" {
				row.State = "unknown"
			}
		}
	}
	return row
}

// Prefer an observed condition for the current generation. Older objects may
// not record a generation, so retain controller order as a deterministic fallback.
func fleetCurrentCondition(s fleetStack) *metav1.Condition {
	return fleet.CurrentCondition(s.Status.Conditions, s.Metadata.Generation)
}

func runFleetList(ctx context.Context, opt fleetOptions, kube kubeCall, out io.Writer, now time.Time) error {
	args := []string{"get", "iacstacks.iacstack.io", "-o", "json"}
	switch {
	case opt.allNamespaces:
		args = append(args, "--all-namespaces")
	case opt.namespace != "":
		args = append(args, "--namespace", opt.namespace)
	}
	if opt.selector != "" {
		args = append(args, "--selector", opt.selector)
	}
	raw, err := captureKube(ctx, kube, args...)
	if err != nil {
		return errors.New("could not list IaCStacks; list permission is required for the selected scope")
	}
	var list struct {
		Items json.RawMessage
	}
	if json.Unmarshal(raw, &list) != nil || list.Items == nil {
		return errors.New("invalid IaCStack list")
	}
	var stacks []fleetStack
	if json.Unmarshal(list.Items, &stacks) != nil {
		return errors.New("invalid IaCStack list items")
	}
	rows := make([]fleetRow, 0, len(stacks))
	for _, stack := range stacks {
		if len(validation.IsDNS1123Label(stack.Metadata.Namespace)) != 0 ||
			len(validation.IsDNS1123Subdomain(stack.Metadata.Name)) != 0 ||
			(opt.namespace != "" && stack.Metadata.Namespace != opt.namespace) {
			return errors.New("unexpected IaCStack list identity")
		}
		row := summarizeFleetStack(stack, now)
		if row.Summary == nil {
			// The legacy state/filter columns are retained as raw diagnostics.
			row.executionDisplay, row.driftDisplay = "Unknown", "Unknown"
		}
		drift := row.Summary["drift"] == "Detected" || row.Summary == nil && row.DriftPending != nil && *row.DriftPending
		if opt.state == "" || opt.state == row.State && opt.state != "drift" || opt.state == "drift" && drift {
			rows = append(rows, row)
		}
	}
	sort.Slice(rows, func(i, j int) bool {
		if rows[i].Namespace != rows[j].Namespace {
			return rows[i].Namespace < rows[j].Namespace
		}
		return rows[i].Name < rows[j].Name
	})
	if opt.output == "json" {
		return json.NewEncoder(out).Encode(rows)
	}
	if _, err := fmt.Fprintln(out, "NAMESPACE\tNAME\tSTATE\tCONDITION\tREASON\tCONDITION_AGE_SECONDS\tCONDITION_CURRENT\tDRIFT_PENDING\tWORKFLOW\tSTATUS\tDRIFT"); err != nil {
		return err
	}
	for _, row := range rows {
		age, workflow, drift, current := "-", "-", "-", "-"
		if row.ConditionAgeSeconds != nil {
			age = strconv.FormatInt(*row.ConditionAgeSeconds, 10)
		}
		if row.Workflow != nil {
			workflow = row.Workflow.Namespace + "/" + row.Workflow.Name
		}
		if row.ConditionCurrent != nil {
			current = strconv.FormatBool(*row.ConditionCurrent)
		}
		if row.DriftPending != nil {
			drift = strconv.FormatBool(*row.DriftPending)
		}
		if _, err := fmt.Fprintln(out, strings.Join([]string{row.Namespace, row.Name, row.State,
			terminalCell(row.Condition), terminalCell(row.Reason), age, current, drift, workflow, row.executionDisplay, row.driftDisplay}, "\t")); err != nil {
			return err
		}
	}
	return nil
}
