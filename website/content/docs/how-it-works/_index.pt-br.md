---
title: Como funciona
description: Siga uma IaCStack da declaração à execução no Argo e à próxima reconciliação.
weight: 22
toc_hide: true
hide_summary: true
---

Uma `IaCStack` é um recurso da API do Kubernetes que descreve a intenção de infraestrutura. O controller observa essa declaração, decide quando uma execução pode começar e acompanha seu resultado. O Argo Workflows executa a pipeline escolhida.


{{< execution-flow >}}

Um **WorkflowTemplate** é a receita reutilizável. Um **Workflow** é uma tentativa executada pelo Argo. A pipeline é a sequência de etapas da receita, com os scripts e ferramentas que você escolher. Você pode incluir testes de segurança, usar sua própria imagem ou não ter nenhuma pausa.

**Quando tem aprovação manual:** o Plan salva o plano e o Argo pausa. O workflow avisa que está aguardando e o controller atualiza o status. Uma pessoa revisa e decide no Argo. Se rejeitar, não há Apply. Se aprovar e o alias exigir autorização técnica, a pipeline pede autorização ao controller, que verifica se a tentativa ainda é a atual. Antes de aplicar, o runner confere o plano salvo e confirma a autorização. São duas decisões diferentes: a pessoa aceita a mudança, o controller verifica a tentativa.

[Veja onde mexer nos labs EKS]({{< relref "/docs/eks-labs" >}}) · [Crie ou adapte um workflow]({{< relref "/docs/tutorials/create-workflow" >}}) · [Documentação de WorkflowTemplates do Argo](https://argo-workflows.readthedocs.io/en/latest/workflow-templates/)

## 1. Declare a stack

Este é o manifesto do laboratório de [Primeiros passos]({{< relref "/docs/getting-started" >}}). Ele cria um ConfigMap com um módulo pequeno de OpenTofu.

```yaml
{{< quickstart-stack >}}
```

- **`sourceRef`** identifica onde está o módulo e qual revisão usar. Neste laboratório, o workflow resolve `main` para um commit concreto antes de executar.
- **`workflowRef.name`** seleciona um alias registrado pelo operador. Aqui, `direct` aponta para o WorkflowTemplate de aplicação direta.
- **`inputs`** fornece os valores que o workflow encaminha ao módulo. Neste caso, `message` vira o conteúdo do ConfigMap.
- **`lifecycle.deletionPolicy`** define o que acontece ao excluir a stack. `Retain` preserva o recurso gerenciado. `Destroy` solicita uma execução de teardown.

O mesmo manifesto pode ser aplicado com `kubectl` ou entregue por GitOps. [Referência da API]({{< relref "/docs/reference/iacstack-api" >}})

## 2. Da declaração ao workflow

Quando a intenção muda, o controller verifica o alias, as dependências e a suspensão. Quando a stack está elegível, ele envia a intenção para o workflow registrado no Argo. O workflow usa uma ServiceAccount com acesso ao destino e ao backend.

No exemplo direto, o runner resolve o commit, valida o módulo, gera o plan e aplica se houver mudança. Em um workflow governado, o plan também pode passar por OPA e aprovação humana. Quando o contrato de autorização está habilitado, o workflow solicita o grant do controller para a tentativa vigente e registra o claim antes do apply. A autorização e a aprovação humana são dois passos distintos.

[Como configurar workflows no Argo]({{< relref "/docs/how-it-works/argo-workflows" >}})

## 3. Acompanhe o resultado

Comece pelo status no Kubernetes. O campo `status.execution.workflow` identifica a execução no Argo.

```bash
kubectl -n platform-system describe iacstack hello-stack
kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.workflow}'
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=hello-stack
```

O resultado `Ready` indica uma execução concluída para aquela intenção. A razão ajuda a distinguir `Verified`, quando o workflow aplicou e verificou a mudança, de `NoChanges`, quando o plan confirmou o estado atual. Se o workflow estiver suspenso para aprovação, abra o nó correspondente no Argo para revisar o plan. Se a tentativa falhar ou for bloqueada, compare a condição da stack com o resultado e os logs do workflow.

## 4. Reconcilie após a primeira execução

No laboratório, mudar `spec.inputs.message` inicia uma nova tentativa e altera o ConfigMap. Em um ambiente governado, uma stack também pode depender de outra, agendar uma checagem de drift e usar uma política de exclusão diferente. Por exemplo, se `governed` for um alias cadastrado:

```yaml
spec:
  workflowRef:
    name: governed
  dependsOn:
    - name: network
  reconciliation:
    driftCheckInterval: 24h
  lifecycle:
    deletionPolicy: Retain
```

Esse trecho é parte de uma stack. O workflow precisa implementar a checagem e reportar o resultado para o controller. O intervalo agenda a tentativa. A política do workflow define se o drift fica para revisão ou se pode ser corrigido automaticamente. Teste drift sem AWS nos [laboratórios com Kind]({{< relref "/docs/kind-labs" >}}). Para ver governança em recursos da AWS, siga o [lab com OPA no EKS]({{< relref "/docs/eks-labs/opa-governance" >}}).

[Arquitetura e responsabilidades]({{< relref "/docs/architecture" >}}) · [Operação]({{< relref "/docs/operations" >}})
