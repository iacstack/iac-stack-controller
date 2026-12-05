# Bootstrap da conta AWS de homologação

Faça **uma vez**, com o seu login da conta pessoal de laboratório. Não é necessário criar chave AWS permanente nem guardar credencial AWS no GitHub. O bootstrap chama a AWS CLI no perfil indicado; os workflows só assumem uma role temporária por OIDC. O script confirma a conta antes de qualquer escrita e não sobe o EKS.

## 1. Travar o GitHub

No repositório `iacstack/iac-stack-controller`, proteja a branch `test/alpha3-eks-homologation` contra alterações não revisadas. Em **Settings → Environments**, crie `aws-e2e` com:

- **Required reviewers**: opcional. Com um mantenedor e disparo manual, não há segunda aprovação no processo atual.
- **Deployment branches and tags → Selected branches and tags**: adicione apenas a branch exata `test/alpha3-eks-homologation`, sem tags nem curingas.
- Desabilite bypass das regras de proteção por administradores, quando disponível.

A lista exata de branches no Environment é obrigatória mesmo com a mesma restrição na trust policy AWS. Use uma nova execução manual, em vez de emprestar seu login ou permitir que alguém repita a sua execução. Se decidir autorizar outra branch futuramente, proteja a branch e adicione o nome exato aqui, no guard do workflow e na chamada de bootstrap com outro `--branch`.

## 2. Conferir e criar

Pré-requisitos na sua máquina: **Python 3, AWS CLI v2** e **gh** autenticado com o seu usuário. Use um bucket com nome globalmente único, dedicado só a esse lab. O script cria o bucket privado e versionado se ele ainda não existir. Se reaproveitar um bucket existente, o script valida região, bloqueio de acesso público, versionamento, SSE-S3 e propriedade; não sobrescreve suas políticas ou lifecycle.

```bash
AWS_PROFILE=meu-perfil-do-lab
export AWS_REGION=us-east-1
AWS_ACCOUNT_ID=123456789012   # substitua explicitamente pelo ID da conta do lab
EKS_LAB_BUCKET=nome-global-unico-do-seu-bucket
AWS_E2E_ACTOR_ID=$(gh api user --jq '.id')

aws sts get-caller-identity --profile "$AWS_PROFILE"
```

Confirme o ID da conta e o usuário GitHub antes de seguir. Primeiro, gere o JSON para inspeção, **sem chamar a AWS**:

```bash
python3 tests/eks/iam/bootstrap.py \
  --account "$AWS_ACCOUNT_ID" --region "$AWS_REGION" --bucket "$EKS_LAB_BUCKET" \
  --actor-id "$AWS_E2E_ACTOR_ID" --branch test/alpha3-eks-homologation
```

Depois, aplique com seu perfil de bootstrap (com permissão de provisionamento):

```bash
python3 tests/eks/iam/bootstrap.py \
  --account "$AWS_ACCOUNT_ID" --region "$AWS_REGION" --bucket "$EKS_LAB_BUCKET" \
  --actor-id "$AWS_E2E_ACTOR_ID" --branch test/alpha3-eks-homologation \
  --profile "$AWS_PROFILE" --apply
```

A saída é um JSON com as variáveis para **aws-e2e → Environment variables**: copie cada nome e valor. Não coloque os valores no Git, e não envie token, chave ou sessão da AWS. O workflow usa os ARNs como identificadores, não como credenciais. Se uma política da conta impedir a chamada, não alargue IAM para `*` só para contornar; confira a ação indicada.

## Separação de responsabilidades

| Role | Quem assume | Pra quê |
|---|---|---|
| `iacstack-e2e-github` | OIDC do repositório, Environment, ID de usuário e refs exatos | Criar/desmontar o EKS e a rede provisionada pelo lab, associar roles predefinidas e enviar as imagens candidatas ao ECR privado. |
| `iacstack-e2e-eks-cluster` | Serviço EKS | Gerenciar o cluster e suas dependências. |
| `iacstack-e2e-eks-node` | Instâncias EC2 dos nós gerenciados | Rede IPv4 (VPC CNI), pull de imagens no ECR e suporte ao agente de Pod Identity. Não é a identidade dos runners. |
| `iacstack-e2e-runner` | Pod Identity: Service Account `iacstack-e2e-runner`, namespace `iacstack-e2e-*` num cluster de sessão | Operar no prefixo de state, artefatos e workspace de execução do lab e manipular os security groups identificados do teste. |
| `iacstack-e2e-artifact` | Pod Identity: `argo-workflows/argo-workflows-server` | Ler os artefatos privados de revisão. Não lê state nem o workspace com o plano binário, e não altera infraestrutura. |

