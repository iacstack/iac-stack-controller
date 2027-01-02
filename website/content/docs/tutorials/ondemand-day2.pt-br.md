---
title: Execute uma operação de Day 2 sob demanda
linkTitle: Day 2 OnDemand
description: Cadastre uma vez, peça uma operação e confira um efeito local real.
weight: 63
---

**Laboratório histórico.** Mantenha as versões fixadas em conjunto. Para uma instalação nova, use o [Quickstart]({{< relref "/docs/getting-started" >}}).

**v0.8.5** Use o controller, a CLI do runner e o plugin do kubectl da mesma versão.

Já usa IaC Stack e Argo? Cadastre o workflow uma vez e peça **install** ou **verify** sem editar a stack. Aqui, `instance_id` escolhe um de dois ConfigMaps locais cadastrados. Install marca seu agente como instalado; verify apenas confere. Esta receita de aprendizado não usa AWS ou Policy Gate.

{{< day2-flow >}}

São três objetos: **WorkflowTemplate → alias → IaCStack**. OnDemand aguarda um pedido seu; criar ou editar a definição não inicia execução. Continuous continua sendo o padrão das demais stacks.

Baixe [workflow.yaml]({{< site-asset "examples/day2-ondemand/workflow.yaml" >}}), [controller-values.yaml]({{< site-asset "examples/day2-ondemand/controller-values.yaml" >}}) e [stack.yaml]({{< site-asset "examples/day2-ondemand/stack.yaml" >}}). Os comandos assumem runner e permissões preparados; se precisar, abra o [setup opcional]({{< relref "/docs/tutorials/ondemand-day2-setup" >}}).

[Manifestos beta para a 0.9.2]({{< relref "/docs/reference/iacstack-api#beta" >}}). Este roteiro mantém a 0.8.5 e usa alpha.

## 1. Workflow: prepare → authorize → apply → verify

A ordem da execução fica visível no mesmo YAML que você instala:

{{< day2-flow-source >}}

| Etapa | Responsabilidade |
| --- | --- |
| prepare | Validar inputs e cadastro do alvo; salvar o contexto da ação. |
| authorize | Pedir autorização técnica para aquela ação salva. |
| apply | Conferir novamente o alvo, obter o claim correspondente e alterar. |
| verify | Ler o efeito real e publicar Verified ou NoChanges. |

Um pedido somente de consulta ou sem mudança pula authorize e apply. Input inválido, alvo sem cadastro ou verify antes de instalar interrompem antes da mutação.

{{< day2-file "workflow.yaml" >}}

Escolha o runner candidato confiável e substitua somente esse valor:

```bash
set -euo pipefail
RUNNER_IMAGE=YOUR_TRUSTED_DAY2_RUNNER_IMAGE
[[ "$RUNNER_IMAGE" =~ ^[A-Za-z0-9][A-Za-z0-9._/@:-]+$ ]]
sed "s|REPLACE_WITH_RUNNER_IMAGE|$RUNNER_IMAGE|g" workflow.yaml > workflow-installed.yaml
kubectl apply -f workflow-installed.yaml
```

## 2. Alias: registre os papéis do contrato

Adicione esta entrada à lista **workflows** existente e aplique a configuração pelo procedimento Helm habitual. Preserve os outros aliases e valores globais.

{{< day2-file "controller-values.yaml" "open" >}}

O mapeamento corresponde aos outputs globais do YAML. Esta receita usa autorização técnica e não tem pausa humana. Um pedido não é aprovação de negócio. Se precisar de revisão, inclua o [padrão de aprovação gerenciada](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md) (em inglês) antes de autorizar.

## 3. Stack: cadastre uma vez, peça separadamente

{{< day2-file "stack.yaml" "open" >}}

```bash
kubectl apply -f stack.yaml
kubectl iacstack status local-day2 -n day2-operations
```

**Resultado: Idle.** Nenhuma operação foi executada. O `sourceRef` identifica a receita local. O checkout Git separado fornece os scripts de execução.

## Instale e depois confira

```bash
kubectl iacstack run local-day2 --name install-a -n day2-operations \
  --input instance_id=local-a --input operation=install
kubectl iacstack request install-a -n day2-operations
kubectl -n day2-operations wait iacstackrunrequest/install-a \
  --for=jsonpath='{.status.phase}'=Succeeded --timeout=180s
kubectl -n day2-targets get configmap local-a -o jsonpath='{.data.agent}{"\n"}'
```

**Resultado: installed.** O workflow obteve autorização e claim, alterou o ConfigMap e conferiu o efeito. Submissão, sozinha, não significa aceite nem sucesso. Se a espera falhar, consulte aquele pedido antes de repetir.

Um pedido novo sem overrides usa os inputs base: local-a / verify.

```bash
kubectl iacstack run local-day2 --name verify-a -n day2-operations
kubectl -n day2-operations wait iacstackrunrequest/verify-a \
  --for=jsonpath='{.status.phase}'=Succeeded --timeout=180s
kubectl iacstack request verify-a -n day2-operations -o json
kubectl iacstack requests -n day2-operations --stack local-day2
```

**Resultado: NoChanges, sem mutação.** Instalar de novo também não muda o alvo. Outra instância recebe outro pedido: `--name install-b --input instance_id=local-b --input operation=install`. Overrides anteriores nunca viram defaults.

Uma operação fora da lista, como `--input operation=remove`, fica Rejected antes de criar Workflow. A spec e o alvo permanecem iguais. Reutilizar um nome com inputs ou precondições diferentes é Conflict; não substitui o primeiro pedido.

O sucesso é daquela operação, não da convergência da stack inteira. Ao adaptar, veja o [contrato de API/retenção](https://github.com/iacstack/iac-stack-controller/blob/main/docs/run-request-api.md) (em inglês) ou [Como manter seus workflows seguros]({{< relref "/docs/tutorials/secure-workflows" >}}). Runner, namespaces, permissões e limpeza ficam no [setup opcional]({{< relref "/docs/tutorials/ondemand-day2-setup" >}}).
