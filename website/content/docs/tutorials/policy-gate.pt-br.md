---
title: Integre IaC Policy Gate ao seu workflow
linkTitle: IaC Policy Gate
description: Gere um plano, avalie a política e siga para apply, revisão ou bloqueio.
weight: 35
---

Comece com um ConfigMap. Crie-o automaticamente quando a política permitir, peça uma revisão humana antes de alterá-lo e bloqueie a mudança quando faltar o responsável. O mesmo workflow funciona com Terraform ou OpenTofu.

{{< policy-gate-flow >}}

**Quem faz o quê?** O IaC Stack coordena a tentativa e registra seu status. O [IaC Policy Gate](https://policygate.iacstack.io/) avalia o JSON completo do plano. O Argo Workflows segue a decisão. Terraform/OpenTofu aplica o plano salvo. O Controller continua independente do motor de políticas.

Este é um **exemplo de aprendizado**, com aprovação nativa do Argo e recursos Kubernetes locais. Ele não é o perfil reforçado de auditoria da RFC-001 nem uma referência de segurança de produção. Ao adaptá-lo para um time, continue em [Como manter seus workflows seguros]({{< relref "/docs/tutorials/secure-workflows" >}}).

## 1. Prepare um ambiente descartável

Você precisa de Linux/WSL, Docker, Kind, kubectl, Helm, Python 3, curl e Git. Use imagens Linux/amd64 neste exemplo. Para a rota CLI do passo 4, instale também uma **Argo CLI compatível com o Argo instalado pelo setup**; a rota pela UI não exige essa CLI. O setup cria cluster Kind e kubeconfig próprios; não utiliza cluster existente nem AWS.

[Baixe o exemplo completo]({{< site-asset "examples/policy-gate/source.zip" >}}), extraia e abra um terminal Bash nessa pasta. Escolha um motor:

```bash
set -euo pipefail
ENGINE=terraform                 # ou opentofu
EXAMPLE_REVISION={{< policy-gate-revision >}}
IMAGE=iacstack-policy-example:${ENGINE}-${EXAMPLE_REVISION:0:12}
RUN=policy-gate-$(date -u +%Y%m%d%H%M%S)

bash build-runner.sh "$ENGINE" "$IMAGE" "$EXAMPLE_REVISION"
bash kind-example.sh up "$RUN" "$ENGINE" "$IMAGE" "$EXAMPLE_REVISION"
source "${TMPDIR:-/tmp}/iacstack-policy-examples-$(id -u)/$RUN/use.sh"
```

O runner acrescenta o binário verificado do **Gate v1.1.0** ao runner publicado do **IaC Stack v0.4.0**. Ele inclui módulo, scripts pequenos e políticas deste exemplo; não recompila os produtos nem envia imagem a um registry. O setup instala os charts fixados do Argo e do Controller, o template e as permissões restritas do exemplo.

{{< policy-gate-file "Dockerfile" >}}

## 2. Leia o workflow

O entrypoint mostra a sequência que você está aprendendo:

```text
prepare → plan → evaluate-policy
                    ├─ Allow → authorize → apply → verify
                    ├─ RequireApproval → review → aprovar / rejeitar
                    └─ Deny → Blocked
```

`plan` salva um plano binário e gera o JSON completo a partir dele. `evaluate-policy` executa o Gate e lê `deployment_decision.action`: **exit 0 sozinho não é aprovação**. Erro técnico, decisão ausente ou action desconhecida interrompem o caminho antes do apply. NoChanges termina sem etapa de apply.

{{< policy-gate-file "workflow.yaml" >}}

| Entrada/saída | Responsabilidade |
| --- | --- |
| `intent` | O Controller entrega a intenção pelo alias Helm. |
| `resolved-source` | O workflow identifica revisão e destino usados. |
| `execution-state` | O workflow publica progresso e decisão da política. |
| `authorization-request` | Solicita autorização técnica do plano salvo. |
| `execution-result` | Registra Verified, NoChanges ou Blocked; falha operacional continua falha. |

Esses envelopes pertencem ao [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}). O módulo, a política e a aprovação nativa Argo são escolhas desta esteira.


O YAML é a fonte usada no exemplo; `render.py` substitui apenas motor, imagem e revisão. A âncora YAML reutiliza a configuração do container, sem esconder regras de decisão. Os scripts nomeados são pequenos e podem ser lidos separadamente.

## 3. Execute o caminho Allow

Confira a IaCStack completa e aplique:

```bash
cat "$IACSTACK_EXAMPLE_DIR/stack.yaml"
kubectl apply -f "$IACSTACK_EXAMPLE_DIR/stack.yaml"
kubectl -n platform-system wait iacstack/"policy-example-$ENGINE" \
  --for=jsonpath='{.status.execution.reason}'=Verified --timeout=300s
kubectl iacstack status "policy-example-$ENGINE" -n platform-system -o json
kubectl -n infrastructure get configmap "policy-example-$ENGINE" -o jsonpath='{.data.message}'
```

O primeiro plano cria um ConfigMap com responsável. A política retorna Allow. O workflow projeta `AutoApply`, solicita autorização técnica, registra o claim desse plano salvo, aplica e verifica o resultado. O status termina em Verified.

{{< policy-gate-file "stack.yaml" >}}

## 4. Altere e revise

Uma atualização da configuração existente pede revisão: Os comandos aguardam a nova geração da intenção e o nó `review` realmente suspenso antes das consultas ou da aprovação. Se a espera expirar, consulte o status e interrompa essa sequência; não aprove uma tentativa anterior.

