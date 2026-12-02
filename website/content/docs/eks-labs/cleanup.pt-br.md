---
title: Encerrar o laboratório
weight: 40
---

As stacks usam deletionPolicy: Retain. Para remover recursos criados, mantenha cluster, runner, roles e state disponíveis enquanto o Terraform calcula o destroy. Confira o ID, conta e região de cada alvo.

```bash
# One existing lab stack at a time
STACK=direct-apply-security-group
kubectl -n platform-system patch iacstack "$STACK" --type=merge \
  -p '{"spec":{"lifecycle":{"destroy":true}}}'
kubectl -n platform-system get iacstack "$STACK" -w
```

Abra a tentativa no Argo, confira as exclusões no plano e aprove apenas se corresponderem aos recursos do exercício. Repita para manual-approval-security-group, opa-s3-private e opa-vpc se foram criados. A stack opa-s3-public bloqueada nunca criou bucket. Confira cada alvo novamente pelas consultas no tutorial e só então remova a respectiva IaCStack. Os anexos registram limpezas em rodadas anteriores. O teardown governado completo desta versão parametrizada ainda precisa de aceite.

Após verificar a AWS e a ausência de tentativas ativas, remova as associações Pod Identity e roles criadas para o lab, arquive os relatórios e trate as versões do bucket segundo sua retenção. Se criou o EKS exclusivamente para os exercícios, remova-o com eksctl. Em um EKS compartilhado, encerre apenas os recursos dedicados.
