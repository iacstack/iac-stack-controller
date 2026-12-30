package controller

import (
	"encoding/json"
	"fmt"
	"github.com/iacstack/iac-stack-controller/internal/fleet"

	"regexp"
	"slices"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	execengine "github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime"
)

const revision = api.RevisionAnnotation
const finalizer = "iacstack.io/iacstack-cleanup"

type M = map[string]any

func obj(v any) M {
	m, _ := v.(map[string]any)
	if m == nil {
		return M{}
	}
	return m
}
func str(v any) string { s, _ := v.(string); return s }
func yes(v any) bool   { b, _ := v.(bool); return b }
func num(v any) int64 {
	switch n := v.(type) {
	case int64:
		return n
	case float64:
		return int64(n)
	case int:
		return int64(n)
	}
	return 0
}
func arr(v any) []any                         { a, _ := v.([]any); return a }
func copyMap(m M) M                           { return runtime.DeepCopyJSON(m) }
func canonical(v any) string                  { b, _ := json.Marshal(v); return string(b) }
func equal(a, b any) bool                     { return canonical(a) == canonical(b) }
func StackObject() *unstructured.Unstructured { return stackObject() }
func stackObject() *unstructured.Unstructured {
	o := &unstructured.Unstructured{}
	o.SetGroupVersionKind(api.StackGVK)
	return o
}
func stackList() *unstructured.UnstructuredList {
	o := &unstructured.UnstructuredList{}
	o.SetGroupVersionKind(api.StackListGVK)
	return o
}
func specOf(o *unstructured.Unstructured) (api.StackSpec, error) {
	var s api.StackSpec
	spec, _, err := unstructured.NestedMap(o.Object, "spec")
	if err != nil {
		return s, err
	}
	if err = api.NormalizeSpec(spec); err != nil {
		return s, err
	}
	err = runtime.DefaultUnstructuredConverter.FromUnstructured(spec, &s)
	if err == nil {
		err = validateFilters(s)
	}
	return s, err
}

func validateFilters(s api.StackSpec) error {
	count := 0
	for _, edge := range s.DependsOn {
		if edge.CheckOutputKeys == nil {
			continue
		}
		count += len(edge.CheckOutputKeys)
		if count > 32 || !edge.CheckOnOutputChange || len(edge.CheckOutputKeys) == 0 || api.ValidateOutputNames(edge.CheckOutputKeys) != nil {
			return fmt.Errorf("invalid checkOutputKeys")
		}
		for _, ref := range s.InputRefs {
			if ref.Stack == edge.Name && !slices.Contains(edge.CheckOutputKeys, ref.Output) {
				return fmt.Errorf("incomplete checkOutputKeys")
			}
		}
	}
	return nil
}

var durationPattern = regexp.MustCompile("^([0-9]+[smh])+$")

func duration(v string) (time.Duration, error) {
	if !durationPattern.MatchString(v) {
		return 0, fmt.Errorf("duração inválida: %s", v)
	}
	d, e := time.ParseDuration(v)
	if e != nil || d <= 0 || d > 24*time.Hour {
		return 0, fmt.Errorf("duração fora do limite: %s", v)
	}
	return d, nil
}
func fallback(v, d string) string {
	if v == "" {
		return d
	}
	return v
}

