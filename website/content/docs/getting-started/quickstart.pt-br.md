---
title: Quickstart com Kind
description: Experimente a release publicada em um cluster Kubernetes local descartável.
weight: 10
---

Use Kind para um primeiro contato reproduzível, sem credenciais AWS nem builds locais. Kind executa nodes Kubernetes em containers. Você vai criar um cluster e reconciliar um ConfigMap com aplicação direta. No mesmo cluster, teste aprovação manual, OPA e drift. Nenhuma etapa precisa de EKS ou de credenciais AWS. O exemplo usa OpenTofu por padrão; você pode escolher Terraform no passo 3.

## 1. Prepare o cluster local

Pré-requisitos: Docker em execução ou provedor compatível com Kind, Kind, kubectl, Helm 3 ou superior, curl e shell compatível com Bash. Use nodes Linux/amd64 para a release inicial.

```bash
kind create cluster --name iacstack-quickstart
kubectl config use-context kind-iacstack-quickstart
kubectl get nodes
```

## 2. Instale o Argo Workflows e o controller

Instale o Argo Workflows e espere as APIs ficarem prontas:

```bash
{{< quickstart-command "argo" >}}
```

Baixe os arquivos do quickstart e instale o chart publicado do controller. Continue no mesmo terminal e no diretório `quickstart` até o fim do guia.

**Baixe os YAMLs e o script.** Estes comandos só salvam arquivos locais. Não executam o script do runner nem criam recursos no cluster.

```bash
{{< quickstart-command "files" >}}
```

```bash
cd quickstart
```

**Escolha a versão e instale o controller.** O arquivo `controller-config.yaml` cadastra o alias `direct`. Em uma instalação nova, o Helm instala o controller e os CRDs incluídos no chart selecionado, mas não instala a pipeline. O chart da v0.1.1 inclui `IaCStack` e `IaCStackApproval`; a v0.2.0 acrescenta `IaCStackReconcileRequest` para reconciliação delegada. O apply direto usa apenas o recurso `IaCStack`. Se já existe uma release instalada, siga o [guia de ciclo de vida do Helm]({{< relref "/docs/operations/helm-lifecycle" >}}) antes de atualizá-la; o Helm não atualiza os CRDs.

```bash
{{< quickstart-command "versions" >}}
```

```bash
{{< quickstart-command "install" >}}
```

## 3. Crie seu primeiro ConfigMap

**Gere o YAML localmente.** O Kustomize copia o script do runner para um ConfigMap e ajusta a referência no WorkflowTemplate. Este comando não aplica nada.

```bash
{{< quickstart-command "render" >}}
```

**Escolha um motor.** Use o primeiro comando para OpenTofu **ou** o segundo para Terraform. Eles só alteram a imagem e, no caso do Terraform, o valor de `IAC_ENGINE`. Abra `workflow-release.yaml` depois para conferir o YAML que vai para o cluster.

```bash
{{< quickstart-command "runner" >}}
```

```bash
{{< quickstart-command "terraform" >}}
```

**Instale o workflow.** Aqui entram o WorkflowTemplate, a ServiceAccount, as permissões do lab e o ConfigMap do script. Nenhuma stack foi criada ainda.

```bash
{{< quickstart-command "apply-workflow" >}}
```

**Envie a intenção.** Abra `stack.yaml`. Ali você escolhe o alias em `spec.workflowRef.name` e a mensagem em `spec.inputs.message`. Ao aplicar o arquivo, você cria um recurso `IaCStack`, não outra CRD. O controller então cria a execução no Argo.

```bash
{{< quickstart-command "apply-stack" >}}
```

Confira o Workflow e o ConfigMap que ele criou:

```bash
{{< quickstart-command "first" >}}
```

Resultado esperado: o Workflow no Argo está em `Succeeded` e o ConfigMap imprime `Hello from IaCStack`.

O arquivo `stack.yaml` seleciona o alias `direct` em `controller-config.yaml`. Esse alias aponta para o WorkflowTemplate instalado a partir de `workflow-release.yaml`. O runner valida, planeja e aplica o ConfigMap no mesmo nó do Argo, sem etapa de aprovação nem OPA.

Abra [workflow.yaml]({{< site-asset "examples/quickstart/workflow.yaml" >}}) para ver como o Argo chama [validate-plan-apply.sh]({{< site-asset "examples/quickstart/scripts/validate-plan-apply.sh" >}}). O [kustomization.yaml]({{< site-asset "examples/quickstart/kustomization.yaml" >}}) embala o script em um ConfigMap que o pod monta somente para leitura. Aqui o log do nó basta: não há HTML personalizado nem OPA.

## 4. Mude a intenção e confira a nova execução

Altere `spec.inputs.message` na IaCStack, não no ConfigMap. Espere o controller reconhecer a nova geração e voltar a indicar `Ready=True`.

```bash
{{< quickstart-command "patch" >}}
```

```bash
{{< quickstart-command "second" >}}
```

Resultado esperado: `Before` e `After` mostram nomes diferentes, o novo Workflow está em `Succeeded` e o ConfigMap imprime `Hello from my first update`. Se os nomes ainda forem iguais, aguarde o controller reconhecer a mudança e verifique de novo.

### Se a stack não ficar pronta

```bash
kubectl -n platform-system describe iacstack hello-stack
kubectl -n argo-workflows get workflows,pods
```

Não apareceu nenhum Workflow? Confira os eventos da stack e se o WorkflowTemplate `iacstack-quickstart-direct` está em `argo-workflows`. Se o Workflow falhou, abra o nó com erro na [interface do Argo]({{< relref "/docs/operations/argo-ui" >}}) ou confira os logs do Pod. Em caso de `ImagePullBackOff`, confira o acesso ao GHCR e se os nodes são compatíveis com Linux/amd64.

Trechos dos logs do teste automatizado em Kind: o primeiro apply criou o ConfigMap; outro workflow atualizou sua mensagem. O teste usa um texto diferente para a segunda mensagem. [Execução no GitHub Actions](https://github.com/iacstack/iac-stack-controller/actions/runs/46930491127/job/143637524707).

![Dois workflows concluídos; o primeiro criou o ConfigMap e o segundo mudou a mensagem]({{< site-asset "diagrams/kind-quickstart-evidence.pt-br.svg" >}})

## 5. Continue ou limpe o ambiente

**Próximo passo:** [Crie e registre seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}) e veja como Argo, runner e IaC Stack se conectam num fluxo com aprovação.

No mesmo cluster, você também pode [testar aprovação, OPA e drift]({{< relref "/docs/kind-labs" >}}) ou [sincronizar a stack a partir do Git]({{< relref "/docs/tutorials/sync-from-git" >}}).

Se terminou, exclua somente o cluster descartável criado neste guia:

```bash
kind delete cluster --name iacstack-quickstart
```
