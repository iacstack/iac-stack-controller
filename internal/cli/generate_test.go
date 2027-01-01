package cli

import (
	"bytes"
	"context"
	"crypto/sha256"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
)

func generateForTest(t *testing.T, dir string, want int, args ...string) {
	t.Helper()
	var out, err bytes.Buffer
	cmd := append([]string{"generate", "workflow", "--output", dir}, args...)
	code := Run(context.Background(), cmd, func(string) string { t.Fatal("environment read"); return "" }, &out, &err)
	if code != want || strings.Contains(out.String()+err.String(), "PRIVATE") || want != 0 && (err.Len() == 0 || out.Len() != 0) {
		t.Fatalf("%d out=%q err=%q", code, out.String(), err.String())
	}
}
func TestWorkflowCatalog(t *testing.T) {
	for _, engine := range []string{"argo", "tekton"} {
		for _, tool := range []string{"opentofu", "terraform"} {
			for _, backend := range []string{"pvc", "s3"} {
				for _, preset := range []string{"manual-approval", "direct-apply", "policy-gate"} {
					name := strings.Join([]string{tool, engine, backend, preset}, "-")
					t.Run(name, func(t *testing.T) {
						args := []string{"--engine", engine, "--tool", tool, "--backend", backend, "--preset", preset}
						if backend == "s3" {
							args = append(args, "--region", "us-east-1", "--bucket", "fixture-state")
						}
						root := t.TempDir()
						a, b := filepath.Join(root, "a"), filepath.Join(root, "b")
						generateForTest(t, a, 0, args...)
						generateForTest(t, b, 0, args...)
						var lock struct {
							Catalog                 map[string]any
							SHA256                  map[string]string
							Entrypoint, KitRevision string
							Runtime                 []string
							Module                  map[string]any
						}
						if e := contractFile(filepath.Join(a, "generation.lock.yaml"), &lock); e != nil {
							t.Fatal(e)
						}
						if lock.Catalog["name"] != name || lock.Catalog["recipe"] != "workflow/v1" || lock.Catalog["contract"] != "iacstack.io/v1beta1" || len(lock.KitRevision) != 40 || lock.Catalog["scripts"].(map[string]any)["revision"] != lock.KitRevision {
							t.Fatal("incomplete catalog")
						}
						for _, p := range []string{"workflow.yaml", "generation.lock.yaml", "README.md", "examples/stack.example.yaml"} {
							x, e := os.ReadFile(filepath.Join(a, p))
							y, f := os.ReadFile(filepath.Join(b, p))
							if e != nil || f != nil || !bytes.Equal(x, y) {
								t.Fatal("unstable", p)
							}
							if p != "generation.lock.yaml" && fmt.Sprintf("%x", sha256.Sum256(x)) != lock.SHA256[p] {
								t.Fatal("digest", p)
							}
							if p == "workflow.yaml" {
								s := string(x)
								for _, bad := range []string{"namespace:", "account-id", ":latest", "kind: Secret", "kind: ConfigMap", "role_arn", "kind: PersistentVolumeClaim"} {
									if strings.Contains(s, bad) {
										t.Fatal(bad)
									}
								}
								if !strings.Contains(s, lock.KitRevision) || strings.Contains(s, "deploy.rego") != (preset == "policy-gate") || strings.Contains(s, "suspend:") != (engine == "argo" && preset != "direct-apply") || strings.Contains(s, "IaCStackApprovalGate") != (engine == "tekton" && preset != "direct-apply") || strings.Contains(s, "claimName: "+name+"-state") != (backend == "pvc") {
									t.Fatal("wrong composition")
								}
							}
						}
						var example struct {
							APIVersion, Kind string
							Metadata         map[string]string
							Spec             api.StackSpec
						}
						if e := contractFile(filepath.Join(a, "examples/stack.example.yaml"), &example); e != nil {
							t.Fatal(e)
						}
						if example.APIVersion != "iacstack.io/v1beta1" || example.Metadata["namespace"] != "" || example.Spec.WorkflowRef == nil || example.Spec.SourceRef.Version != lock.KitRevision || example.Spec.WorkflowRef.Name != name || example.Spec.Reconciliation.Mode != "OnDemand" || example.Spec.Lifecycle.DeletionPolicy != "Retain" {
							t.Fatal("unsafe example")
						}
						for _, verb := range []string{"validate", "test"} {
							var log bytes.Buffer
							if runContract([]string{verb, filepath.Join(a, "workflow.yaml")}, &log, &log) != 0 || !strings.Contains(log.String(), "offline") {
								t.Fatal(log.String())
							}
						}
					})
				}
			}
		}
	}
}

func TestWorkflowOptions(t *testing.T) {
	root := t.TempDir()
	dir := filepath.Join(root, "out")
	sha := strings.Repeat("a", 40)
	for _, flags := range []string{
		"--namespace lab", "--account-id PRIVATE", "--engine invalid", "--backend s3", "--region us-east-1", "--policy-profile basic", "--preset direct-apply --deploy-policy policy.rego", "--tool terraform --tool opentofu", "--scripts-repository https://example.org/scripts", "--preset policy-gate --policy-revision main", "--name Invalid", "--runner-image repo/image:latest", "--scripts-auth-ref Invalid", "--backend s3 --region us-east-1 --bucket owned --storage-class fast",
		"--scripts-repository https://example.org/code --scripts-path dir --scripts-revision main",
		"--scripts-repository https://example.org/code --scripts-path ../other --scripts-revision " + sha,
		"--scripts-repository https://PRIVATE@example.org/code --scripts-path dir --scripts-revision " + sha,
	} {
		generateForTest(t, dir, 2, strings.Fields(flags)...)
		if _, e := os.Stat(dir); !os.IsNotExist(e) {
			t.Fatal("partial output")
		}
	}
	args := strings.Fields("--preset policy-gate --scripts-repository https://example.org/scripts --scripts-path platform/run --scripts-auth-ref script-reader --scripts-revision " + sha + " --policy-repository https://example.org/checks --policy-revision " + strings.Repeat("b", 40) + " --policy-config config/team.yaml --policy-profile ownership --policy-auth-ref policy-reader --deploy-policy team/deploy.rego")
	generateForTest(t, dir, 0, args...)
	generateForTest(t, dir, 5)
	data, e := os.ReadFile(filepath.Join(dir, "generation.lock.yaml"))
	if e != nil {
		t.Fatal(e)
	}
	for _, part := range []string{"platform/run", "script-reader", "policy-reader", "team/deploy.rego", "ownership", "config/team.yaml", "v1.2.1", sha, strings.Repeat("b", 40), "iacstack-reference"} {
		if !bytes.Contains(data, []byte(part)) {
			t.Fatal(part)
		}
	}
}
