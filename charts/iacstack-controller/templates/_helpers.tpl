{{- define "iacstack.name" -}}
{{- .Release.Name -}}
{{- end -}}

{{- define "iacstack.serviceAccount" -}}
{{- if .Values.serviceAccount.create -}}
{{- default (include "iacstack.name" .) .Values.serviceAccount.name -}}
{{- else -}}
{{- required "serviceAccount.name is required when serviceAccount.create is false" .Values.serviceAccount.name -}}
{{- end -}}
{{- end -}}

{{- define "iacstack.stackNamespace" -}}
{{- default .Release.Namespace .Values.controller.stackNamespace -}}
{{- end -}}

{{- define "iacstack.selector" -}}
app: iacstack-controller
app.kubernetes.io/instance: {{ .Release.Name | quote }}
{{- end -}}

{{- define "iacstack.config" -}}
{{- $names := dict -}}
{{- range .Values.workflows -}}
  {{- if hasKey $names .name -}}
    {{- fail (printf "duplicate workflow alias %q" .name) -}}
  {{- end -}}
  {{- $_ := set $names .name true -}}
{{- end -}}
{{- $default := .Values.defaultWorkflow -}}
{{- if and (not $default) (eq (len .Values.workflows) 1) -}}
  {{- $default = (index .Values.workflows 0).name -}}
{{- end -}}
{{- if and (not (hasKey $names $default)) (or (gt (len $names) 0) (not (include "iacstack.native" . | fromJsonArray)) (ne $default "")) -}}
  {{- fail "defaultWorkflow must name an integration in workflows" -}}
{{- end -}}
{{- with (include "iacstack.native" . | fromJsonArray) }}
nativeWorkflows:
{{- toYaml . | nindent 2 }}{{ "\n" }}
{{- end -}}
{{- if or .Values.composition.enabled .Values.history.enabled .Values.outputContracts.enabled }}
platform:
  namespace: {{ .Release.Namespace | quote }}
  configRevision: {{ required "configRevision is required" .Values.configRevision | quote }}
  history: {{ .Values.history | toJson }}
  outputContracts: {{ .Values.outputContracts | toJson }}
  composition:
    enabled: {{ .Values.composition.enabled }}
    {{- if .Values.composition.enabled }}
    policy: {{ printf "%s-%s-platform" .Release.Namespace .Release.Name | quote }}
    policyDigest: {{ include "iacstack.policy" . | fromYaml | toJson | sha256sum | quote }}
    sources: {{ .Values.composition.sources | toJson }}
    {{- end }}
{{ end -}}
controller:
  stackNamespace: {{ include "iacstack.stackNamespace" . | quote }}
  watchAllNamespaces: {{ .Values.controller.watchAllNamespaces }}
  workers: {{ .Values.controller.workers }}
  leaderElection: {{ .Values.controller.leaderElection }}
{{- with .Values.driftRemediationWindows }}
driftRemediationWindows:
{{- toYaml . | nindent 2 }}
{{- end }}
defaultWorkflow: {{ $default | quote }}
workflows:
{{- toYaml .Values.workflows | nindent 2 }}
{{- end -}}

{{- define "iacstack.configName" -}}
{{- printf "%s-config-%s" (include "iacstack.name" .) (include "iacstack.config" . | sha256sum | trunc 10) -}}
{{- end -}}

{{- define "iacstack.image" -}}
{{- if .Values.image.digest -}}
{{- printf "%s@%s" .Values.image.repository .Values.image.digest -}}
{{- else -}}
{{- printf "%s:%s" .Values.image.repository (default .Chart.AppVersion .Values.image.tag) -}}
{{- end -}}
{{- end -}}

{{/* Both ConfigMap and RBAC consume this exact profile list. */}}
{{- define "iacstack.native" -}}
{{- $profiles := .Values.nativeWorkflows -}}
{{- if and (empty .Values.workflows) (empty $profiles) -}}
  {{- if .Release.IsUpgrade -}}
    {{- fail "Upgrade requires explicit workflows or nativeWorkflows matching the installed integration" -}}
  {{- end -}}
  {{- $profiles = list (dict "stackNamespace" "*" "namespace" .Values.argo.namespace "engine" "argo" "serviceAccountName" .Values.argo.serviceAccountName) -}}
{{- end -}}
{{- $seen := dict -}}
{{- range $profiles -}}
  {{- if hasKey $seen .stackNamespace -}}{{ fail "duplicate native stackNamespace" }}{{- end -}}
  {{- $_ := set $seen .stackNamespace true -}}
{{- end -}}
{{- toJson $profiles -}}
{{- end -}}
