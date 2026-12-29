---
title: "Crie seu próprio workflow"
description: "Argo Workflows · Tekton Pipelines"
weight: 65
---

Comece com uma cópia da referência do [Kind]({{< relref "/docs/getting-started/quickstart" >}}). Você pode trocar o projeto, o runner, os plugins e a ordem das etapas. Preserve no perfil os nomes de entrada, os resultados e as garantias de autorização que seu workflow implementa.

## 1. Baixe uma referência em uma pasta vazia

Escolha o motor. O exercício abaixo é local.

{{< engine-tabs >}}

{{< engine-part "argo" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/values.yaml -o values.yaml
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/resources.yaml -o resources.yaml
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/workflow.yaml -o workflow.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/tekton/values.yaml -o values.yaml
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/tekton/resources.yaml -o resources.yaml
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/tekton/workflow.yaml -o workflow.yaml
```

{{< engine-part "end" >}}

## 2. Ajuste a implementação

1. **`resources.yaml`**. Separe a permissão de criar claims, o acesso do motor a resultados e o acesso ao alvo. No Kind, o Role do alvo cobre os recursos do NGINX e do Echo. Adicione os verbos necessários para outros tipos de objeto.
2. **`workflow.yaml`**. Escolha um nome novo e mantenha o checkout da plataforma em revisão fixa, fora da pasta do módulo. Guarde comandos de validação, plano, política e aplicação em arquivos versionados. O YAML define a ordem, os volumes, as imagens e as interfaces entre etapas.
3. **`values.yaml`**. Registre um alias novo. Aponte `templateRef.name` ou `pipelineRef.name` para a definição publicada. No Tekton, recalcule o SHA-256 da spec admitida após qualquer alteração. Preserve os demais aliases da instalação.

## 3. Valide o contrato

```bash
kubectl iacstack contract validate workflow.yaml
kubectl iacstack contract test workflow.yaml --mode offline
```

No cluster isolado, siga a ordem de instalação do [Quickstart]({{< relref "/docs/getting-started/quickstart" >}}#step-3) com os arquivos revisados. Use uma stack de teste com `spec.workflowRef.name` igual ao novo alias. Verifique identidade, revisão, aprovação, resultado e limpeza. Um teste offline não executa o runner.
