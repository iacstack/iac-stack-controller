---
title: "Ansible no Argo · Candidata"
description: "Revise o playbook e valide suas pós-condições."
weight: 42
---

**Candidata · PR #177 · f606b7e · contrato 0.8.5.** Referência isolada para projetos confiáveis. A imagem ainda não foi publicada nem homologada em cluster. O laboratório web usou outro runner.

## 1. Prepare um projeto

Comece em `references/workflows/ansible/argo` na revisão separada. Use um projeto Git HTTPS revisado com SHA completo. O exemplo verifica uma entrada local. Troque os dois arquivos para um destino real. Dê um nome único à tarefa final de saúde e falhe se qualquer host estiver indisponível.

{{< quickstart-extra "inventory.yml" >}}
```yaml
all:
  hosts:
    localhost:
      ansible_connection: local
      ansible_python_interpreter: "{{ ansible_playbook_python }}"
```
{{< /quickstart-extra >}}

{{< quickstart-extra "playbook.yml" >}}
```yaml
---
- name: Verify the declared title locally
  hosts: localhost
  gather_facts: false
  tasks:
    - name: Check the typed input
      ansible.builtin.assert:
        that:
          - deployment.title is defined
          - deployment.title is string
          - deployment.title | length > 0
        quiet: true
```
{{< /quickstart-extra >}}

Autorize uma origem exata em `platform.json`. Troque a revisão fictícia nos dois arquivos. Para alvos dinâmicos, exija identificadores estáveis em `bindingInputs`, valide tipos e escopo do solicitante na admissão e use as chaves no inventário. A lista vazia serve apenas para localhost fixo. Revise as dependências executáveis antes do cadastro.

{{< quickstart-extra "platform.json" >}}
```json
{
  "approvedSources": [
    {
      "sourceRef": {
        "repository": "https://github.com/iacstack/iac-stack-controller.git",
        "path": "references/workflows/ansible/argo/examples/local-project",
        "version": "1111111111111111111111111111111111111111"
      },
      "requiredInputs": [
        "title"
      ],
      "optionalInputs": [],
      "bindingInputs": [],
      "healthTask": "Check the typed input",
      "checkMode": true
    }
  ]
}
```
{{< /quickstart-extra >}}

## 2. Compatibilize a imagem e o volume

Coloque a CLI 0.8.5 verificada em `image/iacstack`. Exporte o SHA-256 do binário em CLI_SHA256 e dois números positivos disponíveis em RUN_UID e RUN_GID. A imagem cria usuário e grupo com nome. Com imagem própria, mantenha seu usuário não-root resolvível. Compatibilize o contexto de segurança do Pod e o grupo do PVC com a imagem.

```bash
docker build --build-arg RUN_UID --build-arg RUN_GID --build-arg CLI_SHA256 -t ansible-reference:local image
docker run --rm ansible-reference:local sh -ec 'id -un && id -gn && test -w "$HOME"'
```

Core, Ansible Runner, Python, pip, Git e CLI são genéricos. Fixe roles e collections em `requirements.yml` e SDKs em `requirements.txt`. Forneça binários de transporte no ambiente aprovado. Prepare testa HOME e /work, fixa o código, instala dependências e congela entradas em `deployment` num PVC RWO privado por tentativa.

## 3. Registre a referência

O operador prepara repositório privado de artefatos Argo, StorageClass, ServiceAccount e perfil nativo com reviewDigest, authorization e ControllerClaimV1. No Kustomize substitua a imagem ilustrativa pelo digest revisado e defina fsGroup conforme necessário. Confira o template renderizado com o perfil antes do registro. Use o mesmo namespace autorizado nas etapas.

