---
title: Conceitos
description: Veja por que adotar o controller e como ele se encaixa no GitOps.
weight: 20
---

## Por que usar o IaC Stack Controller?

Uma pipeline já pode planejar e aplicar mudanças de infraestrutura. A `IaCStack` acrescenta uma intenção persistente e um ciclo de vida nativo do Kubernetes. O controller avalia dependências, coordena reexecuções e checagens de drift e registra o resultado. O backend e o workflow cuidam da propriedade e do lock do state.

## Traga sua automação existente

Se o GitHub Actions já gerencia uma stack, identifique os passos que resolvem a fonte, planejam, aprovam e aplicam mudanças. Reaproveite os módulos IaC, o backend e o runner onde fizer sentido. Adapte as etapas de execução para um WorkflowTemplate do Argo e conecte-o pelo contrato de execução.

Antes de transferir o controle, valide a revisão resolvida, as credenciais, o destino e o vínculo com o state. Desabilite a escrita pela automação anterior durante a transição e revise o primeiro plano em relação aos recursos existentes.

![Antes e depois da adoção do workflow]({{< site-asset "diagrams/seamless-adoption.svg" >}})

## Onde o GitOps entra

Uma ferramenta de GitOps pode sincronizar manifests de `IaCStack` do Git para o Kubernetes. O IaC Stack Controller reconcilia a intenção declarada, e o Argo Workflows executa o workflow selecionado. As equipes também podem enviar os manifests diretamente pela API do Kubernetes.

Times de plataforma podem usar a API em templates de autosserviço que expõem aliases aprovados. Veja a divisão de responsabilidades em [Como funciona]({{< relref "/docs/how-it-works" >}}).
