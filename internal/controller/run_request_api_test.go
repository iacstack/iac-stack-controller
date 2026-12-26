package controller

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	corev1 "k8s.io/api/core/v1"
	rbacv1 "k8s.io/api/rbac/v1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/types"
	"k8s.io/apimachinery/pkg/util/wait"
	"k8s.io/client-go/kubernetes"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/envtest"
)

func TestEnvtestRunRequestSchemaAndRBAC(t *testing.T) {
	if os.Getenv("KUBEBUILDER_ASSETS") == "" {
		t.Skip("configure KUBEBUILDER_ASSETS")
	}
	environment := &envtest.Environment{CRDDirectoryPaths: []string{filepath.Join("..", "..", "config", "crd")}, ErrorIfCRDPathMissing: true}
	// Keep the test API entirely on loopback, including network-isolated runners.
	environment.ControlPlane.GetAPIServer().Configure().Set("advertise-address", "127.0.0.1")
	configuration, err := environment.Start()
	t.Cleanup(func() {
		if err := environment.Stop(); err != nil {
			t.Error(err)
		}
	})
	if err != nil {
		t.Fatal(err)
	}
	admin, err := client.New(configuration, client.Options{})
	if err != nil {
		t.Fatal(err)
	}
	typed, err := kubernetes.NewForConfig(configuration)
	if err != nil {
		t.Fatal(err)
	}
	ctx := context.Background()
	const namespace = "run-request-api"
	if _, err := typed.CoreV1().Namespaces().Create(ctx, &corev1.Namespace{ObjectMeta: metav1.ObjectMeta{Name: namespace}}, metav1.CreateOptions{}); err != nil {
		t.Fatal(err)
	}
	stack := func(name string) *unstructured.Unstructured {
		o := stackObject()
		o.SetName(name)
		o.SetNamespace(namespace)
		o.Object["spec"] = M{
			"sourceRef":        M{"repository": "https://example.org/automation.git", "path": "day2"},
			"inputs":           M{"instance_id": "local-a", "operation": "install"},
			"reconciliation":   M{"mode": "OnDemand"},
			"allowedOverrides": M{"instance_id": M{"pattern": "local-[a-z]+", "maxLength": int64(32)}, "operation": M{"enum": []any{"install", "verify"}}},
		}
		return o
	}
	target := stack("automation")
	if err := admin.Create(ctx, target); err != nil {
		t.Fatal(err)
	}
	continuous := stack("continuous")
	obj(continuous.Object["spec"])["reconciliation"] = M{}
	if err := admin.Create(ctx, continuous); err != nil {
		t.Fatal(err)
	}
	if obj(obj(continuous.Object["spec"])["reconciliation"])["mode"] != "Continuous" {
		t.Fatal("missing default Continuous")
	}
	invalidStacks := map[string]func(M){
		"drift-interval": func(s M) { obj(s["reconciliation"])["driftCheckInterval"] = "1h" },
		"drift-cron":     func(s M) { obj(s["reconciliation"])["driftCheckSchedule"] = M{"cron": "0 * * * *", "timeZone": "UTC"} },
		"destroy":        func(s M) { s["lifecycle"] = M{"destroy": true} },
		"delete-destroy": func(s M) { s["lifecycle"] = M{"deletionPolicy": "Destroy"} },
		"unknown-mode":   func(s M) { obj(s["reconciliation"])["mode"] = "Event" },
		"unconstrained":  func(s M) { obj(s["allowedOverrides"])["operation"] = M{"maxLength": int64(16)} },
		"empty-enum":     func(s M) { obj(s["allowedOverrides"])["operation"] = M{"enum": []any{}} },
		"long-pattern":   func(s M) { obj(s["allowedOverrides"])["operation"] = M{"pattern": strings.Repeat("a", 129)} },
		"invalid-rule-key": func(s M) {
			obj(s["inputs"])["bad-key"] = "x"
			obj(s["allowedOverrides"])["bad-key"] = M{"enum": []any{"x"}}
		},
	}
	for name, mutate := range invalidStacks {
		t.Run(name, func(t *testing.T) {
			o := stack(name)
			mutate(obj(o.Object["spec"]))
			if err := admin.Create(ctx, o); !apierrors.IsInvalid(err) {
				t.Fatalf("invalid stack accepted: %v", err)
			}
		})
	}
	newRequest := func(name string) *unstructured.Unstructured {
		o := &unstructured.Unstructured{}
		o.SetGroupVersionKind(api.RunRequestGVK)
		o.SetName(name)
		o.SetNamespace(namespace)
		o.Object["spec"] = M{"stackRef": M{"name": target.GetName(), "uid": string(target.GetUID()), "generation": target.GetGeneration()}, "runtimeOverrides": M{"instance_id": "local-b", "operation": "verify"}}
		return o
	}
	// Mixed JSON must survive storage and remain immutable down to individual leaves.
	nested := M{"flags": []any{false, int64(0), "0", M{"fraction": 1.25}}, "id": int64(9007199254740991)}
	typedStack := stack("typed")
	body := obj(typedStack.Object["spec"])
	obj(body["inputs"])["nested"] = nested
	obj(body["allowedOverrides"])["nested"] = M{"enum": []any{nested}}
	if err := admin.Create(ctx, typedStack); err != nil {
		t.Fatal(err)
	}
	read := stack("typed")
	if err := admin.Get(ctx, client.ObjectKeyFromObject(typedStack), read); err != nil || !equal(obj(obj(read.Object["spec"])["inputs"])["nested"], nested) {
		t.Fatal("input changed during storage", err)
	}
	typedRequest := newRequest("typed")
	obj(typedRequest.Object["spec"])["runtimeOverrides"] = M{"nested": nested}
	if err := admin.Create(ctx, typedRequest); err != nil {
		t.Fatal(err)
	}
	if err := admin.Patch(ctx, typedRequest, client.RawPatch(types.MergePatchType, []byte(`{"spec":{"runtimeOverrides":{"nested":{"flags":[true]}}}}`))); !apierrors.IsInvalid(err) {
		t.Fatal("nested request was mutable", err)
	}
	request := newRequest("one")
	request.Object["status"] = M{"phase": "Succeeded"}
	if err := admin.Create(ctx, request); err != nil {
		t.Fatal(err)
	}
	if len(obj(request.Object["status"])) != 0 {
		t.Fatal("create was allowed to set controller status")
	}
	if obj(obj(request.Object["spec"])["stackRef"])["revisionAnnotation"] != "" {
		t.Fatal("empty revision precondition not defaulted")
	}
	// Every mutable request field is covered by the immutable spec, including
	// adding/removing override keys and the annotation precondition.
	for _, patch := range []string{
		`{"spec":{"runtimeOverrides":{"operation":"install"}}}`,
		`{"spec":{"runtimeOverrides":{"instance_id":null}}}`,
		`{"spec":{"stackRef":{"uid":"other"}}}`,
		`{"spec":{"stackRef":{"name":"other"}}}`,
		`{"spec":{"stackRef":{"generation":2}}}`,
		`{"spec":{"stackRef":{"revisionAnnotation":"new"}}}`,
	} {
		o := request.DeepCopy()
		if err := admin.Patch(ctx, o, client.RawPatch(types.MergePatchType, []byte(patch))); !apierrors.IsInvalid(err) {
			t.Fatalf("request mutation accepted: %s: %v", patch, err)
		}
	}
	invalidRequests := map[string]func(M){
		"missing-generation": func(s M) { delete(obj(s["stackRef"]), "generation") },
		"zero-generation":    func(s M) { obj(s["stackRef"])["generation"] = int64(0) },
		"empty-uid":          func(s M) { obj(s["stackRef"])["uid"] = "" },
		"too-long-value":     func(s M) { obj(s["runtimeOverrides"])["operation"] = strings.Repeat("x", 257) },
		"control-value":      func(s M) { obj(s["runtimeOverrides"])["operation"] = "verify\n" },
		"too-many-values": func(s M) {
			m := M{}
			for i := 0; i < 33; i++ {
				m["a"+strings.Repeat("b", i)] = "x"
			}
			s["runtimeOverrides"] = m
		},
	}
	for name, mutate := range invalidRequests {
		t.Run(name, func(t *testing.T) {
			o := newRequest(name)
			mutate(obj(o.Object["spec"]))
			if err := admin.Create(ctx, o); !apierrors.IsInvalid(err) {
				t.Fatalf("invalid request accepted: %v", err)
			}
		})
	}
	unknown := newRequest("unknown-field")
	obj(unknown.Object["spec"])["sourceRef"] = M{"repository": "other"}
	if err := admin.Create(ctx, unknown, &client.CreateOptions{FieldValidation: metav1.FieldValidationStrict}); err == nil {
		t.Fatal("strict API route accepted unknown spec field")
	}
	// Non-strict Kubernetes routes prune unknown object fields. The contract
	// explicitly documents this; preserved runtimeOverrides keys reach the controller.
	arbitrary := newRequest("preserved-override")
	obj(arbitrary.Object["spec"])["runtimeOverrides"] = M{"backend": "must-be-denied-by-controller"}
	if err := admin.Create(ctx, arbitrary); err != nil {
		t.Fatal(err)
	}
	if obj(obj(arbitrary.Object["spec"])["runtimeOverrides"])["backend"] != "must-be-denied-by-controller" {
		t.Fatal("override key was pruned before controller validation")
	}

	// A reader gets only request metadata/spec/status, no mutations, approval,
	// stack-write or Workflow grants. We deliberately install no requester role.
	const readerName = "run-request-reader"
	role := &rbacv1.Role{ObjectMeta: metav1.ObjectMeta{Name: readerName}, Rules: []rbacv1.PolicyRule{{APIGroups: []string{"iacstack.io"}, Resources: []string{"iacstackrunrequests"}, Verbs: []string{"get", "list"}}}}
	if _, err := typed.RbacV1().Roles(namespace).Create(ctx, role, metav1.CreateOptions{}); err != nil {
		t.Fatal(err)
	}
	binding := &rbacv1.RoleBinding{ObjectMeta: metav1.ObjectMeta{Name: readerName}, Subjects: []rbacv1.Subject{{Kind: "User", APIGroup: "rbac.authorization.k8s.io", Name: readerName}}, RoleRef: rbacv1.RoleRef{Kind: "Role", APIGroup: "rbac.authorization.k8s.io", Name: readerName}}
	if _, err := typed.RbacV1().RoleBindings(namespace).Create(ctx, binding, metav1.CreateOptions{}); err != nil {
		t.Fatal(err)
	}
	user, err := environment.AddUser(envtest.User{Name: readerName, Groups: []string{"system:authenticated"}}, configuration)
	if err != nil {
		t.Fatal(err)
	}
	reader, err := client.New(user.Config(), client.Options{})
	if err != nil {
		t.Fatal(err)
	}
	if err := wait.PollUntilContextTimeout(ctx, 100*time.Millisecond, 5*time.Second, true, func(context.Context) (bool, error) {
		err := reader.Get(ctx, client.ObjectKeyFromObject(request), request.DeepCopy())
		if apierrors.IsForbidden(err) {
			return false, nil
		}
		return err == nil, err
	}); err != nil {
		t.Fatal(err)
	}
	if err := reader.Create(ctx, newRequest("reader-mutation")); !apierrors.IsForbidden(err) {
		t.Fatalf("reader can create: %v", err)
	}
	if err := reader.Patch(ctx, request.DeepCopy(), client.RawPatch(types.MergePatchType, []byte(`{"spec":{"runtimeOverrides":{}}}`))); !apierrors.IsForbidden(err) {
		t.Fatalf("reader can patch request: %v", err)
	}
	if err := reader.Status().Update(ctx, request.DeepCopy()); !apierrors.IsForbidden(err) {
		t.Fatalf("reader can update status: %v", err)
	}
	if err := reader.Patch(ctx, target.DeepCopy(), client.RawPatch(types.MergePatchType, []byte(`{"spec":{"suspend":true}}`))); !apierrors.IsForbidden(err) {
		t.Fatalf("reader can write stack: %v", err)
	}
	approval := ApprovalObject()
	approval.SetName("forbidden")
	approval.SetNamespace(namespace)
	if err := reader.Create(ctx, approval); !apierrors.IsForbidden(err) {
		t.Fatalf("reader can approve: %v", err)
	}
	wrongNamespace := request.DeepCopy()
	wrongNamespace.SetNamespace("other-team")
	if err := reader.Get(ctx, client.ObjectKeyFromObject(wrongNamespace), wrongNamespace); !apierrors.IsForbidden(err) {
		t.Fatalf("reader can read another namespace: %v", err)
	}
	request.Object["status"] = M{"observedGeneration": request.GetGeneration(), "phase": "Pending", "reason": "WaitingForExecution"}
	if err := admin.Status().Update(ctx, request); err != nil {
		t.Fatal(err)
	}
	status := obj(request.Object["status"])
	if status["phase"] != "Pending" {
		t.Fatal("status subresource not persisted")
	}
	if obj(obj(request.Object["spec"])["runtimeOverrides"])["operation"] != "verify" {
		t.Fatal("negative mutations changed request payload")
	}
}
