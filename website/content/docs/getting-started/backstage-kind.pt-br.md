---
draft: true
title: Quickstart Kind com Backstage
linkTitle: Kind · Backstage
description: "Solicite NGINX ou HTTP Echo pelo catálogo do Backstage e aprove a execução no Kind com Argo Workflows ou Tekton Pipelines."
weight: 12
---

**Compatibilidade em avaliação.** O plugin 0.3.0 e o Controller 0.9.2 ainda não foram homologados juntos.

Você vai subir o Backstage no Kind com o **plugin IaC Stack 0.3.0** e o **controller 0.9.2**. No portal, escolha um Golden Path, dê um nome à instância e revise a `IaCStack` gerada. No terminal, envie a intenção ao cluster, confira o plano e aprove a execução.

Comece por **Terraform · NGINX**. Os outros dois exemplos usam o mesmo portal e o mesmo cluster. Cada Golden Path gera uma stack independente.

| Golden Path | Instância | O que você vai ver |
| --- | --- | --- |
| Terraform · NGINX | `web` | Duas réplicas do NGINX com a página “Managed by Terraform” |
| Ansible · NGINX | `page` | Uma nova página no NGINX que o instalador deixou rodando para o Ansible |
| Terraform · HTTP Echo | `echo` | Um serviço HTTP que responde “Hello from Kind” |

## 1. Prepare o Kind {#step-1}

Use Linux/amd64, Bash, Docker com BuildKit, Kind recente, kubectl, Helm 3+, Git, Python 3.9+ e [kubectl iacstack 0.9.2]({{< relref "/docs/getting-started/install-cli#cli-091" >}}). Reserve as portas locais `3000`, `5556` e `7007`. Você também vai precisar de um **repositório público vazio no GitHub** e acesso para fazer `git push`.

Use um cluster descartável e dados de exemplo. Os runners podem ler stacks e criar claims em todos os namespaces. Quem tem acesso aos Workflows do Argo ou aos Secrets de revisão do Tekton pode ler o plano.

```bash
mkdir iacstack-kind-lab
cd iacstack-kind-lab
git init
git remote add origin https://github.com/iacstack/iac-stack-controller.git
git fetch --depth 1 origin {{% quickstart-ref %}}
git checkout --detach FETCH_HEAD
kind create cluster --name iacstack-backstage --wait 2m
kubectl config current-context
```

Confirme `kind-iacstack-backstage`. Execute os próximos comandos na raiz desse clone. Pare se algum passo falhar.

## 2. Escolha o motor {#step-2}

{{< engine-tabs >}}

