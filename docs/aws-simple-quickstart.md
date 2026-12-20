# Sua primeira stack AWS com IaC Stack

Guia de sandbox. A ideia é chegar ao primeiro apply em poucos passos depois que o EKS, o Argo Workflows, o bucket de state e a identidade estiverem prontos. EC2 e armazenamento podem gerar custos. **A instalação Helm não cria recursos AWS nem IAM.** O apply começa somente quando você enviar o CR de exemplo.

## 1. Prepare o ambiente

- Use um EKS e um Argo Workflows que observe o namespace escolhido (por exemplo, `sandbox`). O runner precisa alcançar o GitHub, o Terraform Registry, S3 e as APIs AWS usadas pelo provider.
- Escolha uma **subnet existente** no sandbox e uma **AMI da mesma região**, compatível com o tipo da instância (por padrão, `t3.micro`, x86-64). A demo não habilita IP público nem SSH. O módulo cria um grupo sem regras de entrada nem saída para a VM.
- Separe um **bucket S3 existente** ou crie um dedicado ao backend antes de instalar o exemplo. Ative bloqueio de acesso público e versionamento. Use um prefixo exclusivo por lab/cluster: o workflow acrescenta `<namespace>/<stack>/terraform.tfstate`. O bucket não é gerenciado pela stack da EC2.
- A role do runner precisa de leitura do bucket/prefixo e leitura/escrita do state. Também precisa criar, ler e remover o arquivo de lock nativo do S3 (`.tflock`). O lock não fica numa tabela DynamoDB. Se o bucket usar uma chave KMS gerenciada pelo cliente, verifique a política da chave. A mesma role precisa das permissões EC2/volumes/security group/tagging necessárias para o test e a limpeza. Confirme políticas de bucket, organização e conta conforme o ambiente.

### Role e ServiceAccount

Use a role aprovada na sua organização ou, **somente num sandbox descartável**, crie uma separada para a demonstração. O exemplo de política ampla é opcional: `arn:aws:iam::aws:policy/PowerUserAccess` não é um requisito do IaC Stack nem uma recomendação para produção. Prefira uma política limitada ao lab quando disponível. O controller IaC Stack não assume a role.

A trust policy de EKS Pod Identity confia em `pods.eks.amazonaws.com` para `sts:AssumeRole` e `sts:TagSession`; restrinja a role ao cluster, namespace e ServiceAccount autorizados. A AWS documenta [a configuração e os pré-requisitos de Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html). Use um perfil administrativo autorizado para criar a role e conferi-la; não forneça chaves estáticas ao Workflow.

Com uma role já existente, selecione o contexto Kubernetes do sandbox e rode o bootstrap a partir do checkout desta documentação:

```bash
bash website/static/examples/aws-simple/connect-eks-identity.sh "$CLUSTER" "$REGION" "$ROLE_ARN"
```

O script confere se o kubecontext corresponde ao cluster informado, cria ou reutiliza `sandbox/iacstack-aws-simple` e associa a role. Não cria nem altera IAM e não substitui uma associação existente que usa outra role. Para fazer manualmente, use a [associação da AWS CLI](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html).

Se o namespace ou a ServiceAccount já existir, reutilize-o. Não duplique a associação. No EKS comum, confirme que o agente de Pod Identity está disponível nos nós do runner; no EKS Auto Mode, [o agente já vem integrado](https://docs.aws.amazon.com/eks/latest/best-practices/autosecure.html). Se sua organização já usa IRSA, reaproveite a ServiceAccount configurada via OIDC e não crie uma segunda associação. Em qualquer caso, valide a identidade no runner com uma checagem autenticada, por exemplo `aws sts get-caller-identity` em um pod de teste com a mesma ServiceAccount e AWS CLI.

## 2. Habilite o Workflow de exemplo

Adicione aos valores do seu chart. As imagens e o módulo precisam referenciar a versão homologada da demo. Em uma instalação com escopo restrito, o namespace configurado de stacks deve observar `sandbox`; em escopo cluster use os valores de watch da sua instalação.

```yaml
awsSimple:
  enabled: true
  namespace: sandbox
  serviceAccountName: iacstack-aws-simple
  state:
    bucket: SEU-BUCKET-DE-STATE
    region: us-east-1
    prefix: iacstack/aws-simple/SEU-LAB
```

Instale ou atualize o Helm com esses valores. O chart registra o alias `aws-simple`, instala um WorkflowTemplate e os recursos Kubernetes auxiliares para publicar o resultado do Workflow. Não modifica o workflow padrão da plataforma, não cria credenciais, não cria a ServiceAccount e não aplica nenhuma stack.

## 3. Crie a intenção e confira a instância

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

O apply do alias é direto e explícito, voltado a sandbox. Veja o ID da instância no log do Workflow e confirme no console da região escolhida. O Argo executa no namespace do exemplo usando a identidade do runner, não a do IaC Stack.

## 4. Limpe o lab

O CR de exemplo tem `lifecycle.deletionPolicy: Destroy`. Remova apenas o CR descartável que você criou e aguarde o Workflow de destroy terminar. Confirme na AWS que a instância e os recursos dependentes foram removidos. **Não apague state, role ou associação antes do destroy terminar.** Se criou bucket/role/associação exclusivamente para este lab, remova-os separadamente depois da confirmação, de acordo com a política de retenção. Nunca remova o backend compartilhado por outras stacks.
