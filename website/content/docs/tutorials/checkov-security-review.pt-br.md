---
title: Workflow com revisão de segurança no Checkov
weight: 40
---

Analise o plano do Terraform antes da aprovação. O exemplo mantém o relatório completo na execução do Argo e deixa a decisão de bloqueio explícita.

![Análise Checkov e decisão de política antes da aprovação e do apply]({{< site-asset "diagrams/workflow-checkov.pt-br.svg" >}})

## 1. Gere um plano com um achado conhecido

Em um diretório novo, salve a [fixture de plan com EBS]({{< site-asset "examples/aws-review/main.tf" >}}) como `main.tf` e baixe [checkov-report.sh]({{< site-asset "examples/scripts/checkov-report.sh" >}}). Instale Terraform, Checkov e jq. A fixture usa credenciais fictícias do provider e serve para revisar o plan. Não execute apply nela.

```bash
terraform init -input=false
terraform validate
terraform plan -input=false -out=review.tfplan
terraform show -json review.tfplan > review.plan.json
```

O plano descreve um volume EBS gp3 com criptografia desabilitada.

## 2. Compare os modos informativo e de bloqueio


```bash
bash checkov-report.sh review.plan.json checkov-report.json
jq '[.results.failed_checks[] | {check_id, check_name, resource}]' checkov-report.json
jq -e 'all(.results.failed_checks[]; .check_id != "CKV_AWS_3")' checkov-report.json
```

O relatório deve incluir o achado `CKV_AWS_3` de criptografia. No modo informativo, publique o relatório e prossiga para revisão. No modo de bloqueio, o achado faz o último comando retornar um código diferente de zero. Gere e analise o plano corrigido, sem apply:

```bash
terraform plan -input=false -var=volume_encrypted=true -out=encrypted.tfplan
terraform show -json encrypted.tfplan > encrypted.plan.json
bash checkov-report.sh encrypted.plan.json encrypted-report.json
jq -e 'all(.results.failed_checks[]; .check_id != "CKV_AWS_3")' encrypted-report.json
```

O último comando deve retornar zero para este gate específico de criptografia. Outros achados podem permanecer.

## 3. Conecte a análise ao workflow

Aplique os [templates de análise do Argo]({{< site-asset "examples/aws-review/review-steps.yaml" >}}) no namespace do workflow e invoque o template `checkov` por `templateRef`. Passe o artefato JSON do plan e uma imagem versionada com Checkov e jq. Deixe `block-check` vazio para revisão informativa ou passe `CKV_AWS_3` para que o output `security-blocked` seja verdadeiro quando a verificação falhar. Use esse output para seguir para **Blocked** ou **Revisão** e preserve o relatório em ambos os casos. Falha do scanner ou de geração do relatório interrompe a etapa.

Em um workflow com steps cujo passo `plan` publica o artefato `plan-json`, inclua o passo abaixo após o plan. Substitua o valor da imagem pela referência versionada.

```yaml
- - name: checkov-review
    templateRef:
      name: iacstack-plan-review
      template: checkov
    arguments:
      parameters:
        - name: image
          value: CHECKOV_JQ_IMAGE
      artifacts:
        - name: plan-json
          from: "{{steps.plan.outputs.artifacts.plan-json}}"
```

Na aprovação, mostre o resumo do plan, a quantidade de achados e o relatório da mesma tentativa. Após aprovação, autorize e aplique o plano binário associado ao relatório. O exemplo fornece o template de análise para encaixar no plan, na aprovação e no apply do seu workflow.

[Checkov com Terraform plan](https://www.checkov.io/7.Scan%20Examples/Terraform%20Plan%20Scanning.html) · [Contrato de execução]({{< relref "/docs/reference/execution-contract" >}})
