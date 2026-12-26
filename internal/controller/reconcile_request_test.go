package controller

import (
	"context"
	"os"
	"path/filepath"
	"testing"
	"time"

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

func reconcileRequestSlot(t *testing.T, r *Reconciler, name, namespace, stackUID string, sequence int64) *unstructured.Unstructured {
	t.Helper()
	o := ReconcileRequestObject()
	o.SetName(name)
	o.SetNamespace(namespace)
	o.SetUID(types.UID("request-" + namespace + "-" + name))
	o.Object["spec"] = M{"stackUID": stackUID, "sequence": sequence}
	if err := r.Create(context.Background(), o); err != nil {
		t.Fatal(err)
	}
	return o
}

func advanceRequest(t *testing.T, r *Reconciler, o *unstructured.Unstructured, sequence int64) {
	t.Helper()
	obj(o.Object["spec"])["sequence"] = sequence
	if err := r.Update(context.Background(), o); err != nil {
		t.Fatal(err)
	}
}

func TestOnDemandRequestPersistsDeduplicationAndWaitsForActiveAttempt(t *testing.T) {
	r, o := fixture(t)
	slot := reconcileRequestSlot(t, r, name, r.StackNamespace, string(o.GetUID()), 1)
	tick(t, r, 3)
	// First run is unchanged and active; requests do not cancel or overlap it.
	if run := getRun(t, r); num(run["sequence"]) != 1 || run["trigger"] != "GitOps" {
		t.Fatal(run)
	}
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 2)
	ack := obj(obj(getStack(t, r).Object["status"])["lastReconcileRequest"])
	next := getRun(t, r)
	if ack["uid"] != string(slot.GetUID()) || num(ack["sequence"]) != 1 || ack["workflow"] != next["workflow"] ||
		num(next["sequence"]) != 2 || next["trigger"] != "OnDemand" || next["pinnedReference"] != "immutable-rev" {
		t.Fatalf("ack=%v execution=%v", ack, next)
	}
	// Recreate the in-memory reconciler before the reserved attempt is launched.
	restarted := *r
	r = &restarted
	tick(t, r, 2)
	advanceRequest(t, r, slot, 1)
	tick(t, r, 2)
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 3)
	if run := getRun(t, r); num(run["sequence"]) != 2 {
		t.Fatalf("replayed duplicate: %v", run)
	}
	advanceRequest(t, r, slot, 2)
	tick(t, r, 1)
	if run := getRun(t, r); num(run["sequence"]) != 3 || run["trigger"] != "OnDemand" {
		t.Fatal(run)
	}
}

func TestOnDemandRequestCannotTargetAnotherStackOrNamespace(t *testing.T) {
	r, o := fixture(t)
	reconcileRequestSlot(t, r, name, "another-namespace", string(o.GetUID()), 1)
	reconcileRequestSlot(t, r, "another-stack", r.StackNamespace, string(o.GetUID()), 1)
	reconcileRequestSlot(t, r, name, r.StackNamespace, "previous-stack-uid", 1)
	tick(t, r, 3)
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 3)
	if run := getRun(t, r); num(run["sequence"]) != 1 {
		t.Fatal(run)
	}
}

