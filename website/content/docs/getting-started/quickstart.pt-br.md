---
title: Quickstart · Kind
linkTitle: Kind
description: Use o OpenTofu para criar a ServiceAccount hello-stack e aprove o plano pelo terminal.
weight: 10
---

Você vai criar um cluster local descartável. Use Docker com contêineres Linux, Kind 0.30.0 e uma pasta vazia. O nome `iacstack-manual` precisa estar livre.

## 1. Instale o plugin {#plugin-download}

[Instale o kubectl iacstack v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) para acompanhar a execução, revisar o plano e aprovar a mudança.

Com `kubectl`, Helm 3+ e curl disponíveis, abra o Bash nessa pasta. Use uma nova sessão para isolar o `KUBECONFIG` do laboratório.

```bash
export KUBECONFIG="$PWD/kind-iacstack.yaml"
kind create cluster --name iacstack-manual --wait 2m
```

## 2. Instale o motor de workflows {#step-2}

Selecione um motor para atualizar os próximos passos. Se já estiver instalado, vá ao passo 3.

{{< engine-tabs >}}

{{< engine-part "argo" >}}

O Argo usa a StorageClass padrão. Use dados de exemplo, pois quem lê o Workflow pode ver o plano.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm \
  -n argo-workflows --create-namespace --wait
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Nesta prévia, peça à plataforma o [kit e a imagem do runner]({{< relref "/docs/getting-started/adoption-kit" >}}) e uma StorageClass POSIX privada.

Use aprovação via `CustomRun` e restrinja o acesso aos Secrets de revisão. Aguarde o controller e o webhook ficarem disponíveis.

```bash
kubectl apply -f https://github.com/tektoncd/pipeline/releases/download/v1.18.0/release.yaml
kubectl -n tekton-pipelines wait --for=condition=Available --timeout=5m \
  deployment/tekton-pipelines-controller deployment/tekton-pipelines-webhook
```

{{< engine-part "end" >}}

## 3. Instale o IaC Stack Controller {#step-3}

O Helm busca a configuração no repositório. Se o controller já acompanha `platform-system` com esse motor, pule a instalação.

{{< engine-part "argo" >}}

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/kind-lab/quickstart-values.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Crie apenas os namespaces que ainda não existem.

```bash
kubectl create namespace iacstack-quickstart
kubectl create namespace tekton-pvc
```

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/adoption/tekton-pvc-values.yaml
```

{{< engine-part "end" >}}

Confira se os três tipos de recurso foram registrados.

```bash
kubectl get crd iacstacks.iacstack.io iacstackapprovals.iacstack.io iacstackclaims.iacstack.io
```

## 4. Registre o workflow {#step-4}

{{< engine-part "argo" >}}

O arquivo já cria a ServiceAccount `iacstack-quickstart` do runner, as permissões, o volume e o WorkflowTemplate. Não é preciso criar outra conta no Helm.

{{< lab-file "kind-lab/quickstart-manual.yaml" "workflow.yaml" "Ver o WorkflowTemplate do Argo e as permissões" >}}

```bash
kubectl create -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/kind-lab/quickstart-manual.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

{{< lab-file "adoption/tekton-pvc-access.yaml" "access.yaml" "Ver conta, permissões e volumes" >}}

{{< lab-file "adoption/tekton-pvc.yaml" "workflow.yaml" "Ver a Pipeline do Tekton" >}}

```bash
curl -fsSL -o access.yaml https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/adoption/tekton-pvc-access.yaml
curl -fsSL -o workflow.yaml https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/adoption/tekton-pvc.yaml
```

Edite os dois arquivos. Substitua todas as ocorrências de cada marcador.

- Em `access.yaml`, troque `STORAGE_CLASS` pelo nome da StorageClass.
- Em `workflow.yaml`, use `KIT_HTTPS_URL` para a URL do kit, `KIT_COMMIT` para o SHA completo aprovado e `RUNNER_IMAGE_DIGEST` para a imagem com digest.

Valide o contrato e teste o workflow localmente. Se os dois comandos passarem, crie os recursos de acesso.

```bash
kubectl iacstack contract validate workflow.yaml
kubectl iacstack contract test workflow.yaml
```

```bash
kubectl create -f access.yaml
kubectl create -f workflow.yaml
```

{{< engine-part "end" >}}

## 5. Envie a intenção {#step-5}

A intenção escolhe o workflow em `workflowRef` e indica o código do OpenTofu em `sourceRef`. O resultado será a conta `hello-stack` no namespace `iacstack-quickstart`.

{{< engine-part "argo" >}}

{{< lab-file "kind-lab/quickstart-stack.yaml" "stack.yaml" "Ver a intenção" >}}

```bash
curl -fsSL -o stack.yaml https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/kind-lab/quickstart-stack.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

{{< lab-file "adoption/pvc-intent.yaml" "stack.yaml" "Ver a intenção" >}}

```bash
curl -fsSL -o stack.yaml https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/adoption/pvc-intent.yaml
```

Em `stack.yaml`, substitua `MODULE_COMMIT` pelo SHA aprovado do módulo `hello` no repositório cadastrado como `quickstart`. Esse commit é diferente do commit do kit.

{{< engine-part "end" >}}

```bash
kubectl create -f stack.yaml
```

## 6. Revise e aprove o plano {#review}

Aguarde o pedido de aprovação. O primeiro comando mostra o UID da execução e o ID do plano. O segundo mostra as mudanças.

```bash
kubectl wait -f stack.yaml --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}'
kubectl iacstack plan hello-stack -n platform-system
```

{{< engine-part "argo" >}}

Para a criação, espere `1 to add, 0 to change, 0 to destroy`. Confira o nome `hello-stack`, a mensagem `Hello from Kind` e `automount_service_account_token = false`.

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Para criar, espere `operation` igual a `apply` e apenas `create: 1` em `actions`. Confira os commits de `module` e `scripts`. A revisão resume as ações, então confira o destino e os valores em `stack.yaml`.

{{< engine-part "end" >}}

### Aprove o plano revisado {#decision}

Substitua `PLAN_ID` pelo ID que acabou de revisar. Aprove em até uma hora. Se algum comando falhar, a execução mudar ou o plano divergir, pare e refaça a revisão.

```bash
kubectl iacstack approve hello-stack -n platform-system --plan-id PLAN_ID
```

## 7. Confira o resultado {#verified}

```bash
kubectl wait -f stack.yaml --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl iacstack status hello-stack -n platform-system
```

Confirme `Verified` e `Confirmed` para o mesmo `WORKFLOW_UID`. Se o resultado for incerto, preserve o estado e não repita a aplicação.

```bash
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o yaml
```

Confira a mensagem de `stack.yaml` em `metadata.annotations.message` e o campo `automountServiceAccountToken: false`.

Se escolheu o Argo, você pode [corrigir drift]({{< relref "/docs/tutorials/manual-drift" >}}) antes da limpeza. Para [publicar NGINX com Terraform]({{< relref "/docs/getting-started/quickstart-nginx" >}}), use outro cluster.

## 8. Limpe o laboratório {#cleanup}

O cluster é descartável e guarda todos os recursos locais deste exercício. Confira o contexto. Se for `kind-iacstack-manual` e você já salvou o que precisa, remova esse cluster e feche a sessão.

```bash
kubectl config current-context
```

```bash
kind delete cluster --name iacstack-manual
```
