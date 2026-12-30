package cli

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"strings"
	"testing"
	"time"
)

func TestReceiptPages(t *testing.T) {
	now := time.Now().UTC()
	item := func(id string, ord float64, delta time.Duration) doc {
		return doc{"id": id, "ordinal": ord, "recordedAt": now.Format(time.RFC3339Nano), "expiresAt": now.Add(delta).Format(time.RFC3339Nano), "authorization": "CANARY"}
	}
	window := doc{"schema": "iacstack.io/history/v1", "stackUID": "current", "items": []any{item("run-1", 1, -time.Minute), item("run-2", 2, time.Minute), item("run-3", 3, time.Minute)}}
	root := doc{"metadata": doc{"uid": "current"}, "status": doc{"executionHistory": window}}
	p := platformRead{action: "history", name: "a", ns: "team", limit: 1, now: now}
	view, err := p.history(root)
	if err != nil || view["items"].([]doc)[0]["id"] != "run-3" {
		t.Fatal(view, err)
	}
	data, _ := json.Marshal(view)
	if strings.Contains(string(data), "CANARY") {
		t.Fatal("leaked")
	}
	p.cursor = scalar(view["nextCursor"])
	view, err = p.history(root)
	if err != nil || view["items"].([]doc)[0]["id"] != "run-2" || view["nextCursor"] != nil {
		t.Fatal(view, err)
	}
	p.now = now.Add(time.Minute)
	if _, err := p.history(root); !errors.Is(err, errPage) {
		t.Fatal(err)
	}
	p.now = now
	p.cursor = ""
	p.attempt = "run-1"
	if v, e := p.history(root); e != nil || v["availability"] != "Expired" {
		t.Fatal(v, e)
	}
	object(root["metadata"])["uid"] = "replacement"
	if _, err := p.history(root); !errors.Is(err, changedIdentity) {
		t.Fatal("history inherited", err)
	}
}

func TestParentHistoryIdentity(t *testing.T) {
	p := platformRead{action: "composition history", name: "db", ns: "team", limit: 10, now: time.Now(), ctx: t.Context()}
	parent := doc{"metadata": doc{"name": "db", "namespace": "team", "uid": "new"}, "status": doc{"children": []any{doc{"id": "one", "name": "child", "uid": "child-1"}}}}
	child := doc{"metadata": doc{"name": "child", "namespace": "team", "uid": "child-1", "annotations": doc{"iacstack.io/composition-uid": "old", "iacstack.io/composition-childID": "one"}}}
	p.kube = func(_ context.Context, _ io.Reader, out io.Writer, args ...string) error {
		if args[3] == parents {
			return json.NewEncoder(out).Encode(parent)
		}
		return json.NewEncoder(out).Encode(child)
	}
	if _, err := p.history(parent); !errors.Is(err, changedIdentity) {
		t.Fatal("retained child inherited", err)
	}
}