O comando cria as cinco roles e as roles vinculadas de EKS, EKS Nodegroup e Auto Scaling quando faltam. A identidade de leitura de artefatos é separada da identidade que executa a infraestrutura. Durante os testes o GitHub não tem `iam:CreateRole` nem permissão para escrever policies; seu acesso IAM é `iam:PassRole` sobre as quatro roles que ele precisa referenciar, condicionado ao serviço de destino, e `iam:GetRole` somente na role dos nós gerenciados do EKS. Se você já executou um bootstrap anterior sem essa leitura, repita o comando com os mesmos parâmetros para atualizar a policy inline. O bootstrap não cria um novo cluster.

State, artefatos de revisão e workspace da execução ficam no bucket privado abaixo de `iacstack-eks-e2e/<sessão>/`. O Plan publica o plano binário e o workspace em `workspace/<UID-do-workflow>/` só para o runner usar no Apply. Não há PVC/EBS para esse transporte. O Argo Server acessa apenas os artefatos de revisão em `artifacts/`. O backend S3 usa locking nativo: só o runner pode remover o objeto `.tflock`. O GitHub pode ler state para asserções; `HeadObject` e a leitura do conteúdo compartilham a permissão `s3:GetObject`, então não exponha esse conteúdo nos logs. As roles são compartilhadas entre sessões deste lab; o prefixo protege contra acesso fora do lab, não implementa isolamento IAM entre stacks do mesmo lab. Os nomes de sessão e o isolamento dos testes mantêm as execuções separadas. Não reutilize essas permissões em conta multi-tenant nem em produção.

O bucket criado pelo bootstrap expira objetos do prefixo de homologação em 14 dias e o ECR privado `iacstack-e2e` expira imagens descartáveis em 14 dias. Eles e as roles-base sobrevivem ao teardown do EKS para a próxima sessão. Para bucket preexistente, revise a retenção separadamente. Apagar registros ou buckets não faz parte do teardown.

**Referências:** [OIDC no GitHub](https://docs.github.com/pt/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws), [claims GitHub em trust policies IAM](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_iam-condition-keys.html), [trust do EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-role.html), [role dos nós gerenciados](https://docs.aws.amazon.com/eks/latest/userguide/create-node-role.html).

## Migrar para a branch fixa de homologação

Enquanto a homologação atual ainda usa `test/alpha3-eks-homologation`, mantenha as duas branches **exatas** na trust. O comando abaixo só gera o documento local, sem chamar a AWS. Use as variáveis da conta de laboratório do exemplo anterior:

```bash
python3 tests/eks/iam/bootstrap.py \
  --account "$AWS_ACCOUNT_ID" --region "$AWS_REGION" --bucket "$EKS_LAB_BUCKET" \
  --actor-id "$AWS_E2E_ACTOR_ID" --github-trust-only \
  --branch test/alpha3-eks-homologation --branch test/release-homologation
```

Quando for hora de aplicar, revise a saída e repita com `--profile "$AWS_PROFILE" --apply`. Esse modo faz apenas a atualização da lista de branches na trust da role existente. Ele verifica a conta e se a role pertence ao lab; não sobrescreve a trust se outras condições divergirem. Não recria a role nem altera policies de permissão, bucket ou EKS. As opções `--branch` são a lista completa, não um acréscimo implícito.

Isso sozinho não libera execuções na nova branch: o Environment `aws-e2e` e a checagem do workflow também precisam permiti-la. Mantenha o disparo manual e não use curingas. Depois de validar a migração e encerrar a rodada antiga, repita o procedimento com **apenas** `--branch test/release-homologation` e retire a branch antiga do Environment.

## Diagnóstico pelo mesmo OIDC do GitHub

A role `iacstack-e2e-github` pode consultar os eventos das stacks do lab,
metadados e políticas das cinco roles predefinidas, além de ler evidências
privadas e state no S3. Não é necessário configurar uma identidade adicional.
O acesso continua limitado ao repositório, branch, environment e usuário
autorizados. Não use essa trust como acesso direto ao console ou à AWS CLI.

O resumo público do Actions lista apenas categorias fixas de falhas conhecidas
do CloudFormation. Os eventos completos, logs brutos e state continuam no S3
privado. Um erro não reconhecido pode exigir análise da evidência privada.
