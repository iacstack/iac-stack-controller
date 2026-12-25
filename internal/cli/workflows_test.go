package cli

import (
	"bytes"
	"context"
	"fmt"
	"io"
	"strings"
	"testing"
)

func TestNativeDiscovery(t *testing.T) {
	for _, engine := range []string{"argo", "tekton"} {
		for _, op := range []string{"list", "describe"} {
			args := []string{op}
			if op == "describe" {
				args = append(args, "example")
			}
			args = append(args, "-n", "lab", "--engine", engine, "-o", "json")
			var result bytes.Buffer
			err := runWorkflows(context.Background(), args, func(_ context.Context, _ io.Reader, out io.Writer, cmd ...string) error {
				resource := "workflowtemplates.argoproj.io"
				if engine == "tekton" {
					resource = "pipelines.tekton.dev"
				}
				if strings.Join(cmd[:4], " ") != "-n lab get "+resource {
					t.Fatal(cmd)
				}
				body := `{"metadata":{"name":"example","namespace":"lab","uid":"uid-1","generation":2},"spec":{"private":"sensitive"}}`
				if op == "list" {
					body = `{"items":[` + body + `]}`
				}
				_, err := io.WriteString(out, body)
				return err
			}, &result)
			if err != nil || !strings.Contains(result.String(), "example") || strings.Contains(result.String(), "sensitive") {
				t.Fatalf("%v %s", err, result.String())
			}
		}
	}
	denied := func(context.Context, io.Reader, io.Writer, ...string) error { return fmt.Errorf("forbidden") }
	if err := runWorkflows(context.Background(), []string{"list", "-n", "lab"}, denied, io.Discard); err == nil || !strings.Contains(err.Error(), "RBAC") {
		t.Fatal(err)
	}
	if runWorkflows(context.Background(), []string{"describe", "-A", "-n", "lab"}, nil, io.Discard) == nil {
		t.Fatal("accepted invalid name")
	}
}

func TestFailedRootPodAcceptsItsReportedStep(t *testing.T) {
	var wf operatorWorkflow
	wf.Metadata.Name = "failed-run"
	wf.Status.Nodes = map[string]operatorNode{"failed-run": {ID: "failed-run", Name: "failed-run", DisplayName: "failed-run", TemplateName: "plan", Type: "Pod", Phase: "Failed"}}
	for _, selector := range []string{"plan", "failed-run"} {
		rows, err := selectOperatorNodes(wf, operatorOptions{step: selector})
		if err != nil || len(rows) != 1 || rows[0].ID != "failed-run" {
			t.Fatal(selector, rows, err)
		}
	}
	rows, err := selectOperatorNodes(wf, operatorOptions{verbose: true})
	if err != nil || len(rows) != 1 || rows[0].DisplayName != "failed-run" {
		t.Fatal("lost native display name")
	}
}