```bash
GENERATION=$(kubectl -n platform-system patch iacstack "policy-example-$ENGINE" \
  --type merge -p '{"spec":{"inputs":{"message":"Configuração revisada pelo time de plataforma"}}}' -o jsonpath='{.metadata.generation}')
kubectl -n platform-system wait iacstack/"policy-example-$ENGINE" \
  --for="jsonpath={.status.execution.intent.generation}=$GENERATION" --timeout=300s
kubectl -n platform-system wait iacstack/"policy-example-$ENGINE" \
  --for=jsonpath='{.status.execution.phase}'=Waiting --timeout=300s
WORKFLOW=$(kubectl -n platform-system get iacstack "policy-example-$ENGINE" -o jsonpath='{.status.execution.workflow}')
python3 - "$WORKFLOW" <<'PY'
import json, subprocess, sys, time
deadline = time.monotonic() + 300
while time.monotonic() < deadline:
    workflow = json.loads(subprocess.check_output([
        "kubectl", "-n", "argo-workflows", "get", "workflow", sys.argv[1], "-o", "json"]))
    if any(node.get("templateName") == "review" and node.get("type") == "Suspend"
           and node.get("phase") == "Running"
           for node in workflow.get("status", {}).get("nodes", {}).values()):
        break
    time.sleep(2)
else:
    raise SystemExit("The review node did not become ready; inspect status before continuing.")
PY
kubectl iacstack status "policy-example-$ENGINE" -n platform-system -o json
kubectl iacstack steps "policy-example-$ENGINE" -n platform-system
kubectl iacstack logs "policy-example-$ENGINE" -n platform-system --step evaluate-policy
```

A etapa de política mostra apenas a decisão e o resumo dos findings. O plano completo continua no workspace privado do workflow. Enquanto o nó `review` estiver suspenso, o ConfigMap permanece inalterado.

A identidade `argo-workflow-viewer` do guia de UI é **somente leitura e não pode aprovar**. A aprovação pela UI exige uma identidade do laboratório já autorizada a atualizar esse Workflow. A rota CLI abaixo usa o kubeconfig dedicado exportado pelo setup. Preserve o viewer sem ampliar suas permissões.

Abra a [interface do Argo]({{< relref "/docs/operations/argo-ui" >}}), selecione `review`, marque `approval` como **Approve** e retome a execução. Ou use uma CLI Argo com a identidade autorizada:

```bash
WORKFLOW=$(kubectl -n platform-system get iacstack "policy-example-$ENGINE" -o jsonpath='{.status.execution.workflow}')
argo -n argo-workflows node set "$WORKFLOW" \
  --node-field-selector displayName=review --output-parameter approval=Approve
argo -n argo-workflows resume "$WORKFLOW" --node-field-selector displayName=review
kubectl -n platform-system wait iacstack/"policy-example-$ENGINE" \
  --for=jsonpath='{.status.execution.reason}'=Verified --timeout=300s
```

Escolha **Reject** para terminar Blocked sem apply. Nesse caminho, use `approval=Reject` e aguarde `--for=jsonpath='{.status.execution.phase}'=Blocked` no lugar da espera por Verified. Retomar sem Approve explícito também usa Reject; o gate expira em 30 minutos. Este exemplo usa **aprovação nativa do Argo**. `kubectl iacstack approve` pertence ao perfil separado de aprovação gerenciada, explicado no guia de segurança. Aprovar não substitui a autorização técnica e o claim imediatamente antes da mutação.

## 5. Veja uma recusa da política

Remova o responsável da configuração desejada:

```bash
GENERATION=$(kubectl -n platform-system patch iacstack "policy-example-$ENGINE" \
  --type merge -p '{"spec":{"inputs":{"owner":""}}}' -o jsonpath='{.metadata.generation}')
kubectl -n platform-system wait iacstack/"policy-example-$ENGINE" \
  --for="jsonpath={.status.execution.intent.generation}=$GENERATION" --timeout=300s
kubectl -n platform-system wait iacstack/"policy-example-$ENGINE" \
  --for=jsonpath='{.status.execution.phase}'=Blocked --timeout=300s
kubectl iacstack status "policy-example-$ENGINE" -n platform-system -o json
```

O Gate retorna Deny, o workflow registra Blocked e o ConfigMap existente continua intacto. Uma recusa não vira pedido de aprovação. Restaure `owner: platform-team` quando quiser uma nova intenção válida.

{{< policy-gate-file "policies/policy-gate.yaml" >}}
{{< policy-gate-file "policies/owner.rego" >}}
{{< policy-gate-file "policies/deploy.rego" >}}

A regra é uma política pequena de responsabilidade do time, não um framework completo de segurança. Troque-a deliberadamente ao adaptar seu módulo e seus checks.

## 6. Termine e adapte

```bash
bash kind-example.sh down "$RUN"
```

Isso remove somente o cluster Kind deste exemplo. Imagens e downloads locais ficam como cache. Para seu runtime, parta dos [values completos do alias Helm]({{< site-asset "examples/policy-gate/controller-values.yaml" >}}), [RBAC]({{< site-asset "examples/policy-gate/rbac.yaml" >}}) e scripts do download. Preserve as [saídas do contrato]({{< relref "/docs/reference/execution-contract" >}}); fonte, state, destino e política são customizações do workflow.

{{< policy-gate-validation >}}

Próximo: [Como manter seus workflows seguros]({{< relref "/docs/tutorials/secure-workflows" >}}) — revisão imutável, identidade exata do plano, privilégio mínimo e aprovação gerenciada.
