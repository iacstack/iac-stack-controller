# Sua primeira stack AWS com IaC Stack

Guia de sandbox. A ideia é chegar ao primeiro apply em poucos passos depois que o EKS, o Argo Workflows, o bucket de state e a identidade estiverem prontos. EC2 e armazenamento podem gerar custos. **A instalação Helm não cria recursos AWS nem IAM.** Veja a [separação de responsabilidades](https://iacstack.io/pt-br/docs/architecture/) entre controller, Argo e runner. Enviar o CR inicia o workflow. O Terraform só roda depois da aprovação manual.

## Antes de começar

- Tenha um **cluster Amazon EKS já configurado na sua conta AWS** (Standard ou Auto Mode), acesso ao `kubectl` no cluster e Argo Workflows observando `sandbox`. Use AWS CLI, Helm e `jq` na máquina de onde vai executar os comandos. Se precisar criar bucket ou role, seu perfil AWS deve ter essa permissão; se a equipe de plataforma já provisionou tudo, basta ter acesso aos recursos aprovados e permissão no Kubernetes para instalar e executar o exemplo. O runner precisa alcançar o GitHub, o Terraform Registry, S3 e as APIs AWS usadas pelo provider.
- Escolha uma **subnet existente** no sandbox e uma **AMI da mesma região**, compatível com o tipo da instância (por padrão, `t3.micro`, x86-64). A demo não habilita IP público nem SSH. O módulo cria um grupo sem regras de entrada nem saída para a VM.
- Separe um **bucket S3 existente** ou crie um dedicado ao backend antes de instalar o exemplo. Ative bloqueio de acesso público e versionamento. Use um prefixo exclusivo por lab/cluster: o workflow acrescenta `<namespace>/<stack>/terraform.tfstate`. O bucket não é gerenciado pela stack da EC2.
- A role do runner precisa de leitura do bucket/prefixo e leitura/escrita do state. Também precisa criar, ler e remover o arquivo de lock nativo do S3 (`.tflock`). O lock não fica numa tabela DynamoDB. Se o bucket usar uma chave KMS gerenciada pelo cliente, verifique a política da chave. A mesma role precisa das permissões EC2/volumes/security group/tagging necessárias para o test e a limpeza. Confirme políticas de bucket, organização e conta conforme o ambiente.

### Defina as entradas comuns

Rode no mesmo shell, depois de selecionar o contexto do EKS de teste. Defina estas variáveis **mesmo que já tenha bucket, role e ServiceAccount**:

```bash
CLUSTER=SEU-CLUSTER-EKS-DE-TESTE
REGION=us-east-1
STATE_REGION="$REGION" # Altere se o bucket existente estiver em outra região.
STATE_BUCKET=SEU-BUCKET-EXISTENTE-OU-NOME-UNICO-PARA-CRIAR
STATE_PREFIX=iacstack/aws-simple/SEU-LAB
RUNNER_SA=iacstack-aws-simple # Se for reutilizar uma ServiceAccount, informe o nome dela.
```

## 1. Reutilize ou crie o bucket de state

**Já tem um bucket aprovado?** Anote nome, região e um prefixo exclusivo para o lab. Pule os comandos de criação. A role do runner precisa destas permissões no bucket: `s3:ListBucket` no bucket para o prefixo usado, `s3:GetObject` e `s3:PutObject` no state e `s3:GetObject`, `s3:PutObject` e `s3:DeleteObject` no arquivo `.tflock`. Veja as [permissões do backend S3 no Terraform](https://developer.hashicorp.com/terraform/language/backend/s3#permissions-required).

**Não tem bucket?** Use um nome globalmente único e um perfil AWS autorizado na conta de testes:

```bash
aws s3 mb "s3://$STATE_BUCKET" --region "$STATE_REGION"
aws s3api put-public-access-block --bucket "$STATE_BUCKET" --region "$STATE_REGION" \
  --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-versioning --bucket "$STATE_BUCKET" --region "$STATE_REGION" \
  --versioning-configuration Status=Enabled
```

## 2. Reutilize ou crie a role do runner

Use a role aprovada na sua organização ou, **somente num sandbox descartável**, crie uma separada para a demonstração. O exemplo de política ampla é opcional: `arn:aws:iam::aws:policy/PowerUserAccess` não é um requisito do IaC Stack nem uma recomendação para produção. Prefira uma política limitada ao lab quando disponível. O controller IaC Stack não assume a role.

A trust policy de EKS Pod Identity confia em `pods.eks.amazonaws.com` para `sts:AssumeRole` e `sts:TagSession`; restrinja a role ao cluster, namespace e ServiceAccount autorizados. A AWS documenta [a configuração e os pré-requisitos de Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html). Use um perfil administrativo autorizado para criar a role e conferi-la; não forneça chaves estáticas ao Workflow.

**Já tem uma role compatível?** Defina `ROLE_ARN=arn:aws:iam::SUA-CONTA:role/SUA-ROLE` e pule a criação. Confira se a trust da identidade escolhida permite a ServiceAccount do passo 3. Verifique permissões S3 para o backend do passo 1 e EC2 para criar, consultar e destruir a instância e os recursos do módulo. Uma bucket policy, SCP ou chave KMS pode exigir ajustes mesmo com uma política gerenciada anexada.

**Não tem role?** Exemplo manual para um sandbox EKS na partição AWS comercial, com Pod Identity e tags de sessão ativas. Ele precisa de um operador autorizado a criar/anexar a role. Use uma política específica do lab no lugar de `PowerUserAccess` quando disponível.

```bash
ROLE_NAME=iacstack-aws-simple-sandbox
CLUSTER_ARN="$(aws eks describe-cluster --name "$CLUSTER" --region "$REGION" --query cluster.arn --output text)"
jq -n --arg cluster "$CLUSTER_ARN" --arg service_account "$RUNNER_SA" '{
  Version: "2012-10-17",
  Statement: [{
    Effect: "Allow",
    Principal: {Service: "pods.eks.amazonaws.com"},
    Action: ["sts:AssumeRole", "sts:TagSession"],
    Condition: {StringEquals: {
      "aws:RequestTag/eks-cluster-arn": $cluster,
      "aws:RequestTag/kubernetes-namespace": "sandbox",
      "aws:RequestTag/kubernetes-service-account": $service_account
    }}
  }]
}' > pod-identity-trust.json
ROLE_ARN="$(aws iam create-role --role-name "$ROLE_NAME" \
  --assume-role-policy-document file://pod-identity-trust.json --query Role.Arn --output text)"
aws iam attach-role-policy --role-name "$ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/PowerUserAccess
```

Não substitua a trust de uma role compartilhada. Para outras formas de associação e restrições, consulte [trust de EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-role.html).

## 3. Configure a ServiceAccount do runner

**Já tem uma ServiceAccount com Pod Identity ou IRSA e a role certa?** Reutilize-a. Não execute o bootstrap nem adicione outro mecanismo de identidade.

**Precisa de uma nova?** A identidade AWS do **operador** que cria a associação precisa de `eks:CreatePodIdentityAssociation` e `iam:PassRole` para essa role ([referência da AWS](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html)). A role do **runner** continua só com as permissões para state e Terraform; não precisa dessas permissões administrativas. Selecione o kubecontext do sandbox e rode o bootstrap a partir do checkout desta documentação:

```bash
IACSTACK_RUNNER_SERVICE_ACCOUNT="$RUNNER_SA" \
  bash website/static/examples/aws-simple/connect-eks-identity.sh "$CLUSTER" "$REGION" "$ROLE_ARN"
```

O script confere se o kubecontext corresponde ao cluster informado, cria ou reutiliza a ServiceAccount indicada por `RUNNER_SA` no namespace `sandbox` e associa a role. Não cria nem altera IAM e não substitui uma associação existente que usa outra role. Para fazer manualmente, use a [associação da AWS CLI](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html).

Se o namespace ou a ServiceAccount já existir, reutilize-o. Não duplique a associação. No EKS comum, confirme que o agente de Pod Identity está disponível nos nós do runner; no EKS Auto Mode, [o agente já vem integrado](https://docs.aws.amazon.com/eks/latest/best-practices/autosecure.html). Se sua organização já usa IRSA, reaproveite a ServiceAccount configurada via OIDC e não crie uma segunda associação.

## 4. Confira a identidade, habilite o Workflow e envie o CR

Antes de aplicar o CR, confirme que um Pod com a mesma ServiceAccount assume a role esperada. Este comando usa o [container oficial da AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-docker.html), não cria recursos AWS e remove o Pod ao sair:

```bash
kubectl -n sandbox run "aws-simple-identity-$(date +%s)" --restart=Never -i --rm \
  --image=public.ecr.aws/aws-cli/aws-cli:latest \
  --overrides="$(jq -cn --arg sa "$RUNNER_SA" '{spec:{serviceAccountName:$sa}}')" \
  -- sts get-caller-identity --region "$REGION"
```

Compare a conta e a role no `Arn` retornado com a role do passo 2. Não prossiga se aparecer a role dos nós ou outra identidade. Isso confirma a identidade usada pelo Pod, não substitui a checagem das permissões S3 e EC2.

No checkout que contém este exemplo, salve `aws-simple.values.yaml` e instale a release Helm do **sandbox**. Este PR não está na release pública: use o chart local deste checkout, não o chart OCI antigo.

```bash
cat > aws-simple.values.yaml <<EOF
controller:
  stackNamespace: sandbox
awsSimple:
  enabled: true
  namespace: sandbox
  serviceAccountName: "$RUNNER_SA"
  runnerImage: ghcr.io/iacstack/iacstack-runner-terraform:v0.2.0
  state:
    bucket: "$STATE_BUCKET"
    region: "$STATE_REGION"
    prefix: "$STATE_PREFIX"
EOF

helm upgrade --install iacstack-aws-lab ./charts/iacstack-controller \
  --namespace platform-system --create-namespace \
  --values aws-simple.values.yaml --set-string image.tag=v0.2.0 --wait
```

Use esse comando em um EKS descartável onde outro IaC Stack não observe `sandbox`. Se estiver usando uma instalação já existente, habilite o exemplo nos valores dessa mesma release e confira o escopo; não instale um segundo controller concorrente. O chart registra o alias `aws-simple`, instala um WorkflowTemplate e os recursos Kubernetes auxiliares para publicar o resultado do Workflow. Não modifica o workflow padrão da plataforma, não cria credenciais, não cria a ServiceAccount e não aplica nenhuma stack.

### Envie a intenção

Escolha uma subnet **do sandbox**; não dependa de uma VPC padrão. Se não tiver uma AMI homologada, resolva o ID público x86-64 do Amazon Linux 2023 **uma vez** na região escolhida com o perfil de bootstrap:

```bash
aws ec2 describe-subnets --region "$REGION" \
  --query 'Subnets[].{Subnet:SubnetId,VPC:VpcId,AZ:AvailabilityZone,PublicIP:MapPublicIpOnLaunch}' --output table
AMI_ID="$(aws ssm get-parameter --region "$REGION" \
  --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
  --query Parameter.Value --output text)"
printf '%s\n' "$AMI_ID"
```

Copie [stack.example.yaml](../website/static/examples/aws-simple/stack.example.yaml). Preencha **nome, região, ID da AMI e subnet**, e indique a tag ou o SHA revisado que inclui o módulo de exemplo. Use o ID da AMI, não o parâmetro mutável: uma publicação futura do Amazon Linux não deve trocar a instância sem uma alteração da intenção. O módulo usa `terraform-aws-modules/ec2-instance/aws` com versão fixada. Escolha um nome/prefixo que não conflite com um lab existente.

```bash
kubectl apply -f stack.yaml
kubectl -n sandbox get iacstack aws-simple-demo -w
kubectl -n sandbox get workflows -l iacstack.io/stack-name=aws-simple-demo
```

### Aprove e confira o resultado

A pipeline pausa no passo `approval`. Confira a conta, a região, a subnet, a AMI e o alvo do CR antes de liberar. **Este quickstart aprova a intenção antes de rodar Terraform**, não um plano previamente apresentado. O runner só faz plan/apply após receber `Approve`. Para uma revisão de plano antes do apply, use um workflow governado.

Na UI do Argo, selecione o nó `approval`, informe `Approve` no parâmetro `approval` e retome. Para usar a CLI com uma identidade autorizada:

```bash
WF=COLE-O-NOME-DO-WORKFLOW-DA-STACK
NODE="$(kubectl -n sandbox get workflow "$WF" -o json |
  jq -er '[.status.nodes | to_entries[] |
    select(.value.type == "Suspend" and .value.phase == "Running") | .key] |
    if length == 1 then .[0] else error("expected one pending approval") end')"
argo -n sandbox node set "$WF" --node-field-selector "id=$NODE,phase=Running" \
  --output-parameter approval=Approve --phase Succeeded
```

Use `Reject` para bloquear sem rodar Terraform. Veja o ID da instância no log do Workflow e confirme no console da região escolhida. O Argo executa no namespace do exemplo usando a identidade do runner, não a do IaC Stack. Veja [o contrato de execução](https://iacstack.io/pt-br/docs/reference/execution-contract/) para entender o que o workflow devolve ao controller, ou o [guia de troubleshooting](https://iacstack.io/pt-br/docs/operations/troubleshooting/) se ele não avançar.

## 5. Limpe o lab

O CR de exemplo tem `lifecycle.deletionPolicy: Destroy`. Remova apenas o CR descartável que você criou e confira a intenção de destroy, aprove-a no novo Workflow e aguarde terminar. Confirme na AWS que a instância e os recursos dependentes foram removidos. **Não apague state, role ou associação antes do destroy terminar.** Se criou bucket/role/associação exclusivamente para este lab, remova-os separadamente depois da confirmação, de acordo com a política de retenção. Nunca remova o backend compartilhado por outras stacks.
