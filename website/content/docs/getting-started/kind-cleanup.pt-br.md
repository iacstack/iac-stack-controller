---
title: "Limpeza em cluster existente"
description: "Kind · Terraform · Argo / Tekton"
weight: 13
---

Use somente no cluster de teste do [Quickstart Kind]({{< relref "/docs/getting-started/quickstart" >}}). Verifique o contexto, a identidade e os recursos antes de modificar a intenção. Se houver mudanças pendentes, não prossiga até entender o resultado. O exemplo usa `Retain`. Para remover os recursos gerenciados, solicite a destruição antes de excluir a stack.

```bash
kubectl config current-context
kubectl get iacstacks,deployments,services -n iacstack-quickstart
```

Se criou `echo-stack`, execute a sequência para ela primeiro, substituindo `web-stack` em todos os comandos. Depois repita para `web-stack`.

```bash
kubectl patch iacstack web-stack -n iacstack-quickstart --type=merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"PLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan web-stack -n iacstack-quickstart
```

Confirme que o plano remove somente os recursos desta stack. Substitua `PLAN_ID` pelo ID revisado.

```bash
kubectl iacstack approve web-stack -n iacstack-quickstart --plan-id PLAN_ID
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=10m &&
  kubectl get iacstack web-stack -n iacstack-quickstart
kubectl get iacstack web-stack -n iacstack-quickstart -o jsonpath='{.status.execution.workflowUID}{" "}{.status.execution.reason}{" "}{.status.execution.closure}{"\n"}'
```

Confirme `Verified` e `Confirmed` antes de excluir a intenção.

```bash
kubectl delete iacstack web-stack -n iacstack-quickstart
```

### Instalação exclusiva do teste

Confira os dois manifests do passo 4 antes de remover a instalação. `resources.yaml` inclui o namespace inteiro, o PVC de estado e RBAC de cluster. Preserve tudo que for compartilhado ou ainda estiver em uso. Após guardar as evidências, remova os históricos e Secrets de revisão deste teste pela identidade da execução. Escolha o motor instalado.

{{< engine-tabs >}}

{{< engine-part "argo" >}}

```bash
kubectl delete -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.1/terraform-nginx/workflow.yaml
kubectl delete -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/resources.yaml
helm uninstall iacstack-controller -n iacstack-system
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
kubectl delete -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.1/terraform-nginx/tekton/workflow.yaml
kubectl delete -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/tekton/resources.yaml
helm uninstall iacstack-controller -n iacstack-system
```

{{< engine-part "end" >}}
