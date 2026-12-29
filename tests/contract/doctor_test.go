package contract_test

import (
	"context"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"k8s.io/client-go/tools/clientcmd"
	api "k8s.io/client-go/tools/clientcmd/api"
	"sigs.k8s.io/controller-runtime/pkg/envtest"
)

func localPlugin(t *testing.T) (string, func(string, int, ...string) []byte) {
	t.Helper()
	if os.Getenv("KUBEBUILDER_ASSETS") == "" {
		t.Skip("requires local envtest assets and kubectl")
	}
	if _, err := exec.LookPath("kubectl"); err != nil {
		t.Skip("requires kubectl")
	}
	root, err := filepath.Abs("../..")
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithTimeout(t.Context(), 2*time.Minute)
	t.Cleanup(cancel)
	tmp := t.TempDir()
	// Exercise the checkout, never a plugin from the host or another release.
	build := exec.CommandContext(ctx, "go", "build", "-mod=readonly", "-o", filepath.Join(tmp, "kubectl-iacstack"), "./cmd/iacstack")
	build.Dir = root
	if out, err := build.CombinedOutput(); err != nil {
		t.Fatalf("build: %v %s", err, out)
	}
	t.Setenv("PATH", tmp+string(os.PathListSeparator)+os.Getenv("PATH"))
	local := false
	env := &envtest.Environment{UseExistingCluster: &local, CRDDirectoryPaths: []string{root + "/config/crd"}, ErrorIfCRDPathMissing: true}
	cfg, e := env.Start()
	if e != nil {
		t.Fatal(e)
	}
	t.Cleanup(func() {
		if err := env.Stop(); err != nil {
			t.Error(err)
		} else {
			t.Log("envtest stopped")
		}
	})
	if !strings.HasPrefix(cfg.Host, "https://127.0.0.1:") {
		t.Fatal("local only")
	}

	kc := filepath.Join(tmp, "config")
	c := api.NewConfig()
	c.Clusters["fixture"] = &api.Cluster{Server: cfg.Host, CertificateAuthorityData: cfg.CAData}
	c.AuthInfos["fixture"] = &api.AuthInfo{ClientCertificateData: cfg.CertData, ClientKeyData: cfg.KeyData}
	c.Contexts["fixture"] = &api.Context{Cluster: "fixture", AuthInfo: "fixture"}
	c.CurrentContext = "fixture"
	if err := clientcmd.WriteToFile(*c, kc); err != nil {
		t.Fatal(err)
	}
	t.Setenv("KUBECONFIG", kc)
	t.Setenv("HOME", tmp)
	k := func(body string, want int, args ...string) []byte {
		cmd := exec.CommandContext(ctx, "kubectl", args...)
		cmd.Stdin = strings.NewReader(body)
		out, err := cmd.Output()
		if cmd.ProcessState == nil || cmd.ProcessState.ExitCode() != want {
			t.Fatalf("%v: expected exit %d, got %v", args, want, err)
		}
		return out
	}
	return root, k
}

