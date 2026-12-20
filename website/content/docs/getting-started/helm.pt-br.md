---
title: Instalação no Kubernetes
description: Instale o controller por um chart OCI e configure um workflow em um cluster com Argo.
weight: 20
---

Esta é a instalação Helm comum para Kind e qualquer cluster Kubernetes existente compatível. O Argo Workflows é necessário; instale-o na etapa 1 se estiver ausente. O chart do IaC Stack Controller instala o controller, sua configuração, os CRDs incluídos na release e o RBAC do controller. Os WorkflowTemplates, as imagens dos runners e as ServiceAccounts de execução são definidos à parte.

Os comandos usam a versão `v0.1.1` e seu chart OCI correspondente. As imagens da release são destinadas a Linux/amd64. Use Helm 3 ou superior, kubectl, curl e um shell compatível com Bash. Para um laboratório completo em um cluster descartável, siga [Quickstart com Kind]({{< relref "/docs/getting-started/quickstart" >}}). Para builds locais, consulte a [suíte de testes em Kind]({{< relref "/docs/operations/kind-test-suite" >}}).

## Requisitos do cluster Kubernetes

A instalação independe de distribuição e se aplica conceitualmente a ambientes Kubernetes gerenciados ou autogerenciados. Não exige comandos Kind nem credenciais AWS para instalar o controller. Use contexto sandbox autorizado, versões Kubernetes/Argo compatíveis, nodes Linux/amd64 disponíveis, acesso ao registry e permissões para CRDs, RBAC e workloads. O exemplo também precisa acessar a fonte Git e o registry de providers IaC.

Use namespaces isolados e release separada se outro controller ou stack já controlar esses recursos. Para exemplos multi-step com PVC, providencie StorageClass apropriada. Para recursos cloud reais, configure identidade, backend e rede no workflow, não no controller. Veja [Preparação dos labs no EKS]({{< relref "/docs/eks-labs" >}}).

## 1. Confira a instalação do Argo

Selecione o contexto Kubernetes correto. Confirme que o controller do Argo observa o namespace onde o workflow vai rodar. Nos valores do quickstart, esse namespace é `argo-workflows`.

```bash
kubectl config current-context
kubectl get namespace argo-workflows
kubectl get crd workflows.argoproj.io workflowtemplates.argoproj.io
```

Se faltar Argo, instale-o no cluster sandbox selecionado (não execute criação nem seleção de contexto Kind):

```bash
{{< quickstart-command "argo" >}}
```

O comando instala o [Argo Workflows v4.1.7](https://github.com/argoproj/argo-workflows/releases/tag/v4.1.7) com o chart Helm `2.0.20`.

## 2. Instale o chart com os valores do workflow direto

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

Cadastre seus aliases em `workflows` com template, ServiceAccount e os [outputs do contrato]({{< relref "/docs/reference/execution-contract" >}}). Ao usar vários aliases, configure `defaultWorkflow` para stacks que omitem `spec.workflowRef.name`.

A partir da v0.3.0, `controller.watchAllNamespaces: true` é o padrão; use `false` para observar apenas `controller.stackNamespace` (ou o namespace da release, se vazio). O alias padrão do chart usa `namespaceMode: stack`: o Workflow e seus Pods rodam no namespace do CR. Nesse namespace, instale o WorkflowTemplate e a ServiceAccount de execução, configure as permissões de task results do Argo e os acessos de claim (quando habilitado), backend e infraestrutura. O controller do Argo precisa observar esse namespace. Para manter execução centralizada, conserve os aliases com `namespace` explícito; esse destino fixo não muda no upgrade. Não confunda o escopo de observação do controller com o namespace de execução do alias.

## 3. Rode o workflow direto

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

Quando a stack estiver pronta, confira o Workflow e o recurso.

```bash
{{< quickstart-command "first" >}}
```

A saída deve ser `Hello from IaCStack`.

O exemplo aplica automaticamente no namespace de laboratório. Se criou um cluster Kind, retorne ao [Quickstart com Kind]({{< relref "/docs/getting-started/quickstart" >}}) para limpeza. Num cluster existente, consulte o [guia de atualização e desinstalação]({{< relref "/docs/operations/helm-lifecycle" >}}) e remova somente recursos de sua propriedade.

Continue com os [guias de workflow]({{< relref "/docs/tutorials" >}}) no mesmo contexto sandbox autorizado; não exclua um cluster Kubernetes existente para limpar o lab.
