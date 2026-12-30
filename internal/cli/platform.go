package cli

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net/url"
	"os"
	"slices"
	"sort"
	"strings"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"github.com/iacstack/iac-stack-controller/internal/catalog"
	"github.com/iacstack/iac-stack-controller/internal/fleet"
	"k8s.io/apimachinery/pkg/util/validation"
	"sigs.k8s.io/yaml"
)

const platformHelp = `kubectl iacstack catalog list|describe [NAME] --catalog CONFIGMAP [--version VERSION] -n NS
kubectl iacstack composition generate NAME --template OFFER --version VERSION --catalog CONFIGMAP --parameters-file FILE -n NS -o yaml
kubectl iacstack composition validate|preview -f FILE --catalog CONFIGMAP -n NS
kubectl iacstack composition list|describe|history [NAME] -n NS [-o json]
kubectl iacstack history STACK --receipts [--attempt ID] [--limit N] [--continue CURSOR] -n NS
kubectl iacstack impact STACK --outputs -n NS
Set IACSTACK_INSTALLATION_NAMESPACE to the trusted installation namespace.
`

type doc = map[string]any

func object(v any) doc    { m, _ := v.(doc); return m }
func asList(v any) []any  { a, _ := v.([]any); return a }
func scalar(v any) string { s, _ := v.(string); return s }
func project(m doc, keys ...string) doc {
	out := doc{}
	for _, k := range keys {
		if m[k] != nil {
			out[k] = m[k]
		}
	}
	return out
}
func hashView(v any) string { b, _ := json.Marshal(v); return catalog.Digest(b) }

const parents = "iacstackcompositions.v1alpha1.iacstack.io"
const stacks = "iacstacks.iacstack.io"

var unavailable = errors.New("Unavailable")
var changedIdentity = errors.New("IdentityChanged")

type platformRead struct {
	ctx                                                                                                                context.Context
	kube                                                                                                               kubeCall
	now                                                                                                                time.Time
	action, name, ns, installation, audience, version, template, file, parameters, format, attempt, child, cursor, uid string
	limit                                                                                                              int
}

