package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"reflect"

	"github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

func submitRetry(ctx context.Context, opt operatorOptions, kube kubeCall, raw []byte, out io.Writer) error {
	var s unstructured.Unstructured
	if s.UnmarshalJSON(raw) != nil {
		return errors.New("invalid stack")
	}
	run, _, _ := unstructured.NestedMap(s.Object, "status", "execution")
	uid, _, _ := unstructured.NestedString(run, "workflowUID")
	name, _, _ := unstructured.NestedString(run, "workflow")
	if opt.executionUID != "" && opt.executionUID != uid {
		return errors.New("execution UID changed")
	}
	gen, _, _ := unstructured.NestedInt64(run, "intent", "generation")
	if run["retryEligible"] != true || gen != s.GetGeneration() {
		reason, _, _ := unstructured.NestedString(run, "retryBlockedReason")
		if !reasonCode.MatchString(reason) {
			reason = "EvidenceUnavailable"
		}
		return fmt.Errorf("retry unavailable (%s), inspect kubectl iacstack status", reason)
	}
	q := execution.Object("IaCStackRetryRequest")
	q.SetNamespace(opt.namespace)
	q.SetName("retry-" + name)
	q.Object["spec"] = execution.RetrySpec(run)
	wire, err := q.MarshalJSON()
	if err != nil {
		return err
	}
	var buf bytes.Buffer
	err = kube(ctx, bytes.NewReader(wire), &buf, "-n", opt.namespace, "create", "--validate=strict", "-f", "-", "-o", "json")
	result := buf.Bytes()
	if err != nil {
		result, err = captureKube(ctx, kube, "-n", opt.namespace, "get", "iacstackretryrequests.iacstack.io", q.GetName(), "-o", "json")
		if err != nil {
			return fmt.Errorf("could not confirm retry %s, inspect this name before retrying", q.GetName())
		}
	}
	var saved unstructured.Unstructured
	if saved.UnmarshalJSON(result) != nil || saved.GroupVersionKind() != q.GroupVersionKind() || saved.GetName() != q.GetName() || saved.GetNamespace() != opt.namespace || saved.GetUID() == "" || !reflect.DeepEqual(saved.Object["spec"], q.Object["spec"]) {
		return errors.New("conflicting retry request")
	}
	phase, _, _ := unstructured.NestedString(saved.Object, "status", "phase")
	if phase == "" {
		phase = "Submitted"
	}
	if opt.output == "json" {
		return json.NewEncoder(out).Encode(map[string]any{"name": saved.GetName(), "namespace": opt.namespace, "phase": phase, "spec": q.Object["spec"], "failure": run["reason"]})
	}
	_, err = fmt.Fprintf(out, "%s/%s retryRequestPhase=%s generation=%d attempt=%v execution=%s failure=%v request=%s\n", opt.namespace, opt.stack, terminalCell(phase), gen, run["attempt"], uid, run["reason"], q.GetName())
	return err
}
