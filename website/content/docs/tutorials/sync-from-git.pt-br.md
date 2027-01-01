---
title: Sincronize uma IaCStack a partir do Git
description: Entregue a declaração da stack pelo Argo CD e observe a reconciliação após uma mudança no Git.
weight: 67
---

Conclua os passos 1 e 2 de [Aplicação direta com Kind na v0.8.5]({{< relref "/docs/getting-started/quickstart-direct" >}}) e mantenha o cluster ativo. Em vez de aplicar uma stack com `kubectl`, você vai versionar a declaração e deixar o Argo CD entregá-la. O exercício cria outro ConfigMap e não altera a `hello-stack`.

O **Argo CD** sincroniza o manifesto. O **IaC Stack Controller** vê a mudança no Kubernetes e inicia uma tentativa. O **Argo Workflows** roda a pipeline cadastrada. São sistemas distintos: ver o manifesto sincronizado não significa que a mudança de infraestrutura terminou.

## 1. Versione a declaração em um repositório seu

Use o Argo CD com acesso ao mesmo sandbox. Confirme que a `hello-stack` criou seu ConfigMap e que o alias `direct` ainda aponta para `iacstack-quickstart-direct` em `argo-workflows`. Você precisa de um repositório de sandbox autorizado e de um projeto do Argo CD com permissão de ler o repositório e sincronizar uma `IaCStack` em `platform-system`. Se não tiver Argo CD, consulte o [guia oficial de primeiro acesso](https://argo-cd.readthedocs.io/en/stable/getting_started/). Os outros labs não dependem dele.

Salve o exemplo como `stacks/gitops-hello.yaml` no seu repositório de sandbox. Faça commit na branch que vai sincronizar. Não use `kubectl apply` nesse arquivo.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: gitops-hello
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/iacstack/iac-stack-controller.git
    path: website/static/examples/quickstart/module
    version: main
  workflowRef:
    name: direct
  inputs:
    message: Hello from Git
  lifecycle:
    deletionPolicy: Retain
```

Com o Controller e as CRDs da [v0.9.1]({{< relref "/docs/reference/iacstack-api#beta" >}}), também é possível usar `iacstack.io/v1beta1`. Uma instalação limpa via Helm não configura o alias `direct`. O operador precisa registrar o workflow e preparar o runner, as permissões e os namespaces do exemplo antes da sincronização.

O repositório da aplicação contém a **declaração** acima. O `sourceRef` aponta para o **módulo** que o runner do lab vai executar. Podem ser repositórios diferentes, como neste exemplo.

## 2. Sincronize e acompanhe a execução

No Argo CD, crie uma Application com os dados abaixo. Substitua a URL e a branch pelas suas. Selecione o projeto autorizado e o mesmo cluster Kubernetes usado pelo controller. Use sincronização manual, sem prune. O exemplo sincroniza uma stack só.

| Campo da Application | Valor do lab |
| --- | --- |
| Nome | `iacstack-gitops-lab` |
| Projeto | Seu projeto de sandbox autorizado |
| Repositório e revisão | Seu repositório da declaração e a branch onde fez o commit |
| Caminho | `stacks` |
| Destino | O cluster Kubernetes selecionado, namespace `platform-system` |

A [referência da Application do Argo CD](https://argo-cd.readthedocs.io/en/stable/user-guide/application-specification/) mostra os campos equivalentes em YAML.

Na interface do Argo CD, confira o diff e sincronize. No mesmo contexto Kubernetes, acompanhe a stack até a tentativa ficar pronta e anote o nome do Workflow:

```bash
kubectl -n platform-system get iacstack gitops-hello -w
# Pare com Ctrl+C quando a tentativa estiver pronta.
kubectl -n platform-system get iacstack gitops-hello \
  -o jsonpath='{.status.execution.workflow}{"\n"}'
kubectl -n iacstack-quickstart get configmap gitops-hello \
  -o jsonpath='{.data.message}{"\n"}'
```

O esperado é um nome de Workflow e a mensagem `Hello from Git`. Se o Argo CD mostra a stack sincronizada, mas o ConfigMap não existe, confira a stack e [siga a tentativa até o Workflow]({{< relref "/docs/operations/troubleshooting" >}}).

## 3. Reconcilie um segundo commit

Altere só `spec.inputs.message` para `Updated from Git`, faça commit na mesma branch, atualize a Application e sincronize de novo. Repita as consultas acima. O esperado é **outro nome de Workflow** e a mensagem `Updated from Git` no ConfigMap. O Git mudou a declaração e o controller coordenou outra execução da mesma pipeline.

Este exercício usa o alias direto em um cluster descartável. O merge ou a sincronização não substitui a aprovação do plano Terraform quando o workflow escolhido exige essa etapa. Veja [onde o GitOps entra]({{< relref "/docs/concepts" >}}).

Para limpar, remova só a Application do lab sem exclusão em cascata. Exclua um cluster descartável somente se o criou para este exercício. Em cluster existente, remova apenas os objetos de sua propriedade depois de conferir lifecycle e state. Em um ambiente compartilhado, remover a Application ou usar prune na stack não substitui o teardown do Terraform: confira antes a política de ciclo de vida da stack.
