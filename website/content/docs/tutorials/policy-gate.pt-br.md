---
title: Integre IaC Policy Gate ao seu workflow
linkTitle: IaC Policy Gate
description: Um plano, uma decisão e três caminhos fáceis de acompanhar.
keywords: ["OPA", "Open Policy Agent"]
weight: 35
---

> O laboratório para download usa versões próprias e fixas das ferramentas. Mantenha-o separado dos quickstarts v0.9.2. Para um workflow novo, [comece pelo gerador]({{< relref "/docs/getting-started/generate" >}}).

O **IaC Policy Gate** é uma ferramenta CLI escrita em Go, com OPA integrado, que avalia o JSON de planos Terraform e OpenTofu usando regras e perfis versionados. Ele atua entre plan e apply e devolve Allow, RequireApproval ou Deny; não executa apply nem substitui a aprovação. A [documentação do Policy Gate](https://policygate.iacstack.io/pt/) explica regras, perfis e comandos.

Você já usa IaC Stack e Argo? Acrescente o Gate entre **plan** e **apply**. Neste exemplo, criar um ConfigMap com responsável é permitido; alterá-lo pede revisão; remover o responsável bloqueia a mudança.

{{< policy-gate-flow >}}

São três objetos: **WorkflowTemplate → alias → IaCStack**. O Controller coordena a tentativa, o [IaC Policy Gate](https://policygate.iacstack.io/pt/) avalia o plano completo e o workflow segue a decisão.

[Baixe os manifests e scripts completos]({{< site-asset "examples/policy-gate/source.zip" >}}) e extraia a pasta. Há variantes estáticas para Terraform e OpenTofu. Os comandos abaixo usam Bash e pressupõem o runner e as permissões do exemplo já preparados. Se precisar deles ou de um cluster descartável, abra o [setup opcional]({{< relref "/docs/tutorials/policy-gate-setup" >}}).

## 1. WorkflowTemplate: plan → Gate → decisão

Este é o trecho que escolhe o caminho. `apply-change` executa **authorize → apply → verify** usando o plano salvo. `review-change` só libera esse caminho após **Approve explícito**.

{{< policy-gate-flow-source >}}

Sem mudanças, termina em NoChanges. Erro do Gate ou decisão inválida falha antes do apply. Exit 0 do Gate sozinho não significa Allow.

Confira o YAML completo e instale a variante escolhida:

{{< policy-gate-file "workflow-terraform.yaml" >}}
{{< policy-gate-file "workflow-opentofu.yaml" >}}

```bash
set -euo pipefail
ENGINE=terraform # ou opentofu
kubectl apply -f "workflow-$ENGINE.yaml"
```

O campo `runner-image` do template é a imagem preparada pelo seu time. Disponibilize a imagem ao cluster de execução pelo registry ou mecanismo de distribuição de imagens da sua plataforma. O [setup opcional]({{< relref "/docs/tutorials/policy-gate-setup" >}}) explica o runner, as permissões e o ambiente de exemplo descartável.

## 2. Alias: conecte os outputs ao Controller

Adicione o alias aos values que sua instalação já utiliza e aplique-os pelo seu procedimento Helm habitual. Preserve os outros aliases existentes.

{{< policy-gate-alias-source >}}

As chaves à esquerda identificam o contrato; os valores à direita correspondem aos `globalName` do YAML. `intent` é a entrada. Esses nomes não renomeiam campos JSON ou status da API. Para OpenTofu, o arquivo completo já inclui o alias `policy-example-opentofu`.


## 3. IaCStack: escolha o workflow

A stack aponta para o alias e informa a configuração desejada:

{{< policy-gate-file "stack-terraform.yaml" "open" >}}

Para OpenTofu, use [stack-opentofu.yaml]({{< site-asset "examples/policy-gate/stack-opentofu.yaml" >}}).

## Veja os três resultados

### Allow: cria e verifica

```bash
STACK=policy-example-$ENGINE
kubectl apply -f "stack-$ENGINE.yaml"
kubectl -n platform-system wait "iacstack/$STACK" \
  --for=jsonpath='{.status.execution.reason}'=Verified --timeout=300s
kubectl iacstack status "$STACK" -n platform-system
kubectl -n infrastructure get configmap "$STACK" -o jsonpath='{.data.message}'
```

**Resultado:** Verified e a mensagem `Hello from a governed ConfigMap`. O workflow avaliou o plano salvo, obteve autorização e claim, aplicou e verificou o recurso real.

### RequireApproval: espera a sua decisão

Altere a mensagem. O helper Bash aguarda a nova tentativa e o nó `review` suspenso antes de devolver seu nome:

```bash
GENERATION=$(kubectl -n platform-system patch iacstack "$STACK" --type merge \
  -p '{"spec":{"inputs":{"message":"Configuration reviewed by the platform team"}}}' \
  -o jsonpath='{.metadata.generation}')
WORKFLOW=$(bash wait-for-review.sh "$STACK" "$GENERATION")
kubectl iacstack status "$STACK" -n platform-system
```

**Resultado:** Waiting / RequireApproval; o ConfigMap continua igual. Na [UI do Argo]({{< relref "/docs/operations/argo-ui" >}}), selecione `review`, escolha Approve ou Reject e retome. O viewer desse guia é somente leitura; aprovar exige uma identidade do laboratório já autorizada a atualizar o Workflow, sem ampliar o viewer.

Ou use uma **Argo CLI compatível** com o runtime instalado, usando a identidade autorizada do seu kubeconfig:

```bash
DECISION=Approve # ou Reject
argo -n argo-workflows node set "$WORKFLOW" \
  --node-field-selector displayName=review --output-parameter "approval=$DECISION"
argo -n argo-workflows resume "$WORKFLOW" --node-field-selector displayName=review
kubectl -n platform-system wait "iacstack/$STACK" \
  --for=jsonpath='{.status.execution.finishedAt}' --timeout=300s
kubectl iacstack status "$STACK" -n platform-system
```

**Approve → Verified. Reject → Blocked, sem apply.** Retomar sem Approve explícito também bloqueia. Este exemplo usa aprovação nativa Argo; a aprovação gerenciada é outro perfil.

### Deny: bloqueia e preserva o recurso

```bash
GENERATION=$(kubectl -n platform-system patch iacstack "$STACK" --type merge \
  -p '{"spec":{"inputs":{"owner":""}}}' -o jsonpath='{.metadata.generation}')
kubectl -n platform-system wait "iacstack/$STACK" \
  --for="jsonpath={.status.execution.intent.generation}=$GENERATION" --timeout=300s
kubectl -n platform-system wait "iacstack/$STACK" \
  --for=jsonpath='{.status.execution.phase}'=Blocked --timeout=300s
kubectl iacstack status "$STACK" -n platform-system
```

**Resultado:** Deny / Blocked; nenhum apply e ConfigMap inalterado. Restaure `owner: platform-team` antes de uma nova mudança válida.

Para acompanhar qualquer tentativa:

```bash
kubectl iacstack steps "$STACK" -n platform-system
kubectl iacstack logs "$STACK" -n platform-system --step evaluate-policy
```

O log da política mostra decisão e resumo dos findings, sem imprimir o plano completo.

{{< policy-gate-validation >}}

Este é um exemplo de aprendizado, não o perfil reforçado da RFC-001 ou uma referência de segurança de produção. Ao adaptá-lo, continue em [Como manter seus workflows seguros]({{< relref "/docs/tutorials/secure-workflows" >}}). Imagem, namespaces, RBAC e teardown ficam no [setup opcional]({{< relref "/docs/tutorials/policy-gate-setup" >}}).
