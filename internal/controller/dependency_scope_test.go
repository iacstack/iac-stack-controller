package controller

import (
	"context"
	"errors"
	"testing"

	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

type dependencyReader struct {
	client.Reader
	inspect func(*unstructured.UnstructuredList, *client.ListOptions) error
}

func (r dependencyReader) List(ctx context.Context, list client.ObjectList, opts ...client.ListOption) error {
	if err := r.Reader.List(ctx, list, opts...); err != nil {
		return err
	}
	if items, ok := list.(*unstructured.UnstructuredList); ok && items.GetKind() == "IaCStackList" {
		return r.inspect(items, (&client.ListOptions{}).ApplyOptions(opts))
	}
	return nil
}

func TestIndependentApplySnapshot(t *testing.T) {
	unavailable := errors.New("list denied")
	for _, tc := range []string{"current", "missing", "replacement", "concurrent edit", "denied"} {
		t.Run(tc, func(t *testing.T) {
			r, _ := fixture(t)
			tick(t, r, 4)
			workflowStatus(t, r, "Running", "Running", "", "hash")
			before := getStack(t, r)
			other := before.DeepCopy()
			other.SetName("unrelated")
			other.SetUID("other")
			other.SetResourceVersion("")
			if err := r.Create(t.Context(), other); err != nil {
				t.Fatal(err)
			}
			calls := 0
			r.Reader = dependencyReader{r.Reader, func(l *unstructured.UnstructuredList, opts *client.ListOptions) error {
				calls++
				if opts.Namespace != before.GetNamespace() || opts.FieldSelector == nil ||
					opts.FieldSelector.String() != "metadata.name="+name ||
					len(l.Items) != 1 || l.Items[0].GetUID() != before.GetUID() {
					t.Fatal("independent Apply must read only the current stack")
				}
				switch tc {
				case "missing":
					l.Items = nil
				case "replacement":
					l.Items[0].SetUID("replacement")
				case "concurrent edit":
					l.Items[0].SetResourceVersion("new")
				case "denied":
					return unavailable
				}
				return nil
			}}
			result, err := r.Reconcile(t.Context(), ctrl.Request{NamespacedName: client.ObjectKeyFromObject(before)})
			if calls != 1 || (tc == "denied" && !errors.Is(err, unavailable)) || (tc != "denied" && err != nil) {
				t.Fatalf("lists=%d err=%v", calls, err)
			}
			if tc == "current" {
				if getRun(t, r)["authorization"] != "hash" {
					t.Fatal("missing authorization")
				}
				return
			}
			if err == nil && !result.Requeue {
				t.Fatal("expected fresh read")
			}
			if getStack(t, r).GetResourceVersion() != before.GetResourceVersion() || getRun(t, r)["authorization"] != nil {
				t.Fatal("stack changed on failed dependency check")
			}
		})
	}
}

func TestDependencyGraphScope(t *testing.T) {
	for _, tc := range []string{"edge", "input refs", "destroy", "retain"} {
		t.Run(tc, func(t *testing.T) {
			r, _ := fixture(t)
			switch tc {
			case "edge":
				change(t, r, "dependsOn", []any{M{"name": "network"}})
			case "input refs":
				r, _, _ = setupInputRefConsumer(t, true)
			case "destroy":
				change(t, r, "lifecycle", M{"deletionPolicy": "Destroy"})
			}
			tick(t, r, 1)
			if tc == "destroy" || tc == "retain" {
				if err := r.Delete(t.Context(), getStack(t, r)); err != nil {
					t.Fatal(err)
				}
			}
			calls := 0
			r.Reader = dependencyReader{r.Reader, func(l *unstructured.UnstructuredList, opts *client.ListOptions) error {
				calls++
				if opts.Namespace != r.StackNamespace || opts.FieldSelector != nil {
					t.Fatal("expected the complete namespace graph")
				}
				return nil
			}}
			tick(t, r, 2)
			if (tc == "retain" && calls > 0) || (tc != "retain" && calls == 0) {
				t.Fatalf("unexpected number of graph reads: %d", calls)
			}
		})
	}
}
