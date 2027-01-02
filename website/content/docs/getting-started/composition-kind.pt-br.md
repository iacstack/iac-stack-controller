---
title: Quickstart Kind · Composition
linkTitle: Quickstart Kind · Composition
description: Crie duas Stacks com uma solicitação e corrija o drift do NGINX sem executar o HTTP Echo de novo.
weight: 9
---

Uma equipe quer dois serviços. A plataforma oferece `web-pair` no catálogo. A equipe solicita `demo` uma vez e o Controller cria duas Stacks. `echo` instala o HTTP Echo. `web` espera `echo` ficar pronta e instala o NGINX com duas réplicas. Cada Stack tem seu próprio plano e aprovação.

Você vai montar o catálogo do zero, assumir o papel de solicitante e depois revisar os planos. No final, vai alterar só o NGINX e comprovar que o HTTP Echo não executou de novo.

A instalação usa o chart OCI e a CRD opcional do mesmo pacote. O checkout fornece o exemplo, com catálogo, permissões, valores e workflow. O runner baixa os scripts genéricos e módulos nas revisões indicadas.

Extensões opcionais · [publique um endpoint](#endpoint) ou [envie a URL para uma verificação HTTP](#inputrefs).

## 1. Prepare um Kind descartável {#plugin-download}

**Como ler o exemplo:** `web-pair` é a oferta reutilizável. `demo` é o pedido de uma equipe. `echo` e `web` são as duas partes desse pedido. É por isso que você envia um único YAML, mas revisa dois planos de criação.

Use Linux AMD64, Bash, Docker local, Kind v0.30.0, kubectl, Helm 3, Git, OpenSSL e sha256sum. Você precisa de internet para baixar os arquivos, imagens e dependências, mas não de uma conta na nuvem.

Abra um terminal em uma pasta vazia. [Instale o plugin v0.9.2]({{< relref "/docs/getting-started/install-cli#cli-091" >}}). Continue **no mesmo terminal** para manter o plugin no PATH. Execute os blocos em ordem e pare se algum comando falhar.

Confirme `kubectl-iacstack v0.9.2`. Baixe a revisão exata do [exemplo](https://github.com/iacstack/iac-stack-controller/tree/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition).

```bash
kubectl iacstack version
mkdir composition-lab
cd composition-lab
git init -q
git fetch --depth 1 https://github.com/iacstack/iac-stack-controller.git bdba0a76782c215ec2fcbce78886fa31299c9332
git checkout --detach FETCH_HEAD
```

Isole o kubeconfig e dê um nome único ao cluster. A variável `IACSTACK_INSTALLATION_NAMESPACE` informa ao plugin onde ler o catálogo e as capacidades do Controller.

```bash
export KUBECONFIG="$PWD/kind.yaml"
export IACSTACK_INSTALLATION_NAMESPACE=iacstack-system
LAB="pair-$(openssl rand -hex 4)"
kind create cluster --name "$LAB" --wait 2m
kubectl config current-context
kubectl get storageclass
```

Confira o contexto `kind-pair-…` e a StorageClass padrão. Use apenas dados de teste. O runner pode ler Stacks e criar claims no cluster. Quem lê os Workflows no Argo pode ver o plano.

## 2. Instale o Argo e registre o workflow {#step-2}

O Argo Workflows executa as tarefas do Terraform. O Controller, que você vai instalar no passo 4, decide quando cada Stack pode avançar. Aqui você só registra a sequência de tarefas. Nenhum serviço da oferta será criado ainda.

O [workflow do Kind](https://github.com/iacstack/iac-stack-controller/blob/bdba0a76782c215ec2fcbce78886fa31299c9332/website/static/examples/v0.9.2/terraform-nginx/workflow.yaml) usa o runner oficial da 0.9.2 para baixar e verificar o Terraform 1.17.3. O PVC mantém o estado separado por Stack.

```bash
helm install argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
  -n argo --create-namespace --wait
cd examples/quickstart-composition
kubectl create -f ../../website/static/examples/terraform-nginx/resources.yaml
cp ../../website/static/examples/v0.9.2/terraform-nginx/workflow.yaml workflow.yaml
kubectl iacstack contract validate workflow.yaml
kubectl create -f workflow.yaml
```

## 3. Prepare a oferta {#step-3}

Leia o template e compare o SHA-256 com `digest` em `catalog.json` e `values.yaml`. Os três devem coincidir. O índice mostra o que a equipe pode solicitar. Os valores do Helm fixam o pacote, o namespace e o workflow permitido.

```bash
cat catalog/web-pair/1.0.0/template.yaml
sha256sum catalog/web-pair/1.0.0/template.yaml
cat catalog.json values.yaml requester.yaml
```

No template, procure `dependsOn` em `web`. É essa linha que faz o NGINX esperar pelo Echo. Já `driftCheckInterval: 2m` define a frequência de verificação apenas do NGINX.

{{< quickstart-extra "Ver o template completo de web-pair" >}}

```yaml
apiVersion: catalog.iacstack.io/v1
name: web-pair
version: 1.0.0
parameters: {}
stacks:
  - id: echo
    spec:
      sourceRef:
        repository: https://github.com/iacstack/iac-stack-controller.git
        version: e3cbceca50215bbf98cae864b545e41b080d6eb9
        path: examples/terraform-http-echo
      workflowRef:
        name: terraform-manual
      lifecycle:
        deletionPolicy: Retain
  - id: web
    spec:
      dependsOn:
        - name: echo
      sourceRef:
        repository: https://github.com/iacstack/iac-stack-controller.git
        version: e3cbceca50215bbf98cae864b545e41b080d6eb9
        path: examples/terraform-nginx
      workflowRef:
        name: terraform-manual
      reconciliation:
        driftCheckInterval: 2m
      lifecycle:
        deletionPolicy: Retain
```

{{< /quickstart-extra >}}

Copie a oferta para o único nó do Kind. O Controller monta essa pasta somente para leitura. Crie o índice público, a ServiceAccount `requester` e a CRD opcional. O RBAC permite criar Compositions. A política de admissão limita essa conta à oferta e ao namespace configurados.

```bash
docker exec "$LAB-control-plane" mkdir -p /var/local/web-offers
docker cp catalog "$LAB-control-plane:/var/local/web-offers/"
kubectl create namespace iacstack-system
kubectl create configmap web-catalog -n iacstack-system --from-file=catalog.json
kubectl create -f requester.yaml
VERSION=v0.9.2
helm pull oci://ghcr.io/iacstack/charts/iacstack-controller --version "${VERSION#v}" --untar
kubectl create -f iacstack-controller/optional/iacstackcomposition.yaml
kubectl wait --for=condition=Established crd/iacstackcompositions.iacstack.io
```

## 4. Instale o Controller com Composition {#step-4}

O primeiro arquivo registra a integração com Argo. O segundo habilita `composition.enabled` e restringe a observação a `iacstack-quickstart`. Espere o Controller anunciar suas capacidades e confirme `web-pair`, versão `1.0.0`, com `echo` e `web`.

```bash
helm install iacstack ./iacstack-controller \
  -n iacstack-system --wait \
  -f ../../website/static/examples/v0.9.2/terraform-nginx/values.yaml -f values.yaml
kubectl wait -n iacstack-system configmap/iacstack-capabilities \
  --for=jsonpath='{.data.capabilities\.json}' --timeout=2m
kubectl iacstack catalog list --catalog web-catalog -n iacstack-quickstart
```

## 5. Solicite os dois serviços {#step-5}

Gere e leia o YAML da solicitação. Confira `templateRef`, versão e digest. A prévia mostra que `web` depende de `echo`. Ela verifica o esquema público, sem criar recursos ou executar Terraform.

```bash
kubectl iacstack composition generate demo --template web-pair --version 1.0.0 \
  --catalog web-catalog -n iacstack-quickstart > request.yaml
cat request.yaml
kubectl iacstack composition preview -f request.yaml --catalog web-catalog -n iacstack-quickstart
```

A CLI gera este `request.yaml`. A oferta `web-pair` tem versão própria (`1.0.0`) e dispensa parâmetros. A CLI gera a Composition em `iacstack.io/v1beta1`.

```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStackComposition
metadata:
  name: demo
  namespace: iacstack-quickstart
spec:
  parameters: {}
  suspend: false
  templateRef:
    digest: sha256:b46e16ba3fea85f202c54b4e172189b69304f73bca40253241450479fcaf48a5
    name: web-pair
    version: 1.0.0
```

O administrador do Kind pode enviar **uma** solicitação em nome de `requester`. A opção `--as` vale só para o primeiro comando. Nos comandos seguintes, você já está de volta ao papel de administrador. Aguarde `WaitingForApproval` e procure `nextAction.childID` igual a `echo`.

```bash
kubectl create --as=system:serviceaccount:iacstack-quickstart:requester -f request.yaml
kubectl wait -n iacstack-quickstart iacstackcomposition/demo \
  --for=jsonpath='{.status.phase}'=WaitingForApproval --timeout=10m
kubectl iacstack composition describe demo -n iacstack-quickstart
```

O Controller gera nomes exclusivos. Guarde os dois nomes a partir do status da Composition.

```bash
ECHO=$(kubectl get iacstackcomposition demo -n iacstack-quickstart -o jsonpath='{.status.children[?(@.id=="echo")].name}')
WEB=$(kubectl get iacstackcomposition demo -n iacstack-quickstart -o jsonpath='{.status.children[?(@.id=="web")].name}')
kubectl get iacstacks -n iacstack-quickstart
```

## 6. Revise e aprove cada plano {#review}

Para cada aprovação, anote o UID do workflow e o Plan ID. Leia o plano inteiro. Substitua `PLAN_ID` pelo ID que acabou de revisar. Se a tentativa mudar, repita a revisão. Se o plano divergir, pare. Depois do seu voto, o workflow ainda precisa de autorização para escrever. Se aparecer `Approved` com `Awaiting authorization`, aguarde. Não aprove o mesmo plano de novo.

### HTTP Echo primeiro

```bash
kubectl wait -n iacstack-quickstart "iacstack/$ECHO" \
  --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"Workflow UID: "}{.status.execution.approval.workflowUID}{"\nPlan ID: "}{.status.execution.approval.planID}{"\n"}'
kubectl iacstack plan "$ECHO" -n iacstack-quickstart
```

Aprove apenas um Deployment e um Service `iacstack-echo` com `2 to add, 0 to change, 0 to destroy`.

```bash
kubectl iacstack approve "$ECHO" -n iacstack-quickstart --plan-id PLAN_ID
```

### Depois, NGINX

Aguarde o plano da segunda Stack. Ela só avança depois que o HTTP Echo fica pronto.

```bash
kubectl wait -n iacstack-quickstart "iacstack/$WEB" \
  --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"Workflow UID: "}{.status.execution.approval.workflowUID}{"\nPlan ID: "}{.status.execution.approval.planID}{"\n"}'
kubectl iacstack plan "$WEB" -n iacstack-quickstart
```

Confira as duas réplicas de `iacstack-demo`, o Service e o ConfigMap `iacstack-page`. Aprove somente `3 to add, 0 to change, 0 to destroy` com o ID de `web`.

```bash
kubectl iacstack approve "$WEB" -n iacstack-quickstart --plan-id PLAN_ID
```

Confirme `Ready` com `counts.Ready` igual a `2`. Espere `1/1` no Echo e `2/2` no NGINX. Registre o UID da Stack `echo`, a sequência e o UID do workflow para comparar depois.

```bash
kubectl wait -n iacstack-quickstart iacstackcomposition/demo \
  --for=jsonpath='{.status.phase}'=Ready --timeout=10m
kubectl get deployments -n iacstack-quickstart
kubectl iacstack composition describe demo -n iacstack-quickstart
kubectl get iacstack "$ECHO" -n iacstack-quickstart \
  -o jsonpath='{.metadata.uid} {.status.execution.sequence} {.status.execution.workflowUID}{"\n"}' > echo.before
cat echo.before
```

## 7. Provoque e corrija o drift {#verified}

O Terraform declara duas réplicas. Ao mudar o Deployment diretamente no Kubernetes, você cria uma diferença entre o que foi pedido e o que está rodando. Essa diferença é o **drift**.

Aumente o NGINX para cinco réplicas fora do Terraform. Só `web` tem verificação periódica, dois minutos após o fim da execução anterior. Espere o próximo plano.

```bash
kubectl scale deployment/iacstack-demo -n iacstack-quickstart --replicas=5
kubectl rollout status deployment/iacstack-demo -n iacstack-quickstart --timeout=2m
kubectl wait -n iacstack-quickstart "iacstack/$WEB" \
  --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m
kubectl get iacstack "$WEB" -n iacstack-quickstart
kubectl iacstack composition describe demo -n iacstack-quickstart
```

Exemplo de `kubectl get iacstack` com o nome abreviado.

```text
NAME                  STATUS             APPROVAL  DRIFT     NEXT ACTION   AGE
iacsc-web-…           Awaiting approval  Pending   Detected  Review plan   5m
```

Na filha, procure `Detected` na coluna `DRIFT`. A Composition prioriza a ação pendente e mostra `WaitingForApproval`, com `web` como próxima revisão. Confira a nova tentativa.

```bash
kubectl wait -n iacstack-quickstart "iacstack/$WEB" \
  --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"Workflow UID: "}{.status.execution.approval.workflowUID}{"\nPlan ID: "}{.status.execution.approval.planID}{"\n"}'
kubectl iacstack plan "$WEB" -n iacstack-quickstart
```

Inicie o acompanhamento em segundo plano para registrar a fase breve `DriftDetected` durante a correção.

```bash
kubectl get iacstackcomposition demo -n iacstack-quickstart -w \
  -o custom-columns='PHASE:.status.phase,READY:.status.counts.Ready,DRIFT:.status.counts.DriftDetected' > phases.log &
WATCH_PID=$!
```

Aprove com o **novo** Plan ID somente se o plano reduzir `"5" -> "2"` réplicas e indicar `0 to add, 1 to change, 0 to destroy`.

```bash
kubectl iacstack approve "$WEB" -n iacstack-quickstart --plan-id PLAN_ID
```

Espere a Composition voltar a `Ready`. Confira o histórico, o status da Stack e o número real de réplicas. Compare a execução do Echo.

```bash
kubectl wait -n iacstack-quickstart iacstackcomposition/demo \
  --for=jsonpath='{.status.phase}'=Ready --timeout=10m
kill "$WATCH_PID"
cat phases.log
kubectl get iacstack "$WEB" -n iacstack-quickstart
kubectl get deployments -n iacstack-quickstart
kubectl get iacstack "$ECHO" -n iacstack-quickstart \
  -o jsonpath='{.metadata.uid} {.status.execution.sequence} {.status.execution.workflowUID}{"\n"}' > echo.after
diff -u echo.before echo.after
```

Em `phases.log`, procure `DriftDetected` com uma Stack pronta e uma com drift, depois `Ready` com duas prontas. `web` volta a `In sync` e o NGINX a `2/2`. **Nenhuma saída do `diff`** confirma que a Stack irmã manteve a identidade e a mesma execução.

**Se o tempo de espera acabar:** não reenvie o pedido nem repita uma aprovação. Consulte a [fase da Stack e a próxima ação]({{< relref "/docs/reference/operator-cli#operational-status" >}}). Se a fase da Composition for `Partial`, espere uma nova observação. Se for `Failed` ou `Blocked`, investigue a filha indicada antes de continuar.

## 8. Remova o laboratório {#cleanup}

Guarde os registros que quiser manter. Com `Retain`, apagar a solicitação preserva os recursos. Neste laboratório, os serviços e o estado ficam dentro do Kind. Remova só o cluster criado no passo 1.

```bash
test "$(kubectl config current-context)" = "kind-$LAB" && kind delete cluster --name "$LAB"
kind get clusters
```

Confira que o nome do laboratório desapareceu e feche o terminal para descartar as variáveis locais.

## Opcional · Acompanhe um valor até o NGINX {#endpoint}

Após a limpeza, repita os passos 1 a 6 em outra pasta, com curl e cmp. As duas variantes criam recursos com os mesmos nomes. No passo 2, depois de copiar `workflow.yaml` e **antes** da validação, selecione o [exemplo estendido](https://github.com/iacstack/iac-stack-controller/tree/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition/extra).

```bash
cp extra/workflow.yaml extra/catalog.json extra/values.yaml .
cp -R extra/catalog/web-pair/1.1.0 catalog/web-pair/
```

Use a oferta **1.1.0** no lugar da 1.0.0 a partir do passo 3. Confira o digest nos dois arquivos novos. No template, `bindings` liga o texto de `greeting` a `spec.inputs.page` na Stack web. No passo 5, substitua apenas o comando de geração.

```bash
printf '%s\n' '{"greeting":"Ola"}' > parameters.json
kubectl iacstack composition generate demo --template web-pair --version 1.1.0 \
  --parameters-file parameters.json --catalog web-catalog -n iacstack-quickstart > request.yaml
```

Confira `parameters.greeting: Ola` na solicitação e revise os dois planos como antes. O [módulo](https://github.com/iacstack/iac-stack-controller/blob/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition/page/main.tf) grava `var.page` (`Ola`) em `index.html`. A saída Terraform `endpoint` usa o nome do Service. A Stack web seleciona só esse valor público com `spec.outputs: [endpoint]`. O workflow estendido envia `terraform output -json` ao resultado da execução com `--collect-outputs`. Após o passo 6, consulte a filha.

```bash
kubectl get iacstack "$WEB" -n iacstack-quickstart \
  -o jsonpath='{.spec.inputs.page} {.status.outputPublication.state} {.status.outputs.endpoint}{"\n"}'
bash extra/check.sh "$WEB"
```

Espere `Ola Fresh http://iacstack-demo.iacstack-quickstart.svc:80/` e depois `HTTP 200 Ola`. Público significa legível no status da Stack. O Service continua interno. O [script](https://github.com/iacstack/iac-stack-controller/blob/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition/extra/check.sh) exige o endpoint esperado e atual, abre um túnel para localhost:18080 e compara o conteúdo exato da resposta. Termine com o passo 8.

O `dependsOn` ordena as Stacks. Um consumidor pode usar `inputRefs` para ler uma saída declarada pelo produtor. [Output Contracts V2]({{< relref "/docs/platform-090/impact" >}}) acompanha o impacto. Aqui o script lê a filha diretamente. O pai não repassa o endpoint.

## Opcional · Passe o endpoint a outra Stack {#inputrefs}

No exercício anterior, seu terminal lê o status. Aqui uma terceira Stack, `probe`, verifica o NGINX a partir do pod de Apply. Use um Kind novo e outra pasta. Repita os passos 1 a 5 com duas mudanças.

**Passo 2** · Depois de copiar `workflow.yaml`, antes de validá-lo, escolha o workflow estendido e a [oferta 1.2.0](https://github.com/iacstack/iac-stack-controller/blob/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition/health/catalog/web-pair/1.2.0/template.yaml). Use `1.2.0` a partir do passo 3 e confira o novo digest nos dois arquivos.

```bash
cp extra/workflow.yaml health/catalog.json health/values.yaml .
cp -R health/catalog/web-pair/1.2.0 catalog/web-pair/
```

**Passo 5** · Substitua o comando de geração. Confira a ordem `echo → web → probe` na prévia. Envie com a mesma identidade de solicitante.

```bash
printf '%s\n' '{"greeting":"Ola"}' > parameters.json
kubectl iacstack composition generate demo --template web-pair --version 1.2.0 \
  --parameters-file parameters.json --catalog web-catalog -n iacstack-quickstart > request.yaml
```

A oferta liga `Ola` a `web.inputs.page` e `probe.inputs.expected`. Este trecho da filha consumidora mostra de onde vem a URL.

```yaml
dependsOn:
  - name: web
inputRefs:
  endpoint:
    stack: web
    output: endpoint
```

No passo 6, revise e aprove os planos de Echo e NGINX. **Antes de esperar pelo pai**, confira o terceiro plano. O Controller resolve `web` para o nome gerado e entrega a saída atual ao Terraform em `var.endpoint`. Mantenha o claim do Controller habilitado no workflow.

```bash
PROBE=$(kubectl get iacstackcomposition demo -n iacstack-quickstart \
  -o jsonpath='{.status.children[?(@.id=="probe")].name}')
kubectl wait -n iacstack-quickstart "iacstack/$PROBE" \
  --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"Workflow UID: "}{.status.execution.approval.workflowUID}{"\nPlan ID: "}{.status.execution.approval.planID}{"\n"}'
kubectl iacstack plan "$PROBE" -n iacstack-quickstart
```

Revise o [módulo](https://github.com/iacstack/iac-stack-controller/blob/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition/health/probe/main.tf) e o [script](https://github.com/iacstack/iac-stack-controller/blob/bdba0a76782c215ec2fcbce78886fa31299c9332/examples/quickstart-composition/health/probe/check.py). Espere apenas `terraform_data.health`, a URL interna `http://iacstack-demo.iacstack-quickstart.svc:80/` e `Ola`. Use o Plan ID desta tentativa.

```bash
kubectl iacstack approve "$PROBE" -n iacstack-quickstart --plan-id PLAN_ID
kubectl wait -n iacstack-quickstart iacstackcomposition/demo \
  --for=jsonpath='{.status.phase}'=Ready --timeout=10m
kubectl get iacstack -n iacstack-quickstart
kubectl iacstack logs "$PROBE" -n iacstack-quickstart --step apply --container main
```

Confira as três filhas prontas e `HTTP 200 Ola`. Outro conteúdo ou código HTTP faz o Apply falhar. A verificação roda na criação ou substituição do recurso Terraform. Para monitoramento contínuo, use uma sonda própria. Limpe pelo passo 8.