func TestLocalDoctor(t *testing.T) {
	root, k := localPlugin(t)
	for _, n := range []string{"team", "tekton", "argo", "iacstack-system"} {
		k("", 0, "create", "namespace", n)
	}
	for _, n := range []string{"tekton", "argo"} {
		k("", 0, "create", "serviceaccount", "iacstack-runner", "-n", n)
	}
	k("", 0, "create", "deployment", "iacstack-controller", "--image=fixture", "-n", "iacstack-system")
	k("", 0, "patch", "deployment", "iacstack-controller", "-n", "iacstack-system", "--subresource=status", "--type=merge", "-p", `{"status":{"replicas":1,"readyReplicas":1,"availableReplicas":1}}`)
	crd := func(group, v, kind string) {
		singular := strings.ToLower(kind)
		name := singular + "s." + group
		k("apiVersion: apiextensions.k8s.io/v1\nkind: CustomResourceDefinition\nmetadata: {name: "+name+"}\nspec:\n  group: "+group+"\n  scope: Namespaced\n  names: {kind: "+kind+", singular: "+singular+", plural: "+singular+"s}\n  versions:\n  - name: "+v+"\n    served: true\n    storage: true\n    schema:\n      openAPIV3Schema: {type: object, x-kubernetes-preserve-unknown-fields: true}\n", 0, "create", "-f", "-")
		k("", 0, "wait", "--for=condition=Established", "crd/"+name, "--timeout=10s")
	}
	crd("tekton.dev", "v1", "Pipeline")
	crd("argoproj.io", "v1alpha1", "WorkflowTemplate")
	k("", 0, "create", "-f", root+"/examples/tekton/pipeline.yaml", "-n", "tekton")
	k("apiVersion: argoproj.io/v1alpha1\nkind: WorkflowTemplate\nmetadata: {name: governed}\nspec:\n  serviceAccountName: iacstack-runner\n  entrypoint: main\n  arguments: {parameters: [{name: intent}]}\n  templates: [{name: main, container: {image: fixture}}]\n", 0, "create", "-f", "-", "-n", "argo")
	check := func(engine, name string, want int, status, reason string) {
		out := k("", want, "iacstack", "doctor", "-n", "team", "--engine", engine, "--workflow", "governed", "-o", "json")
		var rows []struct{ Check, Status, Reason string }
		if err := json.Unmarshal(out, &rows); err != nil {
			t.Fatal(err)
		}
		found := false
		for _, r := range rows {
			if r.Check == "customresourcedefinition/"+name {
				if found || r.Status != status || r.Reason != reason {
					t.Fatalf("unexpected observation %+v", r)
				}
				found = true
			} else if r.Status != "PASS" && !(r.Check == "execution" && r.Status == "WARN" && r.Reason == "NotExecuted") {
				t.Fatalf("unexpected unrelated check %+v", r)
			}
		}
		if !found {
			t.Fatalf("missing observation for %s", name)
		}
		t.Logf("%s %s %s exit=%d", engine, status, reason, want)
	}
	for _, tc := range []struct{ engine, group, kind, version string }{
		{"argo", "argoproj.io", "Workflow", "v1alpha1"},
		{"tekton", "tekton.dev", "PipelineRun", "v1"},
	} {
		name := strings.ToLower(tc.kind) + "s." + tc.group
		check(tc.engine, name, 5, "FAIL", "NotFound")
		crd(tc.group, tc.version, tc.kind)
		check(tc.engine, name, 0, "PASS", "Observed")
		// Keep a different served version available. The adapter requires its exact version.
		k("", 0, "patch", "crd", name, "--type=json", "-p", `[{"op":"add","path":"/spec/versions/-","value":{"name":"v2","served":true,"storage":false,"schema":{"openAPIV3Schema":{"type":"object","x-kubernetes-preserve-unknown-fields":true}}}},{"op":"replace","path":"/spec/versions/0/served","value":false}]`)
		check(tc.engine, name, 5, "FAIL", "IncompatibleOrNotReady")
	}
}

// Discovery prefers beta even for stacks written by an alpha client.
func TestRunPreferredVersion(t *testing.T) {
	_, k := localPlugin(t)
	for _, version := range []string{"v1alpha1", "v1beta1"} {
		ns := "typed-" + version
		k("", 0, "create", "namespace", ns)
		k("apiVersion: iacstack.io/"+version+"\nkind: IaCStack\nmetadata: {name: typed}\nspec:\n  sourceRef: {repository: fixture}\n  reconciliation: {mode: OnDemand}\n  inputs: {replicas: 0}\n  allowedOverrides: {replicas: {enum: [2]}}\n", 0, "create", "-n", ns, "-f", "-")
		if got := string(k("", 0, "get", "iacstacks.iacstack.io", "typed", "-n", ns, "-o", "jsonpath={.apiVersion}")); got != "iacstack.io/v1beta1" {
			t.Fatalf("unexpected discovery: %q", got)
		}
		var uid string
		for _, want := range []string{"Created", "Existing"} {
			out := k("", 0, "iacstack", "run", "typed", "-n", ns, "--name", "event", "-o", "json", "--input-json", "replicas=2")
			var row struct{ UID, Submission string }
			if json.Unmarshal(out, &row) != nil || row.Submission != want || row.UID == "" || uid != "" && uid != row.UID {
				t.Fatal("unexpected request identity or replay")
			}
			uid = row.UID
		}
	}
}