// Intent registra a intenção declarativa. Referências e inputs são opacos.
func Intent(o *unstructured.Unstructured) (M, error) {
	s, err := specOf(o)
	if err != nil {
		return nil, err
	}
	deleting := !o.GetDeletionTimestamp().IsZero()
	op := execengine.Apply
	switch {
	case deleting && s.Lifecycle.DeletionPolicy != api.DeletionPolicyDestroy:
		op = execengine.Retain
	case deleting || s.Lifecycle.Destroy:
		op = execengine.Destroy
	}
	if op != execengine.Retain {
		if v, present := obj(o.Object["spec"])["inputs"]; present && v == nil {
			return nil, fmt.Errorf("inputs must be a JSON object")
		}
		if err := api.ValidateOutputReferences(o.GetName(), s.Inputs, s.AllowedOverrides, s.DependsOn, s.InputRefs); err != nil {
			return nil, err
		}
		if err := execengine.ValidateExecutionDataNames(s.ExecutionData); err != nil {
			return nil, err
		}
		if err := api.ValidateOutputNames(s.Outputs); err != nil {
			return nil, err
		}
		if err := api.ValidateInputs(s.Inputs); err != nil {
			return nil, err
		}
		if err := validateRunConfiguration(o); err != nil {
			return nil, err
		}
	}
	if op != execengine.Retain && (s.SourceRef.Repository == "" ||
		!api.ValidModulePath(s.SourceRef.Path)) {
		return nil, fmt.Errorf("fonte ou caminho inválido")
	}
	s.SourceRef.Version = fallback(s.SourceRef.Version, "latest")
	if s.Inputs == nil {
		s.Inputs = map[string]any{}
	}
	intent := &execengine.Intent{
		Stack: o.GetName(), Namespace: o.GetNamespace(), UID: string(o.GetUID()),
		Generation: o.GetGeneration(), RevisionAnnotation: o.GetAnnotations()[revision],
		Deleting: deleting, WorkflowRef: s.WorkflowRef, SourceRef: s.SourceRef, Inputs: s.Inputs, Outputs: s.Outputs, ExecutionData: s.ExecutionData, InputRefs: s.InputRefs, Operation: op,
	}
	declared, err := runtime.DefaultUnstructuredConverter.ToUnstructured(intent)
	if err != nil {
		return nil, err
	}
	if op == execengine.Destroy {
		return restoreDestroyInputs(o, declared)
	}
	return declared, nil
}

// Current definition for an already reserved execution. Do not rewrite
// its wire intent, original hash or evidence when only the timer changed.
func sameDefinition(stack *unstructured.Unstructured, desired, run M) bool {
	frozen := obj(run["intent"])
	if len(obj(run["runRequest"])) > 0 {
		frozen = obj(run["baseIntent"])
	}
	if !execengine.MatchesGeneration(stack, num(frozen["generation"]), run) {
		return false
	}
	comparison := comparableDefinitionIntent(frozen)
	comparison["generation"] = desired["generation"]
	return equal(comparison, comparableDefinitionIntent(desired))
}

func knownTrigger(value string) bool {
	switch value {
	case "GitOps", "RunRequest", "OnDemand", "DriftCheck", "Retry", "ManualRetry", "DependencyReady":
		return true
	}
	return false
}

// Read just the frozen wire envelope. Unknown status fields stay on the
// unstructured object and are never rewritten through this projection.
func requestFor(run M) (execengine.Request, error) {
	invalid := fmt.Errorf("invalid execution identity")
	sequence, seqOK := run["sequence"].(int64)
	attempt, attemptOK := run["attempt"].(int64)
	if !seqOK || sequence <= 0 || !attemptOK || attempt < 0 || attempt >= sequence {
		return execengine.Request{}, invalid
	}
	// Missing origin on legacy retries stays conservatively periodic. Invalid
	// origins must not turn a scheduled remediation into an explicit request.
	trigger := str(run["trigger"])
	if !knownTrigger(trigger) {
		return execengine.Request{}, invalid
	}
	if origin, present := run["origin"]; present {
		retry := trigger == "Retry" || trigger == "ManualRetry" || trigger == "DependencyReady"
		if !knownTrigger(str(origin)) || (!retry && origin != trigger) {
			return execengine.Request{}, invalid
		}
	}
	wire := M{"workflow": run["workflow"], "intentHash": run["intentHash"], "intent": run["intent"]}
	for _, key := range []string{"binding", "pinnedReference"} {
		if v, ok := run[key]; ok {
			wire[key] = v
		}
	}
	raw, err := json.Marshal(wire)
	if err != nil {
		return execengine.Request{}, invalid
	}
	if len(raw) > execengine.MaxRequestBytes {
		return execengine.Request{}, errRequestTooLarge
	}
	req, err := execengine.DecodeRequest(raw, "")
	if err != nil || req.Identity != execengine.AttemptIdentity(obj(run["intent"]), sequence) {
		return execengine.Request{}, invalid
	}
	if uid, ok := run["workflowUID"]; ok {
		req.NativeUID = str(uid)
		if !execengine.ValidOpaque(req.NativeUID) {
			return execengine.Request{}, invalid
		}
	}
	if children, ok := run["children"]; ok {
		req.Children, ok = children.(M)
		if !ok {
			return execengine.Request{}, invalid
		}
	}
	if binding := req.Intent.RunRequest; binding != nil {
		if !equal(obj(run["intent"])["runRequest"], run["runRequest"]) || binding.BaseIntentHash != intentDigest(run["baseIntent"]) {
			return execengine.Request{}, invalid
		}
	} else if run["runRequest"] != nil || run["baseIntent"] != nil {
		return execengine.Request{}, invalid
	}
	return req, nil
}

