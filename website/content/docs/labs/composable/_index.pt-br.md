---
title: Labs de pipeline componível
description: Cinco workflows opcionais da próxima alpha, do apply direto até segurança e política juntos.
weight: 30
draft: true
---

**Prévia de desenvolvimento.** Os exemplos estão na branch de teste e ainda não
fazem parte da alpha publicada. Pipeline de referência, relatório HTML, Checkov
e OPA são opcionais. Dá pra usar seu próprio workflow e implementar só o
contrato de execução do controller.

## Prepare um Kind descartável uma vez

Siga o [quickstart de Kind]({{< relref "/docs/getting-started/quickstart" >}}) pra
instalar Argo e o controller e criar a ServiceAccount do lab. Use um cluster
separado de qualquer ambiente que queira manter. Os exemplos criam ConfigMaps,
não infraestrutura na AWS.

No checkout de `dev/v0.1.0-alpha.3`, construa e carregue o runner de
desenvolvimento. Use o nome do seu cluster em `KIND_CLUSTER`.

```bash
KIND_CLUSTER=iacstack-quickstart
docker build --platform linux/amd64 --target runner-opentofu -t iacstack-runner-opentofu:compose-dev .
kind load docker-image iacstack-runner-opentofu:compose-dev --name "$KIND_CLUSTER"
python3 -m venv /tmp/iacstack-compose-venv
/tmp/iacstack-compose-venv/bin/python -m pip install 'PyYAML==6.0.3'
/tmp/iacstack-compose-venv/bin/python examples/composable-pipeline/render.py --out /tmp/iacstack-compose
kubectl apply -f /tmp/iacstack-compose/workflows.yaml
helm upgrade iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --namespace platform-system --version 0.1.0-alpha.2 --wait \
  -f website/static/examples/quickstart/controller-config.yaml \
  -f /tmp/iacstack-compose/controller-values.yaml
```

O último arquivo substitui a lista de workflows registrados **só no cluster do
lab**. Mantém a release atual do controller e cadastra os cinco aliases de teste.
Pra usar Terraform, construa e carregue o target `runner-terraform` e gere os
manifests com `--engine terraform --runner-image iacstack-runner-terraform:compose-dev`.

## Use S3 para guardar o state

As cinco receitas aceitam a mesma opção de backend S3. Escolha na hora de gerar
os manifests dos workflows. O padrão continua sendo Kubernetes, então o
quickstart de Kind segue funcionando sem conta AWS.

Pra usar S3, comece com um lab novo e um **bucket privado que já existe**. Use um
prefixo separado por lab ou ambiente. O gerador coloca o state de cada stack em
`<prefixo>/<stack>/terraform.tfstate`. O backend usa criptografia no servidor
e o arquivo `<chave>.tflock` pra travar o state durante a execução. Mantenha
o bloqueio de acesso público e o versionamento ativados no bucket. O gerador não cria bucket, não copia
state e não migra stacks existentes entre Kubernetes e S3. Não troque o backend
de uma stack existente nem reutilize o prefixo dela pra outra instalação.