func runPlatformCLI(ctx context.Context, args []string, getenv func(string) string, kube kubeCall, out, stderr io.Writer) int {
	if slices.Contains(args, "--help") || len(args) < 2 {
		fmt.Fprint(out, platformHelp)
		return 0
	}
	p := platformRead{ctx: ctx, kube: kube, now: time.Now().UTC(), installation: getenv("IACSTACK_INSTALLATION_NAMESPACE"), action: args[0]}
	args = args[1:]
	if p.action == "composition" || p.action == "catalog" {
		p.action += " " + args[0]
		args = args[1:]
	}
	if len(args) > 0 && !strings.HasPrefix(args[0], "-") {
		p.name = args[0]
		args = args[1:]
	}
	fs := flag.NewFlagSet("platform", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	for k, dest := range map[string]*string{"n": &p.ns, "namespace": &p.ns, "catalog": &p.audience, "version": &p.version, "template": &p.template, "f": &p.file, "parameters-file": &p.parameters, "o": &p.format, "output": &p.format, "attempt": &p.attempt, "child-id": &p.child, "continue": &p.cursor, "uid": &p.uid} {
		fs.StringVar(dest, k, "", "")
	}
	fs.IntVar(&p.limit, "limit", 10, "")
	fs.Bool("receipts", false, "")
	fs.Bool("outputs", false, "")
	fail := func(err error) int {
		fmt.Fprintln(stderr, "iacstack:", err)
		switch {
		case errors.Is(err, catalog.ErrInvalid):
			return exitInvalid
		case errors.Is(err, changedIdentity) || errors.Is(err, errPage):
			return exitRejected
		case errors.Is(err, context.DeadlineExceeded):
			return exitDeadline
		}
		return exitOperational
	}
	if fs.Parse(args) != nil || fs.NArg() != 0 || len(validation.IsDNS1123Label(p.ns)) > 0 || p.limit < 1 || p.limit > 32 || p.name != "" && len(validation.IsDNS1123Subdomain(p.name)) > 0 || p.format != "" && p.format != "json" && !(p.format == "yaml" && p.action == "composition generate") {
		return fail(catalog.ErrInvalid)
	}
	if len(validation.IsDNS1123Label(p.installation)) > 0 {
		return fail(unavailable)
	}
	var caps struct {
		Schema, ControllerVersion, ConfigRevision, Composition, Catalog, OutputContracts, History string
		ReadyUntil                                                                                time.Time
	}
	raw, err := p.config("iacstack-capabilities", "capabilities.json")
	if err != nil {
		return fail(err)
	}
	if json.Unmarshal(raw, &caps) != nil || caps.Schema != "iacstack.io/capabilities/v1" || caps.ControllerVersion != "v0.9.0" || caps.ConfigRevision == "" || !caps.ReadyUntil.After(p.now) || caps.ReadyUntil.After(p.now.Add(180*time.Second)) {
		return fail(errors.New("incompatible or stale capabilities"))
	}
	if strings.HasPrefix(p.action, "composition ") && caps.Composition != "v1alpha1" || strings.HasSuffix(p.action, "history") && caps.History != "v1" || p.action == "impact" && caps.OutputContracts != "v2" {
		return fail(unavailable)
	}
	var result any
	switch p.action {
	case "catalog list", "catalog describe", "composition generate", "composition validate", "composition preview":
		if caps.Catalog != "v1" || len(validation.IsDNS1123Subdomain(p.audience)) != 0 {
			return fail(unavailable)
		}
		result, err = p.readCatalog(caps.ConfigRevision)
	case "composition list":
		result, err = p.list()
	case "history", "impact", "composition history", "composition describe":
		kind := stacks
		if strings.HasPrefix(p.action, "composition ") {
			kind = parents
		}
		root, e := p.get(kind, p.ns, p.name)
		if e != nil {
			return fail(e)
		}
		if uid := scalar(object(root["metadata"])["uid"]); uid == "" || p.uid != "" && p.uid != uid {
			return fail(changedIdentity)
		}
		switch p.action {
		case "impact":
			result, err = p.impact(root)
		case "composition describe":
			result = p.parentView(root)
		default:
			result, err = p.history(root)
		}
	default:
		return fail(catalog.ErrInvalid)
	}
	if err != nil {
		return fail(err)
	}
	if p.format == "yaml" || p.format == "" && p.action == "composition generate" {
		data, e := yaml.Marshal(result)
		if e != nil {
			return fail(catalog.ErrInvalid)
		}
		_, err = out.Write(data)
	} else {
		enc := json.NewEncoder(out)
		if p.format == "" {
			enc.SetIndent("", "  ")
		}
		err = enc.Encode(result)
	}
	if err != nil {
		return fail(unavailable)
	}
	return 0
}
func (p platformRead) get(kind, ns, name string) (doc, error) {
	if len(validation.IsDNS1123Subdomain(name)) != 0 {
		return nil, catalog.ErrInvalid
	}
	b, err := captureKube(p.ctx, p.kube, "-n", ns, "get", kind, name, "-o", "json")
	if errors.Is(err, errRequestForbidden) {
		return nil, errors.New("Forbidden")
	}
	var obj doc
	if err != nil || json.Unmarshal(b, &obj) != nil {
		return nil, unavailable
	}
	m := object(obj["metadata"])
	if m["namespace"] != ns || m["name"] != name {
		return nil, changedIdentity
	}
	return obj, nil
}
func (p platformRead) config(name, key string) ([]byte, error) {
	cm, err := p.get("configmap", p.installation, name)
	if err != nil {
		return nil, err
	}
	return []byte(scalar(object(cm["data"])[key])), nil
}
func (p platformRead) readCatalog(revision string) (any, error) {
	b, err := p.config(p.audience, "catalog.json")
	if err != nil {
		return nil, err
	}
	var index catalog.Index
	if len(b) > 128<<10 || catalog.Strict(b, &index) != nil || index.Schema != "iacstack.io/catalog/v1" || index.ConfigRevision != revision {
		return nil, unavailable
	}
	seen := map[string]bool{}
	for _, e := range index.Entries {
		k := e.Name + "/" + e.Version
		if !e.Ref.Valid() || seen[k] || len(e.ChildIDs) < 1 || len(e.ChildIDs) > 16 {
			return nil, unavailable
		}
		seen[k] = true
	}
	var request catalog.Request
	switch p.action {
	case "catalog list":
		return index, nil
	case "catalog describe":
		p.template = p.name
	case "composition generate":
		if len(validation.IsDNS1123Label(p.name)) > 0 {
			return nil, catalog.ErrInvalid
		}
		request.APIVersion = "iacstack.io/v1alpha1"
		request.Kind = "IaCStackComposition"
		request.Metadata.Name = p.name
		request.Metadata.Namespace = p.ns
		request.Spec.Parameters = doc{}
		if p.parameters != "" {
			data, err := os.ReadFile(p.parameters)
			if err != nil || catalog.Strict(data, &request.Spec.Parameters) != nil {
				return nil, catalog.ErrInvalid
			}
		}
	default:
		data, err := os.ReadFile(p.file)
		if err != nil || catalog.Strict(data, &request) != nil || request.APIVersion != "iacstack.io/v1alpha1" || request.Kind != "IaCStackComposition" || request.Metadata.Namespace != p.ns || len(validation.IsDNS1123Label(request.Metadata.Name)) != 0 || !request.Spec.TemplateRef.Valid() {
			return nil, catalog.ErrInvalid
		}
		p.template, p.version = request.Spec.TemplateRef.Name, request.Spec.TemplateRef.Version
	}
	for _, e := range index.Entries {
		if e.Name != p.template || e.Version != p.version {
			continue
		}
		if p.action == "catalog describe" {
			return e, nil
		}
		if p.action == "composition generate" {
			request.Spec.TemplateRef = e.Ref
		}
		if e.Ref != request.Spec.TemplateRef {
			return nil, changedIdentity
		}
		if _, err := e.Parameters.Resolve(request.Spec.Parameters); err != nil {
			return nil, err
		}
		if request.Spec.Parameters == nil {
			request.Spec.Parameters = doc{}
		}
		if p.action == "composition generate" {
			return request, nil
		}
		return doc{"schema": "iacstack.io/composition-view/v1", "namespace": p.ns, "name": request.Metadata.Name, "templateRef": e.Ref, "validationScope": "PublicSchema", "configRevision": revision, "specDigest": specDigest(request.Spec), "items": e.ChildIDs, "dependencies": e.Dependencies, "suspend": request.Spec.Suspend, "observedAt": p.now, "partial": false}, nil
	}
	return nil, unavailable
}

// The admitted API object is a map. Canonicalize typed CLI fields in the
// same order and include CRD defaults before comparing a preview to readback.
func specDigest(spec any) string {
	b, err := json.Marshal(spec)
	if err != nil {
		return ""
	}
	var normalized doc
	if json.Unmarshal(b, &normalized) != nil || normalized == nil {
		return ""
	}
	if normalized["parameters"] == nil {
		normalized["parameters"] = doc{}
	}
	if normalized["suspend"] == nil {
		normalized["suspend"] = false
	}
	return hashView(normalized)
}

func (p platformRead) parentView(parent doc) doc {
	m, st := object(parent["metadata"]), object(parent["status"])
	view := project(m, "uid", "generation", "name", "namespace")
	view["specDigest"] = specDigest(parent["spec"])
	view["observedAt"], view["schema"], view["templateRef"] = p.now, "iacstack.io/composition-view/v1", object(parent["spec"])["templateRef"]
	for _, k := range []string{"phase", "reason", "nextAction", "renderDigest", "observedGeneration", "conditions", "template"} {
		view[k] = st[k]
	}
	view["items"] = asList(st["children"])
	ref, obs := object(view["templateRef"]), object(st["template"])
	partial := st["observedGeneration"] != m["generation"] || obs["digest"] != ref["digest"] || obs["version"] != ref["version"] || len(asList(view["items"])) == 0
	for _, v := range asList(view["items"]) {
		x := object(v)
		if x["uid"] == nil || x["generation"] == nil || x["generation"] != x["observedGeneration"] {
			partial = true
		}
	}
	if partial && view["phase"] == "Ready" {
		view["phase"] = "Partial"
		view["reason"] = "Stale"
	}
	view["partial"] = partial
	return view
}
func (p platformRead) list() (doc, error) {
	path := fmt.Sprintf("/apis/iacstack.io/v1alpha1/namespaces/%s/iacstackcompositions?limit=%d&continue=%s", p.ns, p.limit, url.QueryEscape(p.cursor))
	raw, err := captureKube(p.ctx, p.kube, "get", "--raw", path)
	var result doc
	if err != nil || json.Unmarshal(raw, &result) != nil {
		return nil, unavailable
	}
	rows := []any{}
	for _, it := range asList(result["items"]) {
		row := p.parentView(object(it))
		if row["namespace"] != p.ns {
			return nil, changedIdentity
		}
		rows = append(rows, row)
	}
	return doc{"items": rows, "schema": "iacstack.io/composition-view/v1", "namespace": p.ns, "observedAt": p.now, "partial": false, "nextCursor": object(result["metadata"])["continue"]}, nil
}

var errPage = errors.New("PageChanged: restart pagination")

func (p platformRead) history(root doc) (doc, error) {
	m := object(root["metadata"])
	uid := scalar(m["uid"])
	composed := p.action == "composition history"
	if composed && p.attempt != "" && p.child == "" || !composed && p.child != "" || p.attempt != "" && p.cursor != "" {
		return nil, catalog.ErrInvalid
	}
	view := doc{"schema": "iacstack.io/history-view/v1", "namespace": p.ns, "uid": uid, "observedAt": p.now, "partial": false, "availability": "Unavailable"}
	rows := []doc{}
	live := []doc{}
	windows := []doc{}
	collect := func(stack doc, child string) error {
		meta, st := object(stack["metadata"]), object(stack["status"])
		window := object(st["executionHistory"])
		if len(window) > 0 && (window["schema"] != "iacstack.io/history/v1" || window["stackUID"] != meta["uid"]) {
			return changedIdentity
		}
		detail := project(window, "evictedThrough", "coverageStartedAt", "partial", "reason", "nextOrdinal")
		detail["uid"] = meta["uid"]
		if child != "" {
			detail["childID"] = child
		}
		windows = append(windows, detail)
		if len(window) == 0 || window["partial"] == true {
			view["partial"] = true
		}
		for _, key := range []string{"execution", "check"} {
			record := object(st[key])
			if len(record) == 0 || record["closure"] == "Confirmed" {
				continue
			}
			if composed && object(record["composition"])["uid"] != uid {
				continue
			}
			row := project(record, "sequence", "trigger", "phase", "closure", "reason", "acceptedAt", "scheduledAt")
			row["stackUID"], row["childID"], row["kind"] = meta["uid"], child, key
			live = append(live, row)
		}
		for _, it := range asList(window["items"]) {
			item := object(it)
			if composed && (object(item["composition"])["uid"] != uid || object(item["composition"])["childID"] != child) {
				continue
			}
			if p.attempt != "" && item["id"] != p.attempt {
				continue
			}
			expiry, err := time.Parse(time.RFC3339Nano, scalar(item["expiresAt"]))
			if err != nil {
				view["partial"] = true
				continue
			}
			if !expiry.After(p.now) {
				if p.attempt != "" {
					view["availability"] = "Expired"
				}
				continue
			}
			row := project(item, "id", "ordinal", "operation", "trigger", "origin", "sequence", "attempt", "generation", "baseSequence", "requestRef", "intentHash", "revision", "resolvedRevision", "engine", "nativeRef", "integrationDigest", "composition", "scheduledAt", "startedAt", "finishedAt", "observationEndedAt", "recordedAt", "expiresAt", "closure", "outcome", "reason", "nativePhase", "approvalRef", "evidenceRefs", "partial")
			row["stackUID"] = meta["uid"]
			rows = append(rows, row)
		}
		return nil
	}
	if composed {
		status := object(root["status"])
		for _, raw := range asList(status["children"]) {
			child := object(raw)
			id := scalar(child["id"])
			if p.child != "" && p.child != id {
				continue
			}
			if child["uid"] == nil {
				view["partial"] = true
				continue
			}
			x, e := p.get(stacks, p.ns, scalar(child["name"]))
			if e != nil {
				if p.child != "" {
					return nil, e
				}
				view["partial"] = true
				continue
			}
			meta := object(x["metadata"])
			marks := object(meta["annotations"])
			if meta["uid"] != child["uid"] || marks["iacstack.io/composition-uid"] != uid || marks["iacstack.io/composition-childID"] != id {
				return nil, changedIdentity
			}
			if err := collect(x, id); err != nil {
				return nil, err
			}
		}
		again, e := p.get(parents, p.ns, p.name)
		if e != nil {
			return nil, e
		}
		if object(again["metadata"])["uid"] != uid {
			return nil, changedIdentity
		}
		if object(again["metadata"])["generation"] != m["generation"] || hashView(object(again["status"])["children"]) != hashView(status["children"]) {
			return nil, errPage
		}
	} else if err := collect(root, ""); err != nil {
		return nil, err
	}
	sort.Slice(rows, func(i, j int) bool {
		a, b := rows[i], rows[j]
		ta, _ := time.Parse(time.RFC3339Nano, scalar(a["recordedAt"]))
		tb, _ := time.Parse(time.RFC3339Nano, scalar(b["recordedAt"]))
		if !ta.Equal(tb) {
			return ta.After(tb)
		}
		if a["stackUID"] != b["stackUID"] {
			return scalar(a["stackUID"]) < scalar(b["stackUID"])
		}
		ai, _ := a["ordinal"].(float64)
		bi, _ := b["ordinal"].(float64)
		return ai > bi
	})
	fingerprint := hashView([]any{p.ns, p.name, uid, m["generation"], p.child, windows, rows})
	cursor := func(row doc) string {
		raw, _ := json.Marshal([]any{"v1", fingerprint, row["stackUID"], row["ordinal"]})
		return base64.RawURLEncoding.EncodeToString(raw)
	}
	start := 0
	if p.cursor != "" {
		for i, row := range rows {
			if cursor(row) == p.cursor {
				start = i + 1
				break
			}
		}
		if start == 0 || start >= len(rows) {
			return nil, errPage
		}
	}
	end := min(len(rows), start+p.limit)
	if end < len(rows) {
		view["nextCursor"] = cursor(rows[end-1])
	}
	view["items"], view["live"], view["windows"] = rows[start:end], live, windows
	if len(rows) > 0 {
		view["availability"] = "Recorded"
	}
	return view, nil
}
func (p platformRead) impact(root doc) (doc, error) {
	uid := object(root["metadata"])["uid"]
	raw, err := captureKube(p.ctx, p.kube, "-n", p.ns, "get", stacks, "-o", "json")
	var snapshot struct{ Items []json.RawMessage }
	if err != nil || json.Unmarshal(raw, &snapshot) != nil {
		return nil, unavailable
	}
	graph := fleet.Graph{}
	nodes := map[string]doc{}
	partial := false
	for _, item := range snapshot.Items {
		var node doc
		var definition struct {
			Spec struct{ DependsOn []api.Dependency }
		}
		if json.Unmarshal(item, &node) != nil || json.Unmarshal(item, &definition) != nil || object(node["metadata"])["namespace"] != p.ns {
			partial = true
			continue
		}
		name := scalar(object(node["metadata"])["name"])
		nodes[name] = node
		graph[name] = definition.Spec.DependsOn
	}
	if object(nodes[p.name]["metadata"])["uid"] != uid {
		return nil, changedIdentity
	}
	depths, cycle := graph.Descendants(p.name)
	rows := []doc{}
	for name, d := range depths {
		target := nodes[name]
		meta := object(target["metadata"])
		row := project(meta, "name", "uid", "generation")
		row["depth"] = d
		row["assessment"] = "Possible"
		row["checkState"] = "NotRequested"
		row["reason"] = "Transitive"
		if d == 1 {
			row["assessment"], row["checkState"], row["reason"] = "Unknown", "Unknown", "Unavailable"
			projection := object(object(target["status"])["dependencyImpactV2"])
			if projection["schema"] != "iacstack.io/impact/v2" || projection["partial"] == true {
				partial = true
			}
			for _, raw := range asList(projection["items"]) {
				edge := object(raw)
				if edge["sourceUID"] != uid || edge["targetUID"] != meta["uid"] || edge["targetGeneration"] != meta["generation"] {
					continue
				}
				if seq := edge["sourceSequence"]; seq != nil && seq != object(object(nodes[p.name]["status"])["execution"])["sequence"] {
					partial = true
					continue
				}
				for k, v := range project(edge, "assessment", "reason", "checkState", "checkRef", "sourceSequence", "eventDigest", "observedAt", "changedKeys") {
					row[k] = v
				}
			}
		}
		rows = append(rows, row)
	}
	sort.Slice(rows, func(i, j int) bool {
		a, b := rows[i], rows[j]
		if a["depth"] == b["depth"] {
			return scalar(a["name"]) < scalar(b["name"])
		}
		return a["depth"].(int) < b["depth"].(int)
	})
	return doc{"schema": "iacstack.io/impact/v2", "uid": uid, "namespace": p.ns, "observedAt": p.now, "cycle": cycle, "partial": partial, "items": rows}, nil
}