{{< quickstart-extra "workflow.yaml" >}}
```yaml
apiVersion: argoproj.io/v1alpha1
kind: WorkflowTemplate
metadata:
  name: ansible-reference
spec:
  entrypoint: run
  serviceAccountName: iacstack-runner
  activeDeadlineSeconds: 7200
  securityContext:
    runAsNonRoot: true
  arguments:
    parameters:
    - name: intent
  volumeClaimTemplates:
  - metadata:
      name: work
    spec:
      accessModes:
      - ReadWriteOnce
      resources:
        requests:
          storage: 2Gi
  volumeClaimGC:
    strategy: OnWorkflowSuccess
  volumes:
  - name: reference
    configMap:
      name: ansible-reference-kit
  templates:
  - name: run
    steps:
    - - name: prepare
        template: prepare
    - - name: check
        template: check
    - - name: manual-approval
        template: approval
        arguments:
          parameters:
          - name: iacstack-approval-request
            value: '{{steps.check.outputs.parameters.envelope}}'
    - - name: authorization
        template: authorization
        arguments:
          parameters:
          - name: approval
            value: '{{steps.manual-approval.outputs.parameters.approval}}'
          - name: plan-id
            value: '{{steps.check.outputs.parameters.plan-id}}'
    - - name: apply
        template: apply
        arguments:
          parameters:
          - name: approval
            value: '{{steps.manual-approval.outputs.parameters.approval}}'
          - name: plan-id
            value: '{{steps.check.outputs.parameters.plan-id}}'
        when: '{{steps.manual-approval.outputs.parameters.approval}} == Approve'
  - name: prepare
    outputs:
      parameters:
      - name: execution-binding
        globalName: execution-binding
        valueFrom:
          path: /tmp/resolved-source
    container:
      image: localhost/ansible-reference-runner:configure-me
      imagePullPolicy: IfNotPresent
      command:
      - python
      - /reference/runner.py
      args:
      - prepare
      env:
      - name: INTENT
        value: '{{workflow.parameters.intent}}'
      - name: WORKFLOW
        value: '{{workflow.name}}'
      - name: IACSTACK_WORKFLOW_UID
        value: '{{workflow.uid}}'
      - name: PYTHONDONTWRITEBYTECODE
        value: '1'
      volumeMounts:
      - name: reference
        mountPath: /reference
        readOnly: true
      - name: work
        mountPath: /work
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
          - ALL
  - name: check
    container:
      image: localhost/ansible-reference-runner:configure-me
      imagePullPolicy: IfNotPresent
      command:
      - python
      - /reference/runner.py
      args:
      - check
      env:
      - name: INTENT
        value: '{{workflow.parameters.intent}}'
      - name: WORKFLOW
        value: '{{workflow.name}}'
      - name: IACSTACK_WORKFLOW_UID
        value: '{{workflow.uid}}'
      - name: PYTHONDONTWRITEBYTECODE
        value: '1'
      volumeMounts:
      - name: reference
        mountPath: /reference
        readOnly: true
      - name: work
        mountPath: /work
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
          - ALL
    outputs:
      parameters:
      - name: envelope
        globalName: approval-request
        valueFrom:
          path: /tmp/iacstack-approval-request
      - name: execution-progress
        globalName: execution-progress
        valueFrom:
          path: /tmp/execution-state
      - name: plan-id
        valueFrom:
          path: /tmp/plan-id
      artifacts:
      - name: plan-review-text
        path: /tmp/review.txt
        archive:
          none: {}
  - name: approval
    suspend:
      duration: 1h
    inputs:
      parameters:
      - name: approval
        default: Reject
        enum:
        - Reject
        - Approve
      - name: iacstack-approval-request
    outputs:
      parameters:
      - name: approval
        valueFrom:
          supplied: {}
          default: Reject
  - name: authorization
    outputs:
      parameters:
      - name: authorization-request
        globalName: authorization-request
        valueFrom:
          path: /tmp/authorization-request
      - name: execution-result
        globalName: execution-result
        valueFrom:
          path: /tmp/execution-result
    container:
      image: localhost/ansible-reference-runner:configure-me
      imagePullPolicy: IfNotPresent
      command:
      - python
      - /reference/runner.py
      args:
      - authorization
      env:
      - name: INTENT
        value: '{{workflow.parameters.intent}}'
      - name: WORKFLOW
        value: '{{workflow.name}}'
      - name: IACSTACK_WORKFLOW_UID
        value: '{{workflow.uid}}'
      - name: PYTHONDONTWRITEBYTECODE
        value: '1'
      - name: APPROVAL
        value: '{{inputs.parameters.approval}}'
      - name: PLAN_ID
        value: '{{inputs.parameters.plan-id}}'
      volumeMounts:
      - name: reference
        mountPath: /reference
        readOnly: true
      - name: work
        mountPath: /work
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
          - ALL
    inputs:
      parameters:
      - name: approval
      - name: plan-id
  - name: apply
    outputs:
      parameters:
      - name: execution-result
        globalName: execution-result
        valueFrom:
          path: /tmp/execution-result
    container:
      image: localhost/ansible-reference-runner:configure-me
      imagePullPolicy: IfNotPresent
      command:
      - python
      - /reference/runner.py
      args:
      - apply
      env:
      - name: INTENT
        value: '{{workflow.parameters.intent}}'
      - name: WORKFLOW
        value: '{{workflow.name}}'
      - name: IACSTACK_WORKFLOW_UID
        value: '{{workflow.uid}}'
      - name: PYTHONDONTWRITEBYTECODE
        value: '1'
      - name: APPROVAL
        value: '{{inputs.parameters.approval}}'
      - name: PLAN_ID
        value: '{{inputs.parameters.plan-id}}'
      volumeMounts:
      - name: reference
        mountPath: /reference
        readOnly: true
      - name: work
        mountPath: /work
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
          - ALL
    inputs:
      parameters:
      - name: approval
      - name: plan-id
```
{{< /quickstart-extra >}}