Para S3, use o controller, os CRDs e o runner da mesma revisão de desenvolvimento.
O [preparo do CI em Kind](https://github.com/iacstack/iac-stack-controller/blob/624897c53f0da337cccfec90f159e7deef197f7d/tests/e2e/run.py#L296-L315) usa o chart do checkout e a imagem local do controller. O chart alpha.2 do preparo básico acima não foi testado com essa opção de S3.
Depois de instalar o controller de desenvolvimento, gere os manifests com o comando abaixo.
Substitua o nome do bucket, a região AWS dele e o prefixo antes de aplicar os
manifests ou registrar os aliases.

```bash
/tmp/iacstack-compose-venv/bin/python examples/composable-pipeline/render.py \
  --out /tmp/iacstack-compose \
  --backend s3 \
  --s3-bucket meu-bucket-privado-de-state \
  --s3-region us-east-1 \
  --s3-prefix labs/composable
```

Os exemplos continuam gerenciando ConfigMaps no Kubernetes. A identidade AWS
serve pra ler e gravar o state, não pra provisionar infraestrutura na AWS.
Associe a identidade à ServiceAccount do runner, `argo-workflows/iacstack-quickstart`,
por exemplo com EKS Pod Identity ou IRSA. Limite a role à listagem do bucket no
prefixo escolhido, à leitura e gravação do state e à leitura, gravação e
exclusão do arquivo `.tflock`. Se o bucket usar uma chave KMS gerenciada pelo cliente, dê também as permissões necessárias
nessa chave. Pra acesso entre contas, o runner pode usar `--first-role` e,
opcionalmente, `--second-role`. Nesse caso, use uma imagem do runner com a AWS
CLI e configure a relação de confiança de cada role. Não passe chaves AWS em
inputs da stack, manifests ou saídas.

**O state remoto e os artefatos do Argo são independentes.** Essas opções só
configuram onde Terraform ou OpenTofu guarda o state. O HTML de revisão e os
artefatos da aprovação gerenciada continuam dependendo de um repositório de
artefatos configurado à parte no Argo.

## Rode as cinco receitas

Aplique um manifesto gerado de cada vez. Acompanhe o workflow no Argo e o
status da IaCStack antes de iniciar o próximo cenário.

| Lab | Arquivo em `/tmp/iacstack-compose` | O que observar |
| --- | --- | --- |
| 1. Direto | `compose-direct.yaml` | Validate e Plan rodam, depois o Apply cria o ConfigMap sem pausa. |
| 2. Aprovação manual | `compose-manual.yaml` | Revise o Plan e escolha **Approve** ou **Reject** no nó pausado do Argo. Rejeitar não cria o ConfigMap. |
| 3. OPA | `compose-opa.yaml` | O workflow escolhe `baseline` e `kind`. Uma mensagem normal passa; `deny-me` bloqueia. |
| 4. Checkov | `compose-checkov.yaml` | Checkov verifica o HCL do módulo. O apply só segue se o scanner passar, sem chamar OPA. |
| 5. Checkov + OPA | `compose-combined.yaml` | Scanner e política têm papéis distintos. Os dois precisam permitir o apply. Use `deny-me` pra ver o OPA bloquear depois de o Checkov passar. |

```bash
kubectl apply -f /tmp/iacstack-compose/compose-direct.yaml
kubectl -n platform-system get iacstack
kubectl -n argo-workflows get workflows
kubectl -n iacstack-quickstart get configmap compose-direct \
  -o jsonpath='{.data.message}'
```

No lab de OPA ou no combinado, altere um input e acompanhe a nova execução.
Quando o OPA negar, o ConfigMap deve manter o valor anterior.

```bash
kubectl -n platform-system patch iacstack compose-opa --type merge \
  -p '{"spec":{"inputs":{"message":"deny-me"}}}'
```

No manual, depois de rejeitar, peça uma **nova execução** alterando a mensagem,
revise o novo Plan e aprove aquela execução. O Apply verifica e usa o plano
salvo, sem gerar outro plano pra aplicar. No fim, exclua o cluster descartável
como no quickstart de Kind.

## O que cada arquivo faz

Os arquivos abaixo ficam em [`examples/composable-pipeline/`](https://github.com/iacstack/iac-stack-controller/tree/dev/v0.1.0-alpha.3/examples/composable-pipeline). Edite a etapa que quer mudar sem precisar alterar as outras.

| Arquivo | Responsabilidade |
| --- | --- |
| `recipes.yaml` | Define as cinco combinações de etapas e os profiles OPA usados por cada receita. |
| `render.py` | Gera os templates do Argo, os aliases do controller e os manifests das stacks. Também seleciona o backend do state. |
| `scripts/validate.sh` | Baixa o commit exato, prepara o diretório do módulo e valida o HCL sem abrir o state remoto. |
| `scripts/plan.sh` | Inicializa o backend, salva o plano binário e gera os artefatos de revisão ou a entrada do OPA quando habilitados. |
| `scripts/checkov.py` | Escaneia o HCL do módulo e retorna se a checagem passou ou bloqueou. |
| `scripts/opa.sh` | Avalia o plano com os profiles selecionados e devolve a decisão da política. |
| `scripts/route.sh` | Combina o resultado do Plan, do Checkov e do OPA para seguir, pedir aprovação, bloquear ou encerrar sem mudanças. |
| `scripts/approval-request.sh` | No modo de aprovação gerenciada, anuncia qual plano aguarda decisão, com prazo e os campos exigidos. O passo de pausa é gerado pelo Argo; não é outro script. |
| `scripts/authorize.sh` | Não libera o Apply se houver bloqueio, rejeição ou nenhuma mudança. Quando a receita exige, também pede autorização de execução ao controller. |
| `scripts/apply.sh` | Confere a identidade do plano, obtém autorização quando exigida, aplica o arquivo salvo e verifica o resultado. |
| `scripts/helpers/execution-context.sh` | Carrega e valida a intenção, o commit e o destino. Fornece a função que identifica o plano junto com esse contexto. |
| `scripts/helpers/backend.sh` | Prepara o módulo e inicializa o backend escolhido: Kubernetes ou S3. |
| `scripts/helpers/auth.sh` | Usa a identidade do runner ou assume as roles AWS configuradas, sem passar credenciais por artefatos. |
| `policy/profiles.json` e `policy/*.rego` | Definem os profiles opcionais e as regras que avaliam as mudanças do plano. |
| `kubectl-iacstack` | Cliente opcional pra baixar a evidência e enviar uma decisão pelo terminal. Não roda dentro da pipeline. |
| `tests/verify.py` | Testa os manifests gerados, os caminhos dos scripts e o contrato local de segurança e autorização. |

## Como os arquivos se conectam

```text
recipes.yaml → render.py → WorkflowTemplate do Argo

validate.sh
  ↓
plan.sh
  ↓
Checkov → OPA (etapas opcionais)
  ↓
route.sh
  ↓
aprovação humana, se exigida
  ↓
authorize.sh
  ↓
apply.sh, se liberado
```

O **Plan** salva o binário no workspace da execução e gera a identificação do
plano. O **Checkov** lê o código; o **OPA** usa as mudanças do plano. Se a receita
pedir revisão, o workflow pausa antes da autorização. O **Apply** confere a
identificação e usa o binário já salvo, sem gerar um plano novo pra aplicar.
Bloqueio, rejeição ou ausência de mudanças não disparam Apply.

## Opere pelo terminal

O lab manual acima usa a pausa nativa do Argo. Para testar aprovação pelo Kubernetes, use builds de desenvolvimento do controller e do runner. O chart publicado usado no preparo acima não oferece esse modo. Veja o [passo a passo da aprovação pelo terminal]({{< relref "/docs/operations/terminal-approval" >}}).

## Use só as peças que você quiser

- **Pipeline:** abra o [recipes.yaml](https://github.com/iacstack/iac-stack-controller/blob/dev/v0.1.0-alpha.3/examples/composable-pipeline/recipes.yaml). Reaproveite os templates do Argo, copie uma receita ou substitua qualquer bloco. Os passos auxiliares preservam o contrato de execução.
- **HTML:** passe `--report` ao gerar os manifests só se o Argo já tiver um repositório privado de artefatos. O Plan mantém o log e publica o HTML como `plan-review`. Numa pipeline própria, o comando independente é `terraform show -json tfplan | iacstack report plan --output plan.html` (ou `tofu show`). O JSON do plano não vai pro log nem é publicado.
- **Identidade AWS:** sem roles extras, Plan e Apply usam a identidade que o runner já tem. Numa variante AWS com AWS CLI, configure `--first-role` e, se precisar, `--second-role`. Cada pod se autentica novamente. Não passe credenciais de sessão por parâmetro ou artefato. O lab de Kind não gerencia AWS.
- **Profiles OPA:** quem mantém o workflow escolhe os profiles; a IaCStack só escolhe o alias registrado. O profile agrupa módulos Rego. O engine indexa o que de fato muda pelo tipo do recurso. Módulo fora do escopo retorna `NotApplicable`. Erro ou mudança sem cobertura bloqueia uma execução governada. Módulos compartilhados rodam uma vez. A prioridade é erro → bloqueio → aprovação → apply direto. O pacote de políticas é imutável por revisão gerada.
- **PCI e não PCI:** o catálogo tem esses exemplos como referência, sem prometer conformidade. Pra adicionar uma regra, crie o módulo Rego e inclua no profile; só novas execuções do workflow que usa esse profile pegam a mudança. Testamos os profiles AWS com fixtures de plano; no Kind o profile do lab é `kind`. Quando a política for obrigatória, controle quais aliases cada consumidor pode selecionar.

{{< plan-report-example >}}. O relatório foi gerado pela CLI a partir de um plano ilustrativo; não provisiona AWS.

O plano salvo e a entrada do OPA ficam no volume exclusivo da execução, não nos
artefatos de revisão. Restrinja o acesso a esse volume e ao armazenamento dos
relatórios.

## O que já foi homologado

- **Kind, Terraform e OpenTofu:** as cinco receitas rodaram na suíte de aprovação gerenciada, e o HTML ficou acessível após a remoção do Pod do Plan. As cinco receitas foram geradas com S3. O teste separado de execução com state S3 rodou as receitas direta e Checkov + OPA contra um serviço compatível local.
- **Ainda falta no EKS:** validar a identidade real do runner, o state e o lock na AWS, o repositório de artefatos do Argo e o Apply com o plano revisado. O Kind não valida permissões reais da AWS.

[Testes da funcionalidade no Kind](https://github.com/iacstack/iac-stack-controller/actions/runs/47176050678) · [Regressão do ciclo de vida](https://github.com/iacstack/iac-stack-controller/actions/runs/47176050734)
