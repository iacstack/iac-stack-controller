package observability

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"go.opentelemetry.io/otel/codes"
	sdktrace "go.opentelemetry.io/otel/sdk/trace"
	"go.opentelemetry.io/otel/sdk/trace/tracetest"
	"go.opentelemetry.io/otel/trace"
	"k8s.io/apimachinery/pkg/types"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"
)

func TestTraceProviderIsOptInAndRejectsUnsafeEndpoints(t *testing.T) {
	t.Setenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "https://ambient.example/v1/traces")
	if provider, err := NewTraceProvider(context.Background(), ""); provider != nil || err != nil {
		t.Fatalf("ambient environment enabled tracing: %v", err)
	}
	for _, endpoint := range []string{
		"http://collector.default.svc:4318/v1/traces",
		"https://private:secret@collector.default.svc:4318/v1/traces",
		"https://collector.default.svc:4318/v1/traces?token=secret",
		"https://collector.default.svc:4318/other-path",
	} {
		if provider, err := NewTraceProvider(context.Background(), endpoint); provider != nil || err == nil {
			t.Fatalf("accepted unsafe endpoint %q", endpoint)
		}
	}
}

func TestTraceReconcilerPreservesResultsAndDoesNotRecordRawInputs(t *testing.T) {
	recorder := tracetest.NewSpanRecorder()
	provider := sdktrace.NewTracerProvider(sdktrace.WithSampler(sdktrace.AlwaysSample()), sdktrace.WithSpanProcessor(recorder))
	defer provider.Shutdown(context.Background())
	req := reconcile.Request{NamespacedName: types.NamespacedName{Name: "secret-stack", Namespace: "secret-namespace"}}
	privateErr := errors.New("secret output")
	want := reconcile.Result{RequeueAfter: 7 * time.Second}
	next := reconcile.Func(func(ctx context.Context, got reconcile.Request) (reconcile.Result, error) {
		if got != req {
			t.Fatal("request was changed")
		}
		return want, privateErr
	})
	for _, traced := range []reconcile.Reconciler{TraceReconciler(next, nil), TraceReconciler(next, provider.Tracer("test"))} {
		if got, err := traced.Reconcile(context.Background(), req); got != want || !errors.Is(err, privateErr) {
			t.Fatalf("result changed: %v %v", got, err)
		}
	}
	ended := recorder.Ended()
	if len(ended) != 1 {
		t.Fatalf("want one optional span, got %d", len(ended))
	}
	s := ended[0]
	if s.Name() != "iacstack.reconcile" || s.Status().Code != codes.Error || s.Status().Description != "reconcile failed" ||
		len(s.Events()) != 0 || len(s.Attributes()) != 1 || s.Attributes()[0].Value.AsString() != "error" {
		t.Fatalf("trace exposes unexpected telemetry: %#v", s)
	}
}

func TestReconcileDoesNotDependOnFailingCollector(t *testing.T) {
	hit := make(chan string, 1)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case hit <- r.Method + " " + r.URL.Path:
		default:
		}
		w.WriteHeader(http.StatusServiceUnavailable)
	}))
	defer server.Close()
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	provider, err := NewTraceProvider(ctx, server.URL+"/v1/traces")
	if err != nil {
		t.Fatal(err)
	}
	defer provider.Shutdown(ctx)
	localSpan := trace.NewSpanContext(trace.SpanContextConfig{
		TraceID: trace.TraceID{1}, SpanID: trace.SpanID{1}, TraceFlags: trace.FlagsSampled,
	})
	ctx = trace.ContextWithSpanContext(ctx, localSpan)
	want := reconcile.Result{RequeueAfter: time.Second}
	next := reconcile.Func(func(context.Context, reconcile.Request) (reconcile.Result, error) {
		return want, nil
	})
	if got, err := TraceReconciler(next, provider.Tracer("test")).Reconcile(ctx, reconcile.Request{}); got != want || err != nil {
		t.Fatalf("collector affected reconcile: %v %v", got, err)
	}
	_ = provider.ForceFlush(ctx)
	select {
	case route := <-hit:
		if route != "POST /v1/traces" {
			t.Fatalf("unexpected collector route: %s", route)
		}
	default:
		t.Fatal("collector failure was not exercised")
	}
}
