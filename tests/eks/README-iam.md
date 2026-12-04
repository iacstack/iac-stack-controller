# Bootstrap da conta AWS de homologação

Faça **uma vez**, com o seu login da conta pessoal de laboratório. Não é necessário criar chave AWS permanente nem guardar credencial AWS no GitHub. O bootstrap chama a AWS CLI no perfil indicado; os workflows só assumem uma role temporária por OIDC. O script confirma a conta antes de qualquer escrita e não sobe o EKS.

## 1. Travar o GitHub

No repositório `iacstack/iac-stack-controller`, proteja a branch `test/alpha3-eks-homologation` contra alterações não revisadas. Em **Settings → Environments**, crie `aws-e2e` com:

- **Required reviewers**: somente seu usuário GitHub. Deixe **Prevent self-review** desmarcado para poder aprovar a própria execução.
- **Deployment branches and tags → Selected branches and tags**: adicione apenas a branch exata `test/alpha3-eks-homologation`, sem tags nem curingas.
- Desabilite bypass das regras de proteção por administradores, quando disponível.

Isso é obrigatório mesmo com a mesma branch na trust policy AWS: o Environment é quem exige a aprovação humana. Use uma nova execução manual, em vez de emprestar seu login ou permitir que alguém repita a sua execução. Se decidir autorizar outra branch futuramente, proteja a branch e adicione o nome exato aqui, no guard do workflow e na chamada de bootstrap com outro `--branch`.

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

## Acesso opcional de diagnóstico, somente leitura

Mantenha a identidade de suporte separada da role OIDC do GitHub. Para gerar a
policy sem chamar a AWS, execute a partir da raiz do repositório:

```bash
python3 tests/eks/iam/bootstrap.py --diagnostics-policy \
  --account "$AWS_ACCOUNT_ID" --region "$AWS_REGION" \
  --bucket "$EKS_LAB_BUCKET" > eks-diagnostics-policy.json
```

Use o JSON como política inline de um permission set dedicado, por exemplo
`IaCStackLabDiagnostics`, no IAM Identity Center. Atribua-o apenas a uma
identidade de suporte que não tenha outros acessos AWS nessa sessão. Escolha
sessão curta e use [login federado na AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html).
Não compartilhe chave, token ou sessão administrativa. O comando acima não
cria a identidade, não atribui o permission set e não muda as roles do lab.

A política permite consultar stacks do lab pelo nome, inspecionar as cinco
roles conhecidas e ler evidências e state privados. Não concede escrita nem
acesso ao workspace ou aos artefatos de revisão. Consulte S3 por chave ou com
um prefixo como `iacstack-eks-e2e/<sessão>/evidence/`, não pela listagem da
raiz do bucket. Nunca copie state ou diagnósticos brutos para o GitHub público.

Após o login, confirme a identidade via `aws sts get-caller-identity`, leia os
eventos de uma stack conhecida, um log e o prefixo de state da sessão, e
confirme que listar o prefixo de workspace é negado. Não teste permissões de escrita fazendo uma escrita
real.
