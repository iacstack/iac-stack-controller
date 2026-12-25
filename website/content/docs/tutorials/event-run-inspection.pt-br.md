---
title: Inspecione uma execução individual por evento
description: Envie e acompanhe uma RunRequest sem alterar a declaração da Stack.
weight: 64
---

Use uma stack descartável já reconciliada, controller/CRDs/runner v0.6.0 compatíveis, Bash, jq e uma identidade Kubernetes autorizada para o alvo. Este exercício documenta o caminho pela API observado no teste de campo EKS; o lab limpo com aprovação gerenciada e a ausência de GitOps redundante ainda não foram homologados. Não use o runner legado EKS v0.4.0 para esse pedido. Não é uma integração EventBridge.

## 1. Solicite a execução da definição sem mudanças

Confirme que a stack selecionada está sem execução ativa e que o workflow registrado suporta pedidos individuais com autorização e claim do UID concreto do Workflow. Confira o contrato de plan/aprovação: mesmo um pedido sem overrides pode rodar Apply se houver mudanças reais. Não use uma stack de produção neste exercício.

Escolha um nome de recurso Kubernetes único para o teste; capture UID, generation e revision da mesma resposta da API. Envie sem overrides de runtime. O comando abaixo cria um pedido imutável, não um patch na stack.

```bash
kubectl config current-context
NS=platform-system
read -r -p 'Nome da stack descartável: ' STACK
read -r -p 'Nome único do pedido: ' REQUEST
SNAPSHOT="$(kubectl -n "$NS" get iacstack "$STACK" -o json)" &&
  jq -e --arg name "$REQUEST" '
    {
      apiVersion: "iacstack.io/v1alpha1",
      kind: "IaCStackRunRequest",
      metadata: {name: $name, namespace: .metadata.namespace},
      spec: {stackRef: {
        name: .metadata.name,
        uid: .metadata.uid,
        generation: .metadata.generation,
        revisionAnnotation: (.metadata.annotations["iacstack.io/revision"] // "")
      }}
    }' <<< "$SNAPSHOT" |
  kubectl create --validate=strict -f -
```

A resposta de criação confirma armazenamento, não reserva nem permissão de apply. Se a resposta for incerta, consulte esse nome antes de tentar novamente; não crie outro nome para o mesmo evento. Consulte a [idempotência do pedido]({{< relref "/docs/reference/run-requests" >}}).

## 2. Acompanhe o pedido, não apenas a stack atual

```bash
kubectl -n "$NS" get iacstackrunrequest "$REQUEST" -w
# Interrompa o watch com Ctrl+C.
kubectl -n "$NS" get iacstackrunrequest "$REQUEST" -o json |
  jq '.status | {phase, reason, closure, sequence, attempt, workflow, baseIntentHash, intentHash}'
kubectl iacstack status "$STACK" -n "$NS"
```

O caso bem-sucedido no EKS v0.6.0 terminou como `Succeeded / NoChanges`. O runner v0.4.0 anterior falhou em Terraform-Validate. Ambos foram seguidos por uma execução GitOps separada sem edição de spec naquela sessão. Uma execução posterior pode substituir o status e a seleção de logs atuais da stack. Preserve nome, namespace e UID do workflow do pedido individual; se retido e autorizado, inspecione os steps daquele workflow no Argo em vez de atribuir ao pedido os logs da execução seguinte. `DERIVED_REQUEST` descreve outro slot de reconciliação.

Se houver um plan com mudanças, siga o [contrato de aprovação]({{< relref "/docs/operations/approval" >}}) configurado. O pedido externo nunca concede aprovação.

## 3. Entenda overrides inválidos e retenção

Só podem ser sobrescritos nomes de inputs existentes e autorizados explicitamente por `spec.allowedOverrides`; sem regras, overrides são negados. Uma chave não declarada foi recusada como `InvalidOverrides`, sem reservar execução no lab. Consulte a [referência da API]({{< relref "/docs/reference/run-requests" >}}) para conferir nomes, valores string e limites. Evite alterar a allowlist apenas para executar um evento rejeitado. Preserve registros para deduplicação e diagnóstico conforme a política de retenção da plataforma; não exclua um registro ativo ou de fechamento desconhecido para cancelar a execução.

A homologação futura deverá demonstrar uma execução efetiva para uma base convergida e sem alterações, acesso histórico a steps/logs e diagnóstico útil de overrides. Não interprete esses objetivos como comportamento já entregue.
