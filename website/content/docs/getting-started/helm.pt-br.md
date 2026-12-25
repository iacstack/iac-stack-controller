---
title: Instalação no Kubernetes
description: Instale o controller por um chart OCI e configure um workflow em um cluster com Argo.
weight: 20
---

Para a primeira stack, escolha um guia de aprovação manual. São prévias da série 0.7. Aguarde a homologação e a publicação dos pacotes.

[Kubernetes existente]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) · [Kind do zero]({{< relref "/docs/getting-started/quickstart" >}}) · [EKS em sandbox]({{< relref "/docs/eks-labs" >}})

Este exemplo de configuração usa o alias `direct` e aplica automaticamente em um cluster separado.

**Exemplo publicado com Argo**. Os comandos usam o chart v0.6.0 e o runner correspondente. Para atualizar da v0.5.0, siga o [guia de instalação e migração]({{< relref "/docs/operations/helm-lifecycle" >}}). A escolha entre Terraform e OpenTofu define a ferramenta de IaC. O alias registrado define o motor de orquestração.

Use esta instalação com Helm em um cluster Kubernetes compatível. Este exemplo usa o Argo Workflows. Instale-o na etapa 1 se necessário. Uma instalação só com o [adaptador experimental do Tekton](https://github.com/iacstack/iac-stack-controller/tree/v0.6.0/examples/tekton) dispensa o Argo. O chart do IaC Stack Controller instala o controller, sua configuração, os CRDs incluídos na release e o RBAC do controller. Os WorkflowTemplates, as imagens dos runners e as ServiceAccounts de execução são definidos à parte.

Os comandos usam a versão `v0.6.0` e seu chart OCI correspondente. As imagens da release são destinadas a Linux/amd64. Use Helm 3 ou superior, kubectl, curl e um shell compatível com Bash. Se ainda não tem um cluster, use o [guia separado de apply direto]({{< relref "/docs/getting-started/quickstart-direct" >}}).

## Requisitos do cluster Kubernetes

A instalação usa a API do Kubernetes em ambientes gerenciados ou autogerenciados. O controller não exige conta em nuvem; seus workflows podem precisar de credenciais de providers e acesso de rede. Use contexto sandbox autorizado, versões Kubernetes/Argo compatíveis, nodes Linux/amd64 disponíveis, acesso ao registry e permissões para CRDs, RBAC e workloads. O exemplo também precisa acessar a fonte Git e o registry de providers IaC.

Use namespaces isolados e release separada se outro controller ou stack já controlar esses recursos. Para exemplos multi-step com PVC, providencie StorageClass apropriada. Para recursos cloud reais, configure identidade, backend e rede no workflow, não no controller. Veja [RBAC e workload identity]({{< relref "/docs/operations/rbac-identity" >}}).

## 1. Confira a instalação do Argo

Selecione o contexto Kubernetes correto. Confirme que o controller do Argo observa o namespace onde o workflow vai rodar. Nos valores do quickstart, esse namespace é `argo-workflows`.

```bash
kubectl config current-context
kubectl get namespace argo-workflows
kubectl get crd workflows.argoproj.io workflowtemplates.argoproj.io
```

Se faltar Argo, instale-o no cluster sandbox selecionado (usando seu contexto Kubernetes autorizado):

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

**Escolha a versão e instale o controller.** O arquivo `controller-config.yaml` cadastra o alias `direct`. Em uma instalação nova, o Helm instala o controller e os CRDs incluídos no chart selecionado, mas não instala a pipeline. O apply direto usa apenas o recurso `IaCStack`. Se já existe uma release instalada, siga o [guia de ciclo de vida do Helm]({{< relref "/docs/operations/helm-lifecycle" >}}) antes de atualizá-la; o Helm não atualiza os CRDs.

```bash
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.6.0
APP_VERSION=v0.6.0
```

```bash
{{< quickstart-command "install" >}}
```

Cadastre seus aliases em `workflows` com template, ServiceAccount e os [outputs do contrato]({{< relref "/docs/reference/execution-contract" >}}). Ao usar vários aliases, configure `defaultWorkflow` para stacks que omitem `spec.workflowRef.name`.

### RBAC e namespaces {#rbac-and-namespaces}

A partir da v0.3.0, `controller.watchAllNamespaces: true` é o padrão; use `false` para observar apenas `controller.stackNamespace` (ou o namespace da release, se vazio). O alias padrão do chart usa `namespaceMode: stack`: o Workflow e seus Pods rodam no namespace do CR. Nesse namespace, instale o WorkflowTemplate e a ServiceAccount de execução, configure as permissões de task results do Argo e os acessos de claim (quando habilitado), backend e infraestrutura. O controller do Argo precisa observar esse namespace. Para manter execução centralizada, conserve os aliases com `namespace` explícito; esse destino fixo não muda no upgrade. Não confunda o escopo de observação do controller com o namespace de execução do alias. Consulte [RBAC, identidade e permissões]({{< relref "/docs/operations/rbac-identity" >}}) para configurar o runner e seu acesso cloud separadamente.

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

O exemplo aplica automaticamente no namespace de laboratório. Se criou um cluster descartável pelo quickstart local, retorne às [instruções de limpeza]({{< relref "/docs/getting-started/quickstart-direct" >}}) para limpeza. Num cluster existente, consulte o [guia de atualização e desinstalação]({{< relref "/docs/operations/helm-lifecycle" >}}) e remova somente recursos de sua propriedade.

Continue com os [guias de workflow]({{< relref "/docs/tutorials" >}}) no mesmo contexto sandbox autorizado; não exclua um cluster Kubernetes existente para limpar o lab.
