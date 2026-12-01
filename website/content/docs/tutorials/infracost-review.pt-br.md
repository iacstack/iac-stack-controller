---
title: Workflow com revisão de custos no Infracost
weight: 50
---

Associe a estimativa de custo à execução que produziu o plano. O lab compara dois tamanhos de um volume EBS gp3 e termina no plan, sem criar infraestrutura.

![Plano, comparação de custo, revisão e caminhos de somente plan ou apply]({{< site-asset "diagrams/workflow-infracost.pt-br.svg" >}})

## 1. Gere o plano de referência

Salve a [fixture de plan com EBS]({{< site-asset "examples/aws-review/main.tf" >}}) como `main.tf` em um diretório novo. Instale Terraform e Infracost CLI 2.4.2 ou posterior. Os dados do provider AWS são fictícios para planejar localmente. Pare no plan e na revisão de custos.

```bash
terraform init -input=false
terraform validate
terraform plan -input=false -out=review.tfplan
terraform show -json review.tfplan > review.plan.json
```


## 2. Compare as estimativas mensais


```bash
infracost auth login
infracost scan review.plan.json --json > cost-20.json
infracost inspect --file cost-20.json --summary

terraform plan -input=false -var=volume_size_gib=40 -out=review-40.tfplan
terraform show -json review-40.tfplan > review-40.plan.json
infracost scan review-40.plan.json --json > cost-40.json
infracost inspect --file cost-40.json --summary
```

Compare as estimativas para os volumes propostos de 20 GiB e 40 GiB. A diferença entre os dois planos hipotéticos é a variação de custo deste exemplo. Em um workflow real, compare a mudança proposta com o custo de referência existente. Registre premissas, recursos sem estimativa e limites de cobertura.

## 3. Conecte o relatório à aprovação

Aplique os [templates de análise do Argo]({{< site-asset "examples/aws-review/review-steps.yaml" >}}) no namespace do workflow e chame o template `infracost` por `templateRef`. Passe o artefato JSON do plan e uma imagem versionada com a CLI. Forneça `infracost/token` em um Secret para autenticação não interativa. Mostre o resumo de custos junto ao plano e disponibilize o JSON detalhado para quem aprovar. A ausência de um relatório obrigatório deve interromper o caminho de aprovação.

Em um workflow com steps cujo passo `plan` publica o artefato `plan-json`, inclua o passo abaixo após o plan. Substitua o valor da imagem pela referência versionada.

```yaml
- - name: infracost-review
    templateRef:
      name: iacstack-plan-review
      template: infracost
    arguments:
      parameters:
        - name: image
          value: INFRACOST_IMAGE
      artifacts:
        - name: plan-json
          from: "{{steps.plan.outputs.artifacts.plan-json}}"
```

No modo somente plan, encerre após a revisão. Num workflow com apply, peça aprovação para o plano exato, autorize e confirme a tentativa e aplique apenas o plano binário salvo. O template de análise anexa a estimativa à execução. A aprovação e o apply pertencem ao workflow.

[CLI do Infracost](https://www.infracost.io/docs/features/cli_commands/) · [Contrato de execução]({{< relref "/docs/reference/execution-contract" >}})
