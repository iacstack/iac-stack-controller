package contract_test

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestLocalPlatformPlugin(t *testing.T) {
	root, k := localPlugin(t)
	t.Setenv("IACSTACK_INSTALLATION_NAMESPACE", "platform")
	for _, ns := range []string{"platform", "payments"} {
		k("", 0, "create", "namespace", ns)
	}
	k("", 0, "create", "-f", root+"/charts/iacstack-controller/optional/iacstackcomposition.yaml")
	k("", 0, "wait", "--for=condition=Established", "crd/iacstackcompositions.iacstack.io", "--timeout=10s")
	vectors := root + "/tests/contract/conformance/platform-v1/"
	file := func(name string) []byte {
		b, err := os.ReadFile(vectors + name)
		if err != nil {
			t.Fatal(err)
		}
		return b
	}
	var caps map[string]any
	if err := json.Unmarshal(file("capabilities.json"), &caps); err != nil {
		t.Fatal(err)
	}
	caps["readyUntil"] = time.Now().UTC().Add(2 * time.Minute).Format(time.RFC3339)
	raw, _ := json.Marshal(caps)
	k("", 0, "-n", "platform", "create", "configmap", "iacstack-capabilities", "--from-literal=capabilities.json="+string(raw))
	k("", 0, "-n", "platform", "create", "configmap", "payments-public", "--from-file=catalog.json="+vectors+"catalog.json")
	plugin := func(want int, args ...string) []byte {
		return k("", want, append(append([]string{"iacstack"}, args...), "-n", "payments")...)
	}
	plugin(0, "catalog", "list", "--catalog", "payments-public")
	plugin(0, "catalog", "describe", "relational-database", "--version", "1.0.0", "--catalog", "payments-public")
	params := filepath.Join(t.TempDir(), "params.json")
	if err := os.WriteFile(params, []byte(`{"size":"medium","dataClassification":"sensitive"}`), 0600); err != nil {
		t.Fatal(err)
	}
	request := plugin(0, "composition", "generate", "payments-db", "--template", "relational-database", "--version", "1.0.0", "--catalog", "payments-public", "--parameters-file", params, "-o", "yaml")
	path := filepath.Join(t.TempDir(), "request.yaml")
	if err := os.WriteFile(path, request, 0600); err != nil {
		t.Fatal(err)
	}
	plugin(0, "composition", "validate", "-f", path, "--catalog", "payments-public")
	preview := plugin(0, "composition", "preview", "-f", path, "--catalog", "payments-public", "-o", "json")
	var view map[string]any
	if json.Unmarshal(preview, &view) != nil || view["validationScope"] != "PublicSchema" || view["configRevision"] != "demo" || view["specDigest"] == nil {
		t.Fatal("preview mismatch")
	}
	var expected map[string]any
	if json.Unmarshal(file("preview.json"), &expected) != nil || expected["specDigest"] != view["specDigest"] {
		t.Fatal("preview differs from versioned contract")
	}
	k(string(request), 0, "apply", "--server-side", "--dry-run=server", "--validate=strict", "-f", "-", "-n", "payments")
	k(string(request), 0, "create", "--validate=strict", "-f", "-", "-n", "payments")
	admitted := plugin(0, "composition", "describe", "payments-db", "-o", "json")
	var readback map[string]any
	if json.Unmarshal(admitted, &readback) != nil || readback["specDigest"] != view["specDigest"] || readback["uid"] == nil || readback["phase"] == "Ready" {
		t.Fatal("unexpected admitted request")
	}
	plugin(0, "composition", "list", "-o", "json")
	plugin(2, "composition", "history", "payments-db", "-o", "json")
	for _, name := range []string{"network", "db", "app"} {
		dep := map[string]string{"db": "network", "app": "db"}[name]
		stack := "apiVersion: iacstack.io/v1alpha1\nkind: IaCStack\nmetadata: {name: " + name + "}\nspec:\n  sourceRef: {repository: repo, path: .}\n"
		if dep != "" {
			stack += "  dependsOn: [{name: " + dep + "}]\n"
		}
		k(stack, 0, "create", "-n", "payments", "-f", "-")
	}
	impact := plugin(0, "impact", "network", "--outputs", "-o", "json")
	var graph struct {
		Items []struct {
			Depth      int
			Assessment string
		}
	}
	if json.Unmarshal(impact, &graph) != nil || len(graph.Items) != 2 || graph.Items[1].Depth != 2 || graph.Items[1].Assessment != "Possible" {
		t.Fatal("transitive impact")
	}
	plugin(2, "history", "network", "--receipts", "--limit", "10", "-o", "json")
	plugin(2, "history", "network", "--receipts", "--uid", "previous-uid")
	caps["readyUntil"] = time.Now().UTC().Add(-time.Minute).Format(time.RFC3339)
	raw, _ = json.Marshal(caps)
	patch, _ := json.Marshal(map[string]any{"data": map[string]string{"capabilities.json": string(raw)}})
	k("", 0, "-n", "platform", "patch", "configmap", "iacstack-capabilities", "--type=merge", "-p", string(patch))
	plugin(5, "composition", "preview", "-f", path, "--catalog", "payments-public")
}
