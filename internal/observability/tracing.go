package observability

import (
	"context"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/url"
	"time"

	"go.opentelemetry.io/otel/attribute"
	"go.opentelemetry.io/otel/codes"
	"go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracehttp"
	"go.opentelemetry.io/otel/sdk/resource"
	sdktrace "go.opentelemetry.io/otel/sdk/trace"
	"go.opentelemetry.io/otel/trace"
	"sigs.k8s.io/controller-runtime/pkg/log"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"
)

// Keep untrusted collector responses and transport details out of the
// controller's logs. The SDK still observes the failed background export.
type redactedExporter struct{ sdktrace.SpanExporter }
type controllerSpan struct{ sdktrace.ReadOnlySpan }

var controllerResource = resource.NewSchemaless(attribute.String("service.name", "iacstack-controller"))

func (controllerSpan) Resource() *resource.Resource { return controllerResource }

func (e redactedExporter) ExportSpans(ctx context.Context, spans []sdktrace.ReadOnlySpan) error {
	// The SDK can attach ambient OTEL_RESOURCE_ATTRIBUTES. This exporter
	// sends only the resource identity we explicitly allow.
	batch := make([]sdktrace.ReadOnlySpan, len(spans))
	for i, span := range spans {
		batch[i] = controllerSpan{span}
	}
	if err := e.SpanExporter.ExportSpans(ctx, batch); err != nil {
		return errors.New("iacstack trace export failed")
	}
	return nil
}

// NewTraceProvider returns nil when tracing is disabled. It does not configure
// global providers or instrument Kubernetes/Argo network requests.
func NewTraceProvider(ctx context.Context, endpoint string) (*sdktrace.TracerProvider, error) {
	if endpoint == "" {
		return nil, nil
	}
	u, err := url.ParseRequestURI(endpoint)
	if err != nil || u.Hostname() == "" || u.User != nil || u.RawQuery != "" || u.ForceQuery || u.Fragment != "" || u.Path != "/v1/traces" || u.RawPath != "" {
		return nil, fmt.Errorf("configure an OTLP trace URL ending in /v1/traces without credentials or query parameters")
	}
	ip := net.ParseIP(u.Hostname())
	if u.Scheme != "https" && !(u.Scheme == "http" && ip != nil && ip.IsLoopback()) {
		return nil, fmt.Errorf("OTLP trace endpoint requires HTTPS unless using a loopback IP")
	}
	// Do not follow redirects or inherit an ambient proxy for trace egress.
	transport := http.DefaultTransport.(*http.Transport).Clone()
	transport.Proxy = nil
	client := &http.Client{
		Transport: transport, Timeout: 3 * time.Second,
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}
	exporter, err := otlptracehttp.New(ctx,
		otlptracehttp.WithEndpointURL(u.String()),
		otlptracehttp.WithHTTPClient(client),
		otlptracehttp.WithHeaders(nil),
		otlptracehttp.WithRetry(otlptracehttp.RetryConfig{Enabled: false}),
	)
	if err != nil {
		// Never quote the URL or exporter configuration in startup logs.
		return nil, fmt.Errorf("initialize OTLP trace exporter")
	}
	return sdktrace.NewTracerProvider(
		sdktrace.WithResource(controllerResource),
		sdktrace.WithSampler(sdktrace.ParentBased(sdktrace.TraceIDRatioBased(.1))),
		sdktrace.WithBatcher(redactedExporter{exporter}, sdktrace.WithMaxQueueSize(256), sdktrace.WithMaxExportBatchSize(64), sdktrace.WithExportTimeout(3*time.Second)),
	), nil
}

// TraceReconciler measures a controller invocation, not a whole Workflow.
// The trace ID correlates this local decision with existing logs carrying the
// stack and Workflow identity; raw requests, errors and state are not spans.
func TraceReconciler(next reconcile.Reconciler, tracer trace.Tracer) reconcile.Reconciler {
	if tracer == nil {
		return next
	}
	return reconcile.Func(func(ctx context.Context, req reconcile.Request) (reconcile.Result, error) {
		ctx, span := tracer.Start(ctx, "iacstack.reconcile")
		defer span.End()
		if sc := span.SpanContext(); sc.IsSampled() {
			ctx = log.IntoContext(ctx, log.FromContext(ctx).WithValues("traceID", sc.TraceID().String()))
		}
		result, err := next.Reconcile(ctx, req)
		switch {
		case err != nil:
			span.SetStatus(codes.Error, "reconcile failed")
			span.SetAttributes(attribute.String("iacstack.reconcile.outcome", "error"))
		case result.Requeue || result.RequeueAfter > 0:
			span.SetAttributes(attribute.String("iacstack.reconcile.outcome", "requeue"))
		default:
			span.SetAttributes(attribute.String("iacstack.reconcile.outcome", "complete"))
		}
		return result, err
	})
}
