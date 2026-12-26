---
title: Tekton · Kubernetes / StorageClass
description: Crie uma ServiceAccount com OpenTofu em um cluster existente usando a StorageClass da plataforma.
weight: 16
---

**Candidata 0.8.0 · Tekton experimental.** Crie uma ServiceAccount com OpenTofu em um cluster existente usando a StorageClass da plataforma.

Conclua o [preparo comum]({{< relref "/docs/getting-started/tekton-setup" >}}) para o perfil `pvc` antes de começar. Use um repositório Git privado e uma pasta nova. Defina `SC` com a classe usada nos dois PVCs. Em EKS Auto Mode, confira o provisionador `ebs.csi.eks.amazonaws.com`.

## 1. Gere e versione a Pipeline

```bash
set -euo pipefail
kubectl config current-context
WF=tekton-hello EXEC=tekton-pvc STACK=hello-stack
kubectl iacstack generate workflow --engine tekton --tool opentofu \
  --name "$WF" --preset manual-approval --service-account qs-pvc \
  --backend pvc --storage-class "$SC" \
  --scripts-repository "$KIT_URL" --scripts-path workflow --scripts-revision "$KIT_SHA" \
  --runner-image "$RUNNER_IMAGE" --output "$WF"
kubectl iacstack contract validate "$WF/workflow.yaml"
kubectl iacstack contract test "$WF/workflow.yaml" --case C09
git add -- "$WF"
git diff --cached -- "$WF"
```

Confira o digest da imagem, o SHA, a conta e o backend. O teste C09 é offline. Após revisar, registre só a Pipeline no cluster.

```bash
git commit -m "Register $WF" -- "$WF"
kubectl -n "$EXEC" apply -f "$WF/workflow.yaml"
kubectl iacstack workflows describe "$WF" --engine tekton -n "$EXEC"
```

## 2. Envie a intenção

O exemplo usa `Continuous`. A criação da stack já dispara o plano.

```bash
sed "s/KIT_SHA/$KIT_SHA/g" "$LAB/pvc-stack.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
kubectl create -f "$SESSION/stack.yaml"
kubectl iacstack status "$STACK" -n platform-system
kubectl iacstack steps "$STACK" -n platform-system --verbose
```

## 3. Revise, aprove e confira

Siga a [aprovação do plano atual]({{< relref "/docs/getting-started/tekton-review" >}}). Espere uma criação e nenhuma outra ação. Após `Ready / Verified / Confirmed`, confira o alvo.

```bash
kubectl -n "$EXEC" get pvc
kubectl -n iacstack-quickstart get sa hello-stack -o json |
  jq '{uid:.metadata.uid,message:.metadata.annotations.message,automount:.automountServiceAccountToken}'
```

Espere dois PVCs `Bound`, mensagem `Hello from Tekton` e `automount=false`. Finalize com a [limpeza do exemplo]({{< relref "/docs/getting-started/tekton-review" >}}#cleanup).