func retryDelay(p api.RetryPolicy, attempt int64) (time.Duration, error) {
	if p.Strategy == "None" || attempt >= int64(p.MaxRetries) {
		return 0, nil
	}
	d, e := duration(fallback(p.Interval, "10s"))
	if e != nil {
		return 0, e
	}
	if fallback(p.Strategy, "ExponentialBackoff") == "ExponentialBackoff" {
		max, e := duration(fallback(p.MaxInterval, "5m"))
		if e != nil {
			return 0, e
		}
		for i := int64(0); i < attempt && d < max; i++ {
			d *= 2
		}
		if d > max {
			d = max
		}
	}
	return d, nil
}
func execution(d, old M, trigger string, attempt int64) M {
	sequence := num(old["sequence"]) + 1
	id := execengine.AttemptIdentity(d, sequence)
	return M{"intent": d, "intentHash": id.IntentHash, "workflow": id.Workflow, "sequence": sequence, "attempt": attempt, "trigger": trigger, "phase": string(execengine.Pending)}
}
func conditionTrue(o *unstructured.Unstructured, kind string) bool {
	status := obj(o.Object["status"])
	for _, v := range arr(status["conditions"]) {
		c := obj(v)
		if str(c["type"]) == kind && str(c["status"]) == "True" && num(c["observedGeneration"]) == o.GetGeneration() {
			return true
		}
	}
	return false
}

// dependencyReason usa apenas o grafo do namespace e as intenções vigentes.
func dependencyReason(all []unstructured.Unstructured, o *unstructured.Unstructured, spec api.StackSpec, op string) string {
	if op == string(execengine.Retain) {
		return ""
	}
	type entry struct {
		object *unstructured.Unstructured
		spec   api.StackSpec
	}
	nodes := make(map[string]entry, len(all))
	for i := range all {
		item := &all[i]
		if item.GetNamespace() == o.GetNamespace() {
			if s, err := specOf(item); err == nil {
				nodes[item.GetName()] = entry{item, s}
			}
		}
	}
	graph := fleet.Graph{}
	for name, node := range nodes {
		graph[name] = node.spec.DependsOn
	}
	if graph.Cycle(o.GetName()) {
		return "DependencyCycle"
	}
	current := func(other *unstructured.Unstructured, condition string) bool {
		status := obj(other.Object["status"])
		wanted, err := Intent(other)
		return err == nil && num(status["observedGeneration"]) == other.GetGeneration() &&
			sameDefinition(other, wanted, obj(status["execution"])) && conditionTrue(other, condition)
	}
	if op == string(execengine.Apply) {
		for _, dep := range spec.DependsOn {
			other := nodes[dep.Name].object
			if other == nil || !other.GetDeletionTimestamp().IsZero() || !current(other, "Ready") {
				return "DependencyBlocked"
			}
		}
	}
	if op == string(execengine.Destroy) {
		for _, node := range nodes {
			for _, dep := range node.spec.DependsOn {
				if dep.Name == o.GetName() && !current(node.object, "Destroyed") {
					return "DependencyBlocked"
				}
			}
		}
	}
	return ""
}

// Invalid references must not be interpreted as a request for a default.
func stackReference(o *unstructured.Unstructured) string {
	s, err := specOf(o)
	if err != nil {
		return "!"
	}
	if s.WorkflowRef == nil {
		return ""
	}
	return s.WorkflowRef.Name
}
