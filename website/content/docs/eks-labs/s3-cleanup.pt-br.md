---
title: EKS · Limpeza do laboratório
weight: 33
---

No mesmo terminal, confira a conta, o cluster, a região e os UIDs antes de destruir recursos. Se houver execução ativa ou resultado incerto, pare e preserve o estado.

```bash
kubectl config current-context
aws sts get-caller-identity --query Account --output text
kubectl get iacstacks -n iacstack-quickstart
```

## Fila opcional {#queue}

Só execute se criou a `queue-stack`. Confira o UID e verifique se a fila do teste está vazia.

```bash
kubectl patch -f queue-stack.yaml --type=merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

```bash
kubectl wait -f queue-stack.yaml --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan queue-stack -n iacstack-quickstart
```

Aprove apenas a remoção da fila de exemplo com o novo ID. Espere `0 to add, 0 to change, 1 to destroy`.

```bash
kubectl iacstack approve queue-stack -n iacstack-quickstart --plan-id PLAN_ID
```

```bash
kubectl wait -f queue-stack.yaml --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=10m &&
  kubectl get iacstack queue-stack -n iacstack-quickstart
kubectl get iacstack queue-stack -n iacstack-quickstart -o jsonpath='{.status.execution.workflowUID}{" "}{.status.execution.reason}{" "}{.status.execution.closure}{"\n"}'
```

Confira `Verified` e `Confirmed` antes de excluir a intenção.

```bash
kubectl delete -f queue-stack.yaml
```

## Bucket de exemplo e associação {#eks-revoke-runner}

Complete o [passo 8]({{< relref "/docs/eks-labs/s3" >}}#cleanup) antes de excluir a intenção. Se rejeitou a criação, verifique que o bucket de exemplo não existe.

```bash
kubectl delete -f stack.yaml
```

Se não houver mais stacks dependentes, confira o ID criado no passo 4. Só remova a associação se foi criada por você neste laboratório.

```bash
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --association-id "$ASSOC_ID" --query 'association.[associationId,namespace,serviceAccount,roleArn]'
```

```bash
aws eks delete-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID"
```

## Instalação exclusiva do laboratório {#platform-only}

Se o controller e os manifests são exclusivos deste teste, remova-os depois de preservar as evidências. Confira antes se o namespace `iacstack-quickstart` e as permissões não são compartilhados.

```bash
kubectl delete -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.1/terraform-eks/$ENGINE_NS/workflow.yaml
kubectl delete -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-eks/$ENGINE_NS/resources.yaml
helm uninstall iacstack-controller -n iacstack-system
```

Preserve instalações compartilhadas, o bucket de estado e a role fornecida. Para recursos dedicados, remova também os históricos, Secrets de revisão, PVCs e o motor após conferir seus proprietários. Guarde versões do estado pelo prazo definido pela equipe. Não apague locks ativos.

{{< lab-example "Opcional · Remover a role criada no passo 4" >}}

Use apenas para a role temporária criada pelo exemplo. Confira o ARN e confirme que nenhuma outra associação usa a role.

```bash
[[ "$ROLE_NAME" == iacstack-lab-"$ENGINE_NS"-* &&
   "$ROLE_ARN" == "arn:aws:iam::$ACCOUNT_ID:role/$ROLE_NAME" ]] &&
aws iam detach-role-policy --role-name "$ROLE_NAME" --policy-arn arn:aws:iam::aws:policy/PowerUserAccess &&
aws iam delete-role --role-name "$ROLE_NAME"
```

{{< lab-example "end" >}}
