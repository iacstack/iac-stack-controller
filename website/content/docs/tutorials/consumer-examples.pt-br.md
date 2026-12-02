---
title: Exemplos para consumidores
description: Execute workflows governados com artefatos da release, sem build de desenvolvimento.
weight: 75
---

Pra seguir um passo a passo local de apply direto, aprovação, OPA e drift, comece pelos [laboratórios com Kind]({{< relref "/docs/kind-labs" >}}). Esta página detalha o exemplo governado reutilizado nos exercícios.

Conclua [Quickstart com Kind]({{< relref "/docs/getting-started/quickstart" >}}) no Kind ou [Instalação no Kubernetes]({{< relref "/docs/getting-started/helm" >}}) num cluster Kubernetes existente isolado com nodes Linux/amd64. Use o mesmo contexto, namespaces e arquivos baixados do quickstart. O quickstart fornece ServiceAccount, namespace alvo e permissões de backend. Este lab requer StorageClass dinâmica padrão, jq e acesso ao servidor Argo para aprovação. Usa a release v0.1.0-alpha.2; atualize todas as tags de runner juntas ao usar outra versão.

## Instale
Drene tentativas ativas antes. O values substitui a lista de integrações e mantém o alias direto original, não aliases adicionados depois.

```bash
BASE=https://iacstack.io/examples/consumer
for file in workflow.yaml controller-values.yaml auto.yaml manual.yaml deny.yaml; do
  curl -fsSL "$BASE/$file" -o "consumer-$file"
done
kubectl config current-context
# Confirm this is your intended isolated sandbox context before applying.
kubectl get storageclass
kubectl apply -f consumer-workflow.yaml
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --values consumer-controller-values.yaml --wait --timeout 4m
```

Se o pod de plan ficar em Pending, consulte o PVC com `kubectl -n argo-workflows get pvc` e os eventos de agendamento. Um EKS sem provisionamento dinâmico padrão parou nesse ponto. A variante do laboratório EKS usou S3 para o state e os artefatos entre pods. Se renomear as stacks, ajuste também os resourceNames da Role de claim em iacstacks/status.

Arquivos: [workflow.yaml]({{< site-asset "examples/consumer/workflow.yaml" >}}) · [controller-values.yaml]({{< site-asset "examples/consumer/controller-values.yaml" >}}) · [auto.yaml]({{< site-asset "examples/consumer/auto.yaml" >}}) · [manual.yaml]({{< site-asset "examples/consumer/manual.yaml" >}}) · [deny.yaml]({{< site-asset "examples/consumer/deny.yaml" >}}).

## Execute três resultados

```bash
kubectl apply -f consumer-auto.yaml
kubectl apply -f consumer-manual.yaml
kubectl apply -f consumer-deny.yaml
kubectl -n platform-system get iacstack -w
```

| Stack | Política | Resultado esperado |
| --- | --- | --- |
| consumer-auto | AutoApply | ConfigMap criado após claim |
| consumer-manual | RequireApproval | Aguarda aprovação antes de mutar |
| consumer-deny | Deny | Blocked; sem ConfigMap |
Encerre o watch quando manual estiver aguardando e as demais tentativas terminarem. Revise logs do plan (só dados não sensíveis de ConfigMap). Use [UI do Argo]({{< relref "/docs/operations/argo-ui" >}}) ou terminal:

```bash
WORKFLOW=$(kubectl -n platform-system get iacstack consumer-manual \
  -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WORKFLOW" -o json | \
  jq -r '.status.nodes | to_entries[] | select(.value.type == "Suspend" and .value.phase == "Running") | .key'
```

Informe ID real do nó e escolha Approve ou Reject:

```bash
NODE_ID="paste-running-node-id"
DECISION=Approve
kubectl -n argo-workflows exec deployment/argo-workflows-server -- \
  argo -n argo-workflows node set "$WORKFLOW" \
  --node-field-selector "id=$NODE_ID,phase=Running" \
  --output-parameter "approval=$DECISION" --phase Succeeded
```

Verifique:

```bash
kubectl -n platform-system get iacstack consumer-auto consumer-manual consumer-deny
kubectl -n iacstack-quickstart get cm consumer-auto
kubectl -n iacstack-quickstart get cm consumer-manual --ignore-not-found
kubectl -n iacstack-quickstart get cm consumer-deny --ignore-not-found
```

Se rejeitou a criação inicial, o ConfigMap manual deve estar ausente; se rejeitou uma atualização, preserva o valor anterior. Inspecione a condition da stack. Altere input message da manual para nova intenção e teste outra decisão. Apply normal recusa deletes; destroy explícito requer aprovação.

Para Terraform, altere todas as imagens OpenTofu e ambos valores IAC_ENGINE antes de instalar em lab novo. Checkov e Infracost continuam como exercícios plan-only de [revisão de segurança]({{< relref "/docs/tutorials/checkov-security-review" >}}) e [revisão de custo]({{< relref "/docs/tutorials/infracost-review" >}}) e templates reutilizáveis, não pipelines completas de apply pré-instaladas. Os novos manifests são educacionais; execução completa via registry público é critério de aceite ainda não verificado. Exclua o cluster somente se o criou no Kind para este lab. Em cluster existente, siga o guia de lifecycle Helm e remova apenas os recursos criados por você após conferir a propriedade do state.

Próximos passos: [Construa uma pipeline do zero]({{< relref "/docs/tutorials/build-pipeline" >}}) · [Workspace e artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}}).
