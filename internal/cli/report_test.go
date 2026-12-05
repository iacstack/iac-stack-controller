package cli

import (
	"bytes"
	"context"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

const sampleReportPlan = `{
  "format_version":"1.2",
  "complete":false,
  "resource_changes":[
    {"mode":"managed","type":"aws_instance","name":"example","address":"aws_instance.example[\"instance-key-secret\"]","change":{"actions":["create"],"after":{"secret":"raw-value-secret"}}},
    {"mode":"managed","type":"aws_instance","name":"example","change":{"actions":["create"]}},
    {"mode":"managed","type":"aws_vpc","name":"main","change":{"actions":["update"]}},
    {"mode":"managed","type":"aws_s3_bucket","name":"old","change":{"actions":["delete"]}},
    {"mode":"managed","type":"aws_instance","name":"replace_first","change":{"actions":["create","delete"]}},
    {"mode":"managed","type":"aws_instance","name":"replace_second","change":{"actions":["delete","create"]}},
    {"mode":"managed","type":"aws_instance","name":"unchanged","change":{"actions":["no-op"]}},
    {"mode":"data","type":"aws_ami","name":"lookup","change":{"actions":["read"]}},
    {"mode":"managed","type":"<script>unsafe</script>","name":"x","change":{"actions":["future-action-secret"]}}
  ],
  "output_changes":{"key":{"after":"output-value-secret"}}
}`

func TestReportPlanDoesNotRequireIntent(t *testing.T) {
	var out, errOut bytes.Buffer
	getenv := func(string) string { t.Fatal("report accessed the intent environment"); return "" }
	code := run(context.Background(), []string{"report", "plan"}, getenv, strings.NewReader(sampleReportPlan), &out, &errOut)
	if code != 0 || errOut.Len() != 0 {
		t.Fatalf("code = %d, stderr = %q", code, errOut.String())
	}
	report := out.String()
	want := []string{"2 create", "1 update", "1 delete", "2 replace", "1 other", "aws_instance.example", "Incomplete plan.", "Managed resource", "<tr><td>Create</td><td><code>aws_instance.example</code></td><td>2</td></tr>"}
	for _, value := range want {
		if !strings.Contains(report, value) {
			t.Errorf("missing %q", value)
		}
	}
	for _, value := range []string{"instance-key-secret", "raw-value-secret", "output-value-secret", "future-action-secret", "aws_ami", "unchanged", "<script>"} {
		if strings.Contains(report, value) {
			t.Errorf("unexpected %q", value)
		}
	}
}

func TestReportPlanWritesArtifact(t *testing.T) {
	var out, errOut bytes.Buffer
	path := filepath.Join(t.TempDir(), "plan.html")
	code := run(context.Background(), []string{"report", "plan", "--output", path}, os.Getenv, strings.NewReader(`{"format_version":"1.0","planned_values":{}}`), &out, &errOut)
	if code != 0 || out.Len() != 0 || errOut.Len() != 0 {
		t.Fatalf("code = %d, out = %q, stderr = %q", code, out.String(), errOut.String())
	}
	content, err := os.ReadFile(path)
	if err != nil || !strings.Contains(string(content), "No managed resource mutations") {
		t.Fatalf("artifact = %q, err = %v", content, err)
	}
}

func TestReportPlanRejectsInvalidInputs(t *testing.T) {
	for _, input := range []string{
		`{"format_version":"9.0","resource_changes":[]}`,
		`{"format_version":"1.0","values":{}}`,
		`{"format_version":"1.0","resource_changes":[],"errored":true}`,
		`{"format_version":"1.0","planned_values":{}} extra-secret`,
		`not a plan: extra-secret`,
	} {
		t.Run(fmt.Sprintf("input-%d", len(input)), func(t *testing.T) {
			var out, errOut bytes.Buffer
			path := filepath.Join(t.TempDir(), "plan.html")
			code := run(context.Background(), []string{"report", "plan", "--output", path}, os.Getenv, strings.NewReader(input), &out, &errOut)
			if code != exitInvalid || out.Len() != 0 || strings.Contains(errOut.String(), "extra-secret") {
				t.Fatalf("code = %d, out = %q, stderr = %q", code, out.String(), errOut.String())
			}
			if _, err := os.Stat(path); !os.IsNotExist(err) {
				t.Fatalf("unexpected file: %v", err)
			}
		})
	}
}