func TestEnvtestNamedRequestPermissionAndSchema(t *testing.T) {
	if os.Getenv("KUBEBUILDER_ASSETS") == "" {
		t.Skip("configure KUBEBUILDER_ASSETS")
	}
	e := &envtest.Environment{CRDDirectoryPaths: []string{filepath.Join("..", "..", "config", "crd")}, ErrorIfCRDPathMissing: true}
	// Keep the API server on loopback in isolated test containers.
	e.ControlPlane.GetAPIServer().Configure().Set("advertise-address", "127.0.0.1")
	adminConfig, err := e.Start()
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := e.Stop(); err != nil {
			t.Error(err)
		}
	})
	admin, err := client.New(adminConfig, client.Options{})
	if err != nil {
		t.Fatal(err)
	}
	typed, err := kubernetes.NewForConfig(adminConfig)
	if err != nil {
		t.Fatal(err)
	}
	ctx := context.Background()
	const namespace = "request-tests"
	if _, err := typed.CoreV1().Namespaces().Create(ctx, &corev1.Namespace{ObjectMeta: metav1.ObjectMeta{Name: namespace}}, metav1.CreateOptions{}); err != nil {
		t.Fatal(err)
	}
	createStack := func(name string, reconciliation M) (*unstructured.Unstructured, error) {
		stack := stackObject()
		stack.SetName(name)
		stack.SetNamespace(namespace)
		stack.Object["spec"] = M{"sourceRef": M{"repository": "https://example.org/example", "path": "stacks/test"}, "reconciliation": reconciliation}
		return stack, admin.Create(ctx, stack)
	}
	for _, name := range []string{"alpha", "beta"} {
		stack, err := createStack(name, M{"driftCheckSchedule": M{"cron": "* * * * *", "timeZone": "UTC"}})
		if err != nil {
			t.Fatal(err)
		}
		slot := ReconcileRequestObject()
		slot.SetName(name)
		slot.SetNamespace(namespace)
		slot.Object["spec"] = M{"stackUID": string(stack.GetUID()), "sequence": int64(0)}
		if err := admin.Create(ctx, slot); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := createStack("invalid-both", M{"driftCheckInterval": "1h", "driftCheckSchedule": M{"cron": "* * * * *", "timeZone": "UTC"}}); !apierrors.IsInvalid(err) {
		t.Fatalf("expected schema to reject both schedules: %v", err)
	}
	const caller = "request-only"
	role := &rbacv1.Role{ObjectMeta: metav1.ObjectMeta{Name: caller}, Rules: []rbacv1.PolicyRule{{
		APIGroups: []string{"iacstack.io"}, Resources: []string{"iacstackreconcilerequests"},
		ResourceNames: []string{"alpha"}, Verbs: []string{"get", "patch"},
	}}}
	if _, err := typed.RbacV1().Roles(namespace).Create(ctx, role, metav1.CreateOptions{}); err != nil {
		t.Fatal(err)
	}
	binding := &rbacv1.RoleBinding{ObjectMeta: metav1.ObjectMeta{Name: caller},
		Subjects: []rbacv1.Subject{{Kind: "User", APIGroup: "rbac.authorization.k8s.io", Name: caller}},
		RoleRef:  rbacv1.RoleRef{Kind: "Role", APIGroup: "rbac.authorization.k8s.io", Name: caller}}
	if _, err := typed.RbacV1().RoleBindings(namespace).Create(ctx, binding, metav1.CreateOptions{}); err != nil {
		t.Fatal(err)
	}
	user, err := e.AddUser(envtest.User{Name: caller, Groups: []string{"system:authenticated"}}, adminConfig)
	if err != nil {
		t.Fatal(err)
	}
	delegated, err := client.New(user.Config(), client.Options{})
	if err != nil {
		t.Fatal(err)
	}
	patch := func(o *unstructured.Unstructured, name, payload string) error {
		o.SetName(name)
		o.SetNamespace(namespace)
		return delegated.Patch(ctx, o, client.RawPatch(types.MergePatchType, []byte(payload)))
	}
	if err := wait.PollUntilContextTimeout(ctx, 100*time.Millisecond, 5*time.Second, true, func(context.Context) (bool, error) {
		err := patch(ReconcileRequestObject(), "alpha", `{"spec":{"sequence":1}}`)
		if apierrors.IsForbidden(err) {
			return false, nil
		}
		return err == nil, err
	}); err != nil {
		t.Fatal(err)
	}
	if err := patch(ReconcileRequestObject(), "beta", `{"spec":{"sequence":1}}`); !apierrors.IsForbidden(err) {
		t.Fatalf("named RBAC was not enforced: %v", err)
	}
	if err := patch(stackObject(), "alpha", `{"spec":{"suspend":true}}`); !apierrors.IsForbidden(err) {
		t.Fatalf("delegated caller could modify the target: %v", err)
	}
	if err := patch(ReconcileRequestObject(), "alpha", `{"spec":{"stackUID":"other-uid"}}`); !apierrors.IsInvalid(err) {
		t.Fatalf("request binding was mutable: %v", err)
	}
	if err := patch(ReconcileRequestObject(), "alpha", `{"spec":{"sequence":0}}`); !apierrors.IsInvalid(err) {
		t.Fatalf("request could replay a prior sequence: %v", err)
	}
	approval := ApprovalObject()
	approval.SetName("forbidden-approval")
	approval.SetNamespace(namespace)
	if err := delegated.Create(ctx, approval); !apierrors.IsForbidden(err) {
		t.Fatalf("request caller could create approvals: %v", err)
	}
}