O [instalador](https://github.com/iacstack/iac-stack-controller/blob/{{% quickstart-ref %}}/examples/backstage-kind/install-092.sh) instala o motor e uma única instância do controller. Ele também monta o runner de Ansible e aplica os arquivos de RBAC, volumes e workflows dos dois Quickstarts. Cada intenção seleciona `terraform-manual` ou `ansible-manual` pelo nome.

{{< engine-part "argo" >}}

```bash
bash examples/backstage-kind/install-092.sh argo
kubectl -n argo get workflowtemplates.argoproj.io
```

O [values.yaml do Argo](https://github.com/iacstack/iac-stack-controller/blob/{{% quickstart-ref %}}/examples/backstage-kind/argo/values.yaml) aponta para os dois WorkflowTemplates em `argo`.

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
bash examples/backstage-kind/install-092.sh tekton
kubectl -n tekton get pipelines.tekton.dev
```

O [values.yaml do Tekton](https://github.com/iacstack/iac-stack-controller/blob/{{% quickstart-ref %}}/examples/backstage-kind/tekton/values-092.yaml) aponta para os dois Pipelines em `tekton` e fixa os digests das especificações admitidas pelo Tekton Pipelines `v1.20.0`.

{{< engine-part "end" >}}

## 3. Publique o catálogo de teste {#step-3}

Crie no GitHub um repositório público **vazio**, sem README, chamado `iacstack-kind-catalog`. Substitua `seu-usuario` pelo proprietário em minúsculas. Reserve o caminho `../kind-lab` para um diretório novo. O plugin lê as definições pelo GitHub e os runners baixam os módulos sem credenciais.

```bash
python3 examples/backstage-kind/catalog.py seu-usuario/iacstack-kind-catalog ../kind-lab
git -C ../kind-lab/catalog log --oneline --stat
```

Confira os dois commits locais. O primeiro contém apenas os módulos Terraform e o playbook. O segundo liga três ofertas aos três Golden Paths. O arquivo `../kind-lab/registry.yaml` fica fora do repositório do catálogo e fixa os commits e os digests usados pelo portal.

```bash
git -C ../kind-lab/catalog push -u origin main
```

## 4. Abra o Backstage {#step-4}

O [portal de exemplo](https://github.com/iacstack/iac-stack-controller/tree/{{% quickstart-ref %}}/examples/backstage-kind/portal) verifica os dois pacotes do [plugin 0.3.0](https://github.com/iacstack/backstage-plugin-iacstack/releases/tag/v0.3.0), registra o template do Scaffolder e usa o Dex para o login local. A primeira compilação pode levar alguns minutos.

```bash
bash examples/backstage-kind/portal.sh ../kind-lab
```

Defina uma senha exclusiva para o laboratório. Quando o script pedir o token do GitHub, **pressione Enter** para usar a prévia sem token. Se quiser abrir uma PR pelo portal, leia a opção abaixo antes de responder.

{{< lab-example "Opcional · Enviar uma proposta ao GitHub pelo Backstage" >}}

Use um token de curta duração limitado ao repositório do catálogo, com **Contents** e **Pull requests** em leitura e escrita. Informe-o apenas no prompt do instalador. Ele fica em um Secret local. O portal recebe permissão para solicitar infraestrutura. A aprovação do plano continua com o operador.

{{< lab-example "end" >}}

Deixe o terminal aberto. Acesse [IaC Stack no Backstage](http://localhost:3000/iacstack), clique em **Sign In** e entre com `squad@example.org` e a senha que criou. Selecione **Português (BR)**. Você verá três Golden Paths e as três ofertas que eles usam.

## 5. Solicite o NGINX {#step-5}

1. Na seção **Golden Paths**, clique em **Solicitar** no cartão **Terraform · NGINX**.
2. Em **Nome da instância**, digite `web`. Confira o destino `kind/iacstack-quickstart` e clique em **Revisar arquivos**.
3. Expanda `infra/kind/iacstack-quickstart/web-stack.yaml`. Confira `web-stack`, `modules/terraform-nginx`, o commit do módulo e `terraform-manual`.

Use `apiVersion: iacstack.io/v1beta1` na Stack. Se o plugin gerar alpha, ajuste apenas esse campo na cópia local antes de colar ou no PR antes da revisão. Confira o YAML final antes da sincronização.

O portal gera o manifesto sem acesso à API do Kubernetes. Neste laboratório, você faz a sincronização com o Kind. Use **uma** das opções abaixo.

**Com a prévia**, abra outro terminal na raiz do clone, confirme o contexto e execute o segundo comando. Cole apenas o YAML revisado, pressione Enter e depois Ctrl+D.

```bash
kubectl config current-context
kubectl create -f -
```

{{< lab-example "Com uma PR · Sincronizar o manifesto após o merge" >}}

Se forneceu o token no passo 4, clique em **Enviar para revisão** e acompanhe a tarefa no Scaffolder. Confira a PR no GitHub. Depois do merge na `main`, use estes comandos no lugar de colar o YAML. O merge registra a intenção no Git. O plano ainda precisa de aprovação.

```bash
git -C ../kind-lab/catalog pull --ff-only
kubectl create -f ../kind-lab/catalog/infra/kind/iacstack-quickstart/web-stack.yaml
```

{{< lab-example "end" >}}

## 6. Revise e aprove o plano {#step-6}

```bash
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"PLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan web-stack -n iacstack-quickstart
```

Espere `3 to add, 0 to change, 0 to destroy` para o Deployment, o Service e o ConfigMap da página. Confira as duas réplicas. Se o plano corresponder ao pedido, substitua `PLAN_ID` pelo ID revisado. Se houver divergência, [investigue antes de aprovar]({{< relref "/docs/getting-started/quickstart-review" >}}).

```bash
kubectl iacstack approve web-stack -n iacstack-quickstart --plan-id PLAN_ID
```

## 7. Confira o resultado {#verified}

```bash
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m &&
  kubectl get iacstack web-stack -n iacstack-quickstart
kubectl get iacstack web-stack -n iacstack-quickstart -o jsonpath='{.status.execution.workflowUID}{" "}{.status.execution.reason}{" "}{.status.execution.closure}{"\n"}'
kubectl get --raw /api/v1/namespaces/iacstack-quickstart/services/iacstack-demo:80/proxy/
```

A tabela mostra `NAME  STATUS  APPROVAL  DRIFT  NEXT ACTION  AGE`.

Confira `Verified`, `In sync` e o HTML da página “Managed by Terraform”.

{{< lab-example "Testar Ansible e HTTP Echo no mesmo catálogo" >}}

Repita os passos 5 a 7 uma vez por cartão. Troque `web-stack` pelo nome indicado, use o novo `PLAN_ID` e substitua o último comando pelo teste do serviço correspondente. As três stacks ficam em `iacstack-quickstart`.

**Ansible · NGINX** — use `page` para gerar `page-stack`. Mantenha `Hello from Ansible` em `message`. O plano deve indicar `changed: true` para `/site/index.html`. Depois da aprovação, confira a mensagem no serviço do motor escolhido.

{{< engine-part "argo" >}}

```bash
kubectl get --raw /api/v1/namespaces/argo/services/ansible-web:80/proxy/
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
kubectl get --raw /api/v1/namespaces/tekton/services/ansible-web:80/proxy/
```

{{< engine-part "end" >}}

**Terraform · HTTP Echo** — use `echo` para gerar `echo-stack`. Confira duas criações e a resposta `Hello from Kind`.

```bash
kubectl get --raw /api/v1/namespaces/iacstack-quickstart/services/iacstack-echo:80/proxy/
```

{{< lab-example "end" >}}

## Limpeza {#cleanup}

Encerre o encaminhamento de portas com Ctrl+C. Para experimentar o outro motor, recrie o cluster e repita a partir do passo 2, reaproveitando o catálogo do passo 3.

```bash
kind delete cluster --name iacstack-backstage
```

A exclusão do cluster remove os volumes e os dados locais do Backstage. Se usou um token, revogue-o. Remova o repositório de teste no GitHub e os diretórios locais quando terminar.
