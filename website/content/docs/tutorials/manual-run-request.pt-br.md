---
title: Envie um RunRequest individual
description: Confira um pedido sem alterações, um input inválido e uma mudança de mensagem com aprovação manual.
weight: 66
---

Para este exercício com OpenTofu, crie um Kind separado com `kind create cluster --name iacstack-manual --wait 2m` e escolha Argo no guia Kubernetes.

**v0.8.5** Continue após [verificar a stack do Argo no Kind]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}#verified). Mantenha o terminal aberto.

## 1. Confira o alvo e as permissões

Use a `hello-stack` já verificada e sem agendamento. Anote o UID da stack, a geração e a sequência antes de começar.

Use um namespace isolado e uma stack autorizada para você. A permissão de criação no namespace pode abranger outras stacks. Espere duas respostas `yes`.

```bash
CTX=kind-iacstack-manual NS=platform-system STACK=hello-stack
test "$(kubectl config current-context)" = "$CTX"
kubectl -n "$NS" get iacstack "$STACK" -o custom-columns=UID:.metadata.uid,GEN:.metadata.generation,SEQ:.status.execution.sequence
kubectl -n "$NS" auth can-i create iacstackrunrequests.iacstack.io
kubectl -n "$NS" auth can-i get iacstackrunrequests.iacstack.io
```

## 2. Execute uma vez sem overrides

A CLI captura UID, geração e anotação de revisão da stack. Guarde o nome único do pedido para este evento. Uma submissão bem-sucedida indica que o Kubernetes gravou o pedido imutável. Uma mudança real ainda pode exigir aprovação.

```bash
REQUEST="manual-run-$(date -u +%Y%m%d%H%M%S)"
test "$(kubectl config current-context)" = "$CTX" &&
  kubectl iacstack run "$STACK" -n "$NS" --name "$REQUEST"
```

Repita as consultas até o pedido terminar. Se houver dúvida sobre o envio, consulte o mesmo nome antes de tentar de novo. Pare se o plano trouxer mudanças inesperadas.

```bash
kubectl iacstack request "$REQUEST" -n "$NS"
kubectl iacstack status "$STACK" -n "$NS"
kubectl -n "$NS" get iacstackrunrequest "$REQUEST" -o jsonpath='{.spec.stackRef}{"\n"}{.status.workflow}{"\n"}'
```

Espere `Succeeded / NoChanges`, `Confirmed`, gatilho `RunRequest` e apenas uma nova sequência. Compare UID e geração da stack com os valores originais e o UID do workflow com o recibo. Confira novamente após a reconciliação. Uma sequência `GitOps` sem outro motivo indica falha no teste. A identidade do pedido pode mudar o hash da execução.

## 3. Teste um input protegido

Use dados fictícios. `event_source` contém o termo protegido `source`. Uma política de admissão pode negar a criação antes. Registre esse resultado separadamente.

```bash
BAD="$REQUEST-invalid"
test "$(kubectl config current-context)" = "$CTX" &&
  kubectl iacstack run "$STACK" -n "$NS" --name "$BAD" --input event_source=sample-only
```

Procure `Rejected / InvalidOverrides` e `NotStarted`. A mensagem deve identificar a chave e omitir o valor. A sequência da stack deve continuar igual. Consulte as [regras de override]({{< relref "/docs/reference/run-requests" >}}).

```bash
kubectl iacstack request "$BAD" -n "$NS"
kubectl -n "$NS" get iacstackrunrequest "$BAD" -o jsonpath='{.status.closure}{" "}{.status.message}{"\n"}'
kubectl iacstack status "$STACK" -n "$NS"
```

## 4. Somente Kind — aprove uma mensagem temporária

No laboratório descartável do Kind, o responsável pela stack pode permitir um único valor para o input `message` existente. Essa edição declarativa separada exige permissão de patch. Pare se a stack já tiver regras de override.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual &&
kubectl --context kind-iacstack-manual -n platform-system patch iacstack hello-stack \
  --type merge -p '{"spec":{"allowedOverrides":{"message":{"enum":["Day two"]}}}}'
```

Uma execução GitOps normal pode começar. Aguarde `GEN` igual a `SEEN` e a stack pronta. A CLI lerá a nova geração. Um pedido para a geração anterior está desatualizado.

```bash
kubectl -n platform-system get iacstack hello-stack -o custom-columns=GEN:.metadata.generation,SEEN:.status.observedGeneration
kubectl iacstack status hello-stack -n platform-system
```

Envie um novo pedido e acompanhe o recibo.

```bash
CHANGE="$REQUEST-message"
test "$(kubectl config current-context)" = kind-iacstack-manual &&
  kubectl iacstack run hello-stack -n platform-system --name "$CHANGE" --input "message=Day two"
kubectl iacstack request "$CHANGE" -n platform-system
```

Aguarde a decisão pendente. Confirme o nome e o UID do pedido antes de conferir os logs.

```bash
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack logs hello-stack -n platform-system --step plan
```

Repita a [revisão e decisão do Kind]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}#review) para o plano que muda apenas a mensagem da ServiceAccount para `Day two`. A regra de input continua exigindo aprovação, autorização do controller e claim do runner. Após o apply espere `Succeeded / Verified` no recibo.

```bash
kubectl iacstack request "$CHANGE" -n platform-system
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{"\n"}'
```

O valor declarado continua `Hello from Kind`. A reconciliação contínua pode propor um segundo plano para restaurá-lo. Revise e aprove esse plano separadamente com o próprio ID. Confira a anotação restaurada. Investigue qualquer apply incerto antes da recuperação.

## 5. Guarde os recibos e faça a limpeza

Registre em privado nomes e UIDs dos pedidos, UID do workflow, sequência, tentativa e resultado. Os logs atuais podem mudar para outra execução. `DERIVED_REQUEST` descreve outro mecanismo de reconciliação. Preserve recibos para deduplicação. Nunca exclua um pedido ativo ou incerto para cancelá-lo.

Depois que a execução terminar, remova apenas este cluster descartável com `kind delete cluster --name iacstack-manual`.
