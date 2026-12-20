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
{{- $workflows := .Values.workflows -}}
{{- if .Values.awsSimple.enabled -}}
  {{- $cfg := .Values.awsSimple -}}
  {{- $integration := dict "name" "aws-simple" "namespace" (required "awsSimple.namespace is required" $cfg.namespace) "templateRef" (dict "name" (printf "%s-aws-simple" .Release.Name)) "serviceAccountName" (required "awsSimple.serviceAccountName is required" $cfg.serviceAccountName) "contract" (dict "authorization" false) "parameters" (dict "input" (dict "intent" "intent") "output" (dict "resolvedSource" "resolved-source" "result" "execution-result")) -}}
  {{- $workflows = append $workflows $integration -}}
{{- end -}}
{{- $names := dict -}}
{{- range $workflows -}}
  {{- if hasKey $names .name -}}
    {{- fail (printf "duplicate workflow alias %q" .name) -}}
  {{- end -}}
  {{- $_ := set $names .name true -}}
{{- end -}}
{{- $default := .Values.defaultWorkflow -}}
{{- if and (not $default) (eq (len .Values.workflows) 1) -}}
  {{- $default = (index .Values.workflows 0).name -}}
{{- end -}}
{{- if not (hasKey $names $default) -}}
  {{- fail "defaultWorkflow must name an integration in workflows" -}}
{{- end -}}
controller:
  stackNamespace: {{ include "iacstack.stackNamespace" . | quote }}
  workers: {{ .Values.controller.workers }}
  leaderElection: {{ .Values.controller.leaderElection }}
defaultWorkflow: {{ $default | quote }}
workflows:
{{- toYaml $workflows | nindent 2 }}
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
