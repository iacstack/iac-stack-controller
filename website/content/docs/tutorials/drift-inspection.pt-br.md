---
title: Inspecione uma execução periódica de drift
description: Observe o agendamento de drift e o limite de aprovação em um sandbox existente.
weight: 63
---

Este é um exercício de diagnóstico para uma **stack Continuous descartável e verificada**, não o novo laboratório Manual-first homologado. O teste de campo no EKS v0.6.0 detectou uma tag externa, pausou no gate nativo do Argo e iniciou outra execução GitOps ao mudar a agenda. A aprovação gerenciada simplificada e a alteração exclusiva do agendamento ainda dependem de homologação.

## 1. Consulte a situação inicial

Use o contexto e namespace autorizados. Parta de uma stack verificada sem execução ativa. Escolha a stack explicitamente. Instale a [CLI do operador]({{< relref "/docs/reference/operator-cli" >}}) compatível, se disponível; caso contrário consulte o recurso via kubectl.

```bash
kubectl config current-context
NS=platform-system
read -r -p 'Nome da stack descartável: ' STACK
kubectl -n "$NS" get iacstack "$STACK" -o json |
  jq '{generation: .metadata.generation, reconciliation: .spec.reconciliation,
       capabilities: .status.capabilities, execution: .status.execution}'
kubectl iacstack status "$STACK" -n "$NS"
```

O trigger `DriftCheck` indica por que a execução foi agendada; não garante uma pipeline somente leitura. Com `capabilities.check` false, o workflow normal de reconciliação pode rodar e exigir aprovação ou alterar a infraestrutura conforme seu contrato. Confira o alias e o modo real de aprovação antes de continuar.

## 2. Observe uma execução agendada

Use uma agenda existente ou, somente em stack descartável cujos responsáveis autorizaram o teste, configure um intervalo curto na declaração de origem (por exemplo, `driftCheckInterval: 2m`). Preserve os demais campos de reconciliação. Não combine intervalo e cron. Para stacks gerenciadas por GitOps altere via Git. Na v0.6.0, mudar a agenda pode disparar um novo GitOps ou cancelar uma execução em espera. Aguarde essa execução inicial chegar a um estado terminal conhecido antes de medir o disparo periódico.

Para testar no EKS real, confira identidade AWS, região, VPC e o Security Group exato pertencente à stack. Use somente uma tag exclusiva do lab e não exigida por políticas ou outro responsável; preserve o valor original. Em Kind, use o [exercício local de drift de ConfigMap]({{< relref "/docs/kind-labs" >}}#3-altere-um-configmap-fora-do-workflow), sem AWS. Não altere regras de entrada ou saída neste exercício. Após a edição externa não mude o spec da stack; aguarde a próxima execução agendada.

```bash
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
```

Quando aparecer uma nova execução, confira `DriftCheck`, sequência, referência do Workflow e fase. Use o nome exato do step de plan retornado por `steps` (no workflow manual EKS, `Terraform-Plan`):

```bash
kubectl iacstack logs "$STACK" -n "$NS" --step Terraform-Plan
```

Confira se o plan contém somente a diferença de tag esperada. Pare se houver outras mudanças. Um plan sem mudanças pode terminar sem gate. Para gate gerenciado compatível, siga a [documentação de aprovação]({{< relref "/docs/operations/approval" >}}); o gate nativo do Argo tem procedimento separado. Detectar drift não autoriza a remediação. Nunca aprove um plan que não revisou.

### EKS: exemplo de alteração de tag (somente sandbox autorizado)

Estes comandos pressupõem uma stack já provisionada e a agenda ativa. Use o profile AWS autorizado já selecionado, Bash, jq e AWS CLI. A checagem abaixo precisa mostrar exatamente o Security Group do lab, com a conta e VPC esperadas. Se falhar, **não execute** o próximo bloco. Confirme a propriedade da stack e que a tag proposta não faz parte da configuração gerenciada ou de uma política.

```bash
export AWS_PAGER=""
read -r -p 'ID da conta AWS autorizada: ' EXPECTED_ACCOUNT
read -r -p 'Região AWS: ' REGION
read -r -p 'ID da VPC do lab: ' VPC_ID
read -r -p 'ID do Security Group da stack: ' SG_ID
ACTUAL_ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
test -n "$EXPECTED_ACCOUNT" && test "$ACTUAL_ACCOUNT" = "$EXPECTED_ACCOUNT" &&
  aws ec2 describe-security-groups --region "$REGION" --group-ids "$SG_ID" --output json |
  jq -e --arg vpc "$VPC_ID" --arg sg "$SG_ID" --arg account "$EXPECTED_ACCOUNT" '
    .SecurityGroups | select(length == 1) | .[0] |
    select(.VpcId == $vpc and .GroupId == $sg and .OwnerId == $account)'
```

Somente após essa confirmação, crie a tag exclusiva se ela ainda não existir. Se já existir, pare e investigue; não a sobrescreva.

```bash
TAG_KEY=IaCStackDriftLab
aws ec2 describe-security-groups --region "$REGION" --group-ids "$SG_ID" \
  --output json |
  jq -e --arg key "$TAG_KEY" '
    .SecurityGroups | select(length == 1) | .[0] |
    [(.Tags // [])[] | select(.Key == $key)] | length == 0' &&
  aws ec2 create-tags --region "$REGION" --resources "$SG_ID" \
    --tags "Key=$TAG_KEY,Value=out-of-band"
```

Aguarde o trigger periódico sem alterar o spec. Revise o plan antes de qualquer decisão. Após remediação autorizada, confira a tag:

```bash
aws ec2 describe-security-groups --region "$REGION" --group-ids "$SG_ID" \
  --query "SecurityGroups[0].Tags[?Key=='IaCStackDriftLab']" --output json
```

A expectativa é `[]` se a tag foi removida pelo apply. Se não houve remediação, restaure apenas a tag criada por este experimento pelo fluxo autorizado; nunca remova tag de outro responsável. Este bloco reproduz a natureza da observação histórica, não atesta a correção de drift gerenciado na release.

## 3. Verifique e restaure

Registre trigger, sequence, attempt, UID do workflow, resultado do plan, modo de aprovação e estado do recurso antes e depois. Uma rejeição não deve alterar o alvo. Se a execução estiver em estado terminal e o experimento terminou, restaure a tag exclusiva do lab e a agenda original pelo mesmo fluxo autorizado de gestão. Na v0.6.0, restaurar a agenda pode disparar outra execução; confira o resultado em vez de presumir que o controller está ocioso. Não exclua state, locks ou artifacts compartilhados.

A homologação futura deverá demonstrar alteração da agenda sem disparar GitOps Apply e correção de drift real via aprovação gerenciada. Este exercício não comprova nenhum desses comportamentos. [Configuração do agendamento]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) · [Limpeza do EKS]({{< relref "/docs/eks-labs/cleanup" >}}).