```bash
kubectl kustomize . > rendered.yaml
yq eval 'select(.kind == "WorkflowTemplate")' rendered.yaml > template.yaml
iacstack contract validate template.yaml --profile contract-profile.json
iacstack contract test template.yaml --profile contract-profile.json
kubectl apply -n "$NS" -f rendered.yaml
kubectl iacstack workflows list -n "$NS" --engine argo
```

## 4. Solicite e revise uma execução

Salve a intenção editada em stack.yaml. Use um nome novo para cada pedido. OnDemand aguarda o pedido. Retain mantém o alvo.

{{< quickstart-extra "stack.yaml" >}}
```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: ansible-example
spec:
  workflowRef:
    name: ansible-reference
  sourceRef:
    repository: https://github.com/iacstack/iac-stack-controller.git
    path: references/workflows/ansible/argo/examples/local-project
    version: "1111111111111111111111111111111111111111"
  reconciliation:
    mode: OnDemand
  lifecycle:
    deletionPolicy: Retain
  inputs:
    title: Hello from IaC Stack
```
{{< /quickstart-extra >}}

```bash
kubectl apply -n "$NS" -f stack.yaml
STACK=ansible-example
kubectl iacstack run "$STACK" -n "$NS" --name example-01
kubectl iacstack request example-01 -n "$NS"
kubectl iacstack status "$STACK" -n "$NS"
```

Check valida a sintaxe ou roda em check mode apenas para projetos qualificados. Nenhum dos dois gera um plano exato do Terraform ou comprova NoChanges. Em Pending, use a conexão privada de revisão. Compare pedido, UID do workflow, revisão, vínculo do destino, pacote e evidência com inventário e entradas aprovados. Pare se algo divergir.

```bash
kubectl iacstack status "$STACK" -n "$NS"
PLAN_ID=$(kubectl -n "$NS" get iacstack "$STACK" -o json |
  jq -er '.status.execution | select(.approvalState=="Pending" and .workflowUID==.approval.workflowUID) | .approval.planID | select(length>0)')
kubectl iacstack plan "$STACK" -n "$NS"
```

Só após revisar o artefato inteiro desse ID, confirme que a tentativa continua atual e aprove uma vez. Caso contrário, pare.

```bash
kubectl iacstack approve "$STACK" -n "$NS" --plan-id "$PLAN_ID"
```

## 5. Confirme o resultado

Recusa ou expiração bloqueia Apply. A aprovação precede a autorização técnica. Apply recalcula o token, obtém o claim uma vez e executa o Ansible Runner. Confira changed/failed, a tarefa de saúde do playbook em cada host e Verified na mesma tentativa. Zero mudanças também exige verificação. Investigue falhas e PVCs retidos antes de outro pedido. Nunca repita automaticamente uma mutação incerta. A referência não implementa destroy nem drift periódico.

```bash
kubectl iacstack steps "$STACK" -n "$NS" --verbose
kubectl iacstack request example-01 -n "$NS"
```
[EKS · S3]({{< relref "/docs/eks-labs/s3" >}}) · [Ansible]({{< relref "/docs/reference/ansible-argo" >}}) · [Lab: Web Server]({{< relref "/docs/labs/web-server" >}}) · [Backstage]({{< relref "/docs/labs/backstage" >}})
