---
title: Quickstart Tekton · Kubernetes com PVC
description: Crie uma ServiceAccount com OpenTofu em um cluster existente usando a StorageClass da plataforma.
weight: 16
---

**v0.8.0 · Tekton Pipelines** Crie uma ServiceAccount com OpenTofu em um cluster existente usando a StorageClass da plataforma.

## 1–2. Confira o ambiente e prepare a plataforma

Conclua o [preparo comum]({{< relref "/docs/getting-started/tekton-setup" >}}) para o perfil `pvc` antes de começar. Use um repositório Git privado e uma pasta nova. Defina `SC` com a classe usada nos dois PVCs. Em EKS Auto Mode, confira o provisionador `ebs.csi.eks.amazonaws.com`.

## 3. Gere, valide e registre a Pipeline

Se quiser visualizar a Pipeline completa, com suas tasks e steps, abra o YAML de [referência gerado pela CLI v0.8.0](https://github.com/iacstack/iac-stack-controller/blob/main/website/static/examples/tekton-lab/kubernetes-pipeline-example.yaml). Os valores de imagem, revisão Git e ambiente são ilustrativos. **Não aplique essa cópia.** O comando abaixo gera o `workflow.yaml` correto com os seus valores.

{{< lab-file "tekton-lab/kubernetes-pipeline-example.yaml" >}}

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

## 4. Envie a intenção da stack

O exemplo usa `Continuous`. A criação da stack já dispara o plano.

Se quiser visualizar a intenção completa, abra o YAML do [exemplo no repositório](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/tekton-lab/pvc-stack.yaml). O comando abaixo gera o arquivo local com os valores do seu ambiente.

{{< lab-file "tekton-lab/pvc-stack.yaml" >}}

```bash
sed "s/KIT_SHA/$KIT_SHA/g" "$LAB/pvc-stack.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
kubectl create -f "$SESSION/stack.yaml"
kubectl iacstack status "$STACK" -n platform-system
kubectl iacstack steps "$STACK" -n platform-system --verbose
```

## 5. Revise e aprove o plano

Siga a [aprovação do plano atual]({{< relref "/docs/getting-started/tekton-review" >}}). Espere uma criação e nenhuma outra ação. Após `Ready / Verified / Confirmed`, confira o alvo.

## 6. Confira a execução e o recurso

```bash
kubectl -n "$EXEC" get pvc
kubectl -n iacstack-quickstart get sa hello-stack -o json |
  jq '{uid:.metadata.uid,message:.metadata.annotations.message,automount:.automountServiceAccountToken}'
```

Espere dois PVCs `Bound`, mensagem `Hello from Tekton` e `automount=false`.

## 7. Drift opcional, destroy e limpeza

O teste de drift documentado para Tekton usa [EKS/S3]({{< relref "/docs/getting-started/tekton-drift" >}}). Não execute os comandos AWS neste cenário PVC. Aqui, siga para o destroy.

Solicite um novo plano de destruição, revise e aprove somente após conferir o alvo. Finalize com a [limpeza do exemplo]({{< relref "/docs/getting-started/tekton-review" >}}#cleanup).
