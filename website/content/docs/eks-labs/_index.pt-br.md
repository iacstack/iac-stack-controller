---
title: Laboratório anterior no EKS com PVC
linkTitle: Laboratórios no EKS
description: Revise o plano no terminal e aprove a criação de um Security Group no EKS Auto Mode.
weight: 12
toc_hide: true
hide_summary: true
---

Este é um laboratório anterior, mantido para referência e links dos exercícios legados. O único Quickstart recomendado para EKS usa S3. Siga o [Quickstart EKS]({{< relref "/docs/eks-labs/s3" >}}).

Crie um Security Group em um EKS Auto Mode de sandbox, revise o plano do Terraform no terminal, aprove, confira o resultado no EC2 e remova o grupo. Use uma única sessão Bash e um diretório privado novo. Execute um bloco por vez. Pare em caso de erro.

> **v0.9.1** Use os arquivos da mesma versão. Confirme a homologação no EKS antes de executar o laboratório. A política EC2 ainda precisa de teste real. Há custos na AWS. Use um cluster dedicado e uma conta descartável, sem outras cargas ou dados. Mantenha identificadores e logs em privado.

## 1. Confira os acessos {#setup}

Use Linux ou WSL x86-64 com Bash, kubectl, AWS CLI v2, Helm 3+, curl, sed, unzip e sha256sum. Selecione antes o kubeconfig e as credenciais AWS do sandbox. É preciso ter capacidade Linux amd64, EKS Pod Identity, EBS criptografado e acesso a GitHub, GHCR, Terraform Registry e AWS. O operador instala recursos no cluster, cria e delega uma role IAM temporária e gerencia associações de Pod Identity.

```bash
set -eo pipefail
umask 077
kubectl config current-context
kubectl get nodes
helm version --short
aws --version
export AWS_PAGER=""
aws sts get-caller-identity
```

Compare contexto, nós, conta e ARN do operador com os do sandbox. A variável vazia mantém a saída da AWS CLI neste terminal, sem abrir o paginador.

## 2. Instale o plugin pré-compilado {#plugin}

O plugin adiciona `kubectl iacstack` à sua máquina e usa o acesso atual ao Kubernetes. Dispensa Go, clone e CLI do Argo. Salve `kubectl-iacstack-v0.9.1-linux-amd64.zip` e `kubectl-iacstack-SHA256SUMS` de [GitHub Releases](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.1) neste diretório. Pare se algum arquivo estiver ausente.

```bash
set -eo pipefail
umask 077
VERSION=v0.9.1
ASSET="kubectl-iacstack-$VERSION-linux-amd64.zip"
sha256sum "$ASSET"
grep -Fx "$(sha256sum "$ASSET")" kubectl-iacstack-SHA256SUMS
```

As duas somas devem coincidir com a release. Extraia em um diretório novo e coloque-o no início do PATH deste terminal.

```bash
BIN="$HOME/.local/opt/kubectl-iacstack/$VERSION"
test ! -e "$BIN"
mkdir -p "$BIN"
unzip -q "$ASSET" -d "$BIN"
chmod +x "$BIN/kubectl-iacstack"
export PATH="$BIN:$PATH"
kubectl plugin list
kubectl iacstack version
test "$(kubectl iacstack version)" = "kubectl-iacstack $VERSION"
```

Espere um único `kubectl-iacstack` e a versão `v0.9.1`. Resolva duplicações antes de continuar.

## 3. Confira cluster, conta e VPC {#identity}

Informe a região e o nome do cluster de sandbox. Estes comandos consultam os dados do cluster. Espere `ACTIVE` e a região escolhida.

```bash
read -rp 'AWS region: ' AWS_REGION
read -rp 'EKS cluster: ' EKS_CLUSTER
export AWS_REGION EKS_CLUSTER
[[ "$AWS_REGION" =~ ^[a-z0-9-]+$ && "$EKS_CLUSTER" =~ ^[[:alnum:]][[:alnum:]_-]{0,99}$ ]]
aws eks describe-cluster --name "$EKS_CLUSTER" --query 'cluster.[arn,status,endpoint,resourcesVpcConfig.vpcId]'
```

Compare o ARN do EKS e o endpoint da API com o kubeconfig ativo. O lab pressupõe uma VPC da mesma conta. Pare se qualquer comparação falhar.

```bash
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ARN="arn:aws:eks:$AWS_REGION:$AWS_ACCOUNT_ID:cluster/$EKS_CLUSTER"
ENDPOINT=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.endpoint --output text)
LAB_VPC_ID=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.resourcesVpcConfig.vpcId --output text)
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')" = "$ARN"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
test "$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.status --output text)" = ACTIVE
[[ "$LAB_VPC_ID" =~ ^vpc-[0-9a-f]+$ ]]
test "$(aws ec2 describe-vpcs --vpc-ids "$LAB_VPC_ID" --query 'Vpcs[0].OwnerId' --output text)" = "$AWS_ACCOUNT_ID"
printf '%s %s %s\n' "$AWS_ACCOUNT_ID" "$AWS_REGION" "$LAB_VPC_ID"
```

O controller e a stack usam `platform-system`. O Argo e os pods do runner usam `argo-workflows`. Exija que os dois namespaces estejam livres e que não exista um grupo com o nome do lab. Nunca reaproveite um lab existente.

```bash
STACK=manual-approval-security-group
STACK_TEMPLATE=iacstack-manual-aws-sg
SA=iacstack-aws-sg
IN_USE=$(kubectl get namespace platform-system argo-workflows --ignore-not-found -o name)
test -z "$IN_USE"
MATCHES=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)' --output text)
test "$MATCHES" = 0
```

## 4. Confira o armazenamento persistente {#storage}

O state exige um PVC dedicado de 1 Gi. Cada workflow usa também um volume temporário de 1 Gi para o plano privado. Confira se há uma única StorageClass padrão EBS criptografada com `ebs.csi.eks.amazonaws.com` e `WaitForFirstConsumer`. Confira a política de retenção do volume. Se faltar, peça ao responsável que [configure o EBS para Auto Mode](https://docs.aws.amazon.com/eks/latest/userguide/create-storage-class.html) antes de prosseguir.

```bash
kubectl get storageclass
kubectl get storageclass -o custom-columns=NAME:.metadata.name,ENCRYPTED:.parameters.encrypted,RECLAIM:.reclaimPolicy
```

## 5. Instale o Argo Workflows {#argo}

O Argo executa as etapas do Terraform. A revisão usa o Kubernetes, então o servidor web do Argo fica desativado. Espere `deployed` no Helm.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  --namespace argo-workflows --create-namespace \
  --set server.enabled=false --wait --timeout 5m
```

## 6. Crie a identidade do runner {#runner}

A ServiceAccount pode registrar os resultados das etapas. Só operadores confiáveis devem iniciar pods com essa identidade ou montar o volume de state. Confira cada arquivo baixado antes de aplicá-lo. Use `REF=be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c` e pare se algum arquivo faltar ou divergir da cópia revisada. O runner baixa o código da infraestrutura em um commit imutável.

[quickstart-runner.yaml](https://github.com/iacstack/iac-stack-controller/blob/be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c/website/static/examples/eks-lab/quickstart-runner.yaml)

{{< lab-file "eks-lab/quickstart-runner.yaml" >}}

```bash
REF=be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c
LAB="https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/eks-lab"
curl -fsSL "$LAB/quickstart-runner.yaml" -o runner.yaml
cat runner.yaml
```

Aplique a cópia revisada. Espere `iacstack-aws-sg` no namespace do Argo.

```bash
kubectl apply -f runner.yaml
kubectl -n argo-workflows get serviceaccount "$SA"
```

## 7. Revise a confiança e crie a role IAM {#trust}

A política de confiança restringe o uso da role ao cluster, namespace e conta de serviço esperados com [tags de sessão do EKS](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-abac.html). Confira esses valores no JSON gerado.

[quickstart-trust.json](https://github.com/iacstack/iac-stack-controller/blob/be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c/website/static/examples/eks-lab/quickstart-trust.json)

{{< lab-file "eks-lab/quickstart-trust.json" >}}

```bash
curl -fsSL "$LAB/quickstart-trust.json" -o trust-template.json
sed -e "s|LAB_CLUSTER_ARN|$ARN|" -e "s/LAB_CLUSTER_NAME/$EKS_CLUSTER/" \
  -e "s/LAB_SERVICE_ACCOUNT/$SA/" trust-template.json > trust.json
cat trust.json
```

Crie uma role nova. Pare em caso de colisão de nome. Nunca reutilize ou apague uma role preexistente. Guarde em privado o ARN retornado.

```bash
ROLE_NAME=iacstack-quickstart-role
ROLE_ARN=$(aws iam create-role --region "$AWS_REGION" --role-name "$ROLE_NAME" \
  --assume-role-policy-document file://trust.json --query Role.Arn --output text)
printf '%s\n' "$ROLE_ARN"
[[ "$ROLE_ARN" == "arn:aws:iam::${AWS_ACCOUNT_ID}:role/$ROLE_NAME" ]] || exit 1
```

## 8. Conceda acesso ao EC2 {#policy}

Revise região, conta, VPC, ações e condições de tags. Preserve `Project=iacstack-lab` e `Purpose=aws-sg-validation` até a destruição. Pare diante de permissões imprevistas ou de `AccessDenied`. Confira a ação e as condições da negativa antes de mudar a política.

[quickstart-ec2.json](https://github.com/iacstack/iac-stack-controller/blob/be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c/website/static/examples/eks-lab/quickstart-ec2.json)

{{< lab-file "eks-lab/quickstart-ec2.json" >}}

```bash
curl -fsSL "$LAB/quickstart-ec2.json" -o ec2-template.json
sed -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" ec2-template.json > ec2.json
cat ec2.json
```

Anexe somente esta política inline à role recém-criada. Compare o documento retornado com `ec2.json`.

```bash
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --policy-document file://ec2.json
aws iam get-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --query PolicyDocument
```

## 9. Associe o EKS Pod Identity {#pod-identity}

O EKS entregará credenciais temporárias ao runner. Guarde o ID da associação para a limpeza.

```bash
ASSOC_ID=$(aws eks create-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --namespace argo-workflows --service-account "$SA" \
  --role-arn "$ROLE_ARN" --query association.associationId --output text)
printf '%s %s\n' "$ROLE_ARN" "$ASSOC_ID"
```

Confira `argo-workflows`, `iacstack-aws-sg`, o ARN da nova role e `disableSessionTags=false`. Pare se houver divergência.

```bash
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID" \
  --query 'association.[namespace,serviceAccount,roleArn,disableSessionTags]'
```

## 10. Instale o IaC Stack Controller {#controller}

O chart instala o controller e as CRDs. O perfil nativo resolve o nome exato do template do Argo no namespace configurado com o runner autorizado. Confira os valores primeiro.

[quickstart-native.yaml](https://github.com/iacstack/iac-stack-controller/blob/be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c/website/static/examples/eks-lab/quickstart-native.yaml)

{{< lab-file "eks-lab/quickstart-native.yaml" >}}

```bash
curl -fsSL "$LAB/quickstart-native.yaml" -o native.yaml
cat native.yaml
```

Instale a versão correspondente do chart. Espere `deployed` e um pod do controller pronto.

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace -f native.yaml --wait --timeout 5m
kubectl -n platform-system get pods
```

## 11. Conceda a permissão de claim técnico {#claim}

O runner precisa ler a stack indicada e criar pedidos de claim. Essas permissões não autorizam aprovação de plano nem edição do status da stack. Confira a Role e a RoleBinding.

[quickstart-claim.yaml](https://github.com/iacstack/iac-stack-controller/blob/be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c/website/static/examples/eks-lab/quickstart-claim.yaml)

{{< lab-file "eks-lab/quickstart-claim.yaml" >}}

```bash
curl -fsSL "$LAB/quickstart-claim.yaml" -o claim.yaml
cat claim.yaml
```

Aplique a role. Confira se o vínculo aponta para a ServiceAccount do runner.

```bash
kubectl apply -f claim.yaml
kubectl -n platform-system get rolebinding iacstack-sg-claim -o jsonpath='{.subjects}{"\n"}'
```

## 12. Registre o WorkflowTemplate e o PVC de state {#workflow}

O template valida a origem, salva o plano, publica a revisão em texto e aguarda aprovação gerenciada. Antes do apply, confere o plano salvo e obtém o claim técnico. O PVC de state sobrevive a cada execução. Quem tem leitura de Workflow pode ver a revisão.

[quickstart-pvc.yaml](https://github.com/iacstack/iac-stack-controller/blob/be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c/website/static/examples/v0.9.1/eks-lab/quickstart-pvc.yaml)

{{< lab-file "v0.9.1/eks-lab/quickstart-pvc.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/v0.9.1/eks-lab/quickstart-pvc.yaml -o quickstart-pvc.yaml
sed -e "s/LAB_ACCOUNT_ID/\"$AWS_ACCOUNT_ID\"/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" quickstart-pvc.yaml > workflow.yaml
kubectl apply --dry-run=server -f workflow.yaml
cat workflow.yaml
```

Confira a versão do runner, o commit, a VPC, a região e o número da conta entre aspas. Aplique somente a cópia revisada. O PVC pode ficar `Pending` até o primeiro pod iniciar.

```bash
kubectl apply -f workflow.yaml
kubectl -n argo-workflows get workflowtemplate "$STACK_TEMPLATE"
kubectl -n argo-workflows get pvc iacstack-manual-sg-state
```

## 13. Confira as permissões de revisão {#reviewer}

Use a identidade de revisão no mesmo cluster. Exija `yes` em cada comando. Retome a identidade de operador antes de enviar a stack.

```bash
kubectl auth can-i get iacstacks.iacstack.io -n platform-system
kubectl auth can-i watch iacstacks.iacstack.io -n platform-system
kubectl auth can-i list iacstacks.iacstack.io -n platform-system
kubectl auth can-i create iacstackapprovals.iacstack.io -n platform-system
kubectl auth can-i get workflows.argoproj.io -n argo-workflows
kubectl auth can-i list pods -n argo-workflows
kubectl auth can-i get pods -n argo-workflows
kubectl auth can-i get pods --subresource=log -n argo-workflows
```

## 14. Declare a infraestrutura {#stack}

Esta é a IaCStack completa. `sourceRef` fixa o módulo raiz do Terraform e o commit. `workflowRef.name` seleciona o template instalado. `inputs.vpc_id` recebe sua VPC. `Retain` mantém o grupo se alguém apagar apenas a stack.

[quickstart-pvc-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/be29938a7e8e345ef6ac411cc7cc97bcc11fdf0c/website/static/examples/v0.9.1/eks-lab/quickstart-pvc-stack.yaml)

{{< lab-file "v0.9.1/eks-lab/quickstart-pvc-stack.yaml" "open" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/v0.9.1/eks-lab/quickstart-pvc-stack.yaml -o stack-template.yaml
sed "s/LAB_VPC_ID/$LAB_VPC_ID/" stack-template.yaml > stack.yaml
kubectl create --dry-run=server -f stack.yaml
cat stack.yaml
```

Confira a VPC, a revisão e o template. Envie uma vez. Espere `Pending`. Se o prazo acabar, investigue o status e os logs antes de qualquer outra ação.

```bash
kubectl create -f stack.yaml
STACK_UID=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.metadata.uid}')
test -n "$STACK_UID"
kubectl -n platform-system wait iacstack/"$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
```

Espere a stack em espera por aprovação. Confira as etapas e o log do plano sem expor a saída.

```bash
kubectl get iacstack -n platform-system
kubectl get iacstack "$STACK" -n platform-system
kubectl iacstack steps "$STACK" -n platform-system
kubectl iacstack logs "$STACK" -n platform-system --step plan
```

## 15. Revise o plano exato {#review}

A associação mostra a configuração pretendida. Antes do apply, confira com o responsável pelo sandbox a identidade efetiva dos pods de plano e a ausência de fallback para a role do nó. Verifique também o principal das chamadas de apply nos registros de auditoria autorizados. A mesma conta AWS pode conter várias roles. Se não for possível confirmar a identidade, pare. Este perfil PVC dispensa acesso do runner ao S3.

Como revisor, capture o UID do workflow e o ID do plano. O plugin confere o digest da revisão via Kubernetes. Pare se a prévia estiver ausente, alterada ou ilegível.

```bash
WORKFLOW_UID=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan "$STACK" -n platform-system
```

Para a criação, espere `1 to add, 0 to change, 0 to destroy`, apenas `iacstack-lab-manual-sg` e as regras e tags esperadas. Compare os identificadores de rede ocultados com os dados da preparação. Para recusar, [rejeite o plano]({{< relref "/docs/eks-labs/manual-reject" >}}).

## 16. Aprove pelo ID do plano {#decision}

Aprove só se o plano estiver correto. Confira novamente os dois IDs antes de criar a `IaCStackApproval` em até uma hora. Se um ID mudar, refaça a revisão. Nunca aprove um plano já rejeitado.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve "$STACK" -n platform-system --plan-id "$PLAN_ID"
```

## 17. Confira no Kubernetes e no EC2 {#verified}

Volte à identidade do operador. Exija execução bem-sucedida com `Verified` e encerramento confirmado. Se o apply falhar ou o resultado for incerto, preserve o PVC e investigue a execução atual.

```bash
kubectl -n platform-system wait iacstack/"$STACK" --for=condition=Ready --timeout=10m
kubectl get iacstack "$STACK" -n platform-system
test "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.reason}:{.status.execution.closure}')" = Verified:Confirmed
```

Localize o grupo por VPC e nome. Guarde o único ID de grupo e confira tags e regras. Pare se algo divergir.

```bash
SG_ID=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].GroupId' --output text)
[[ "$SG_ID" =~ ^sg-[0-9a-f]+$ ]]
aws ec2 describe-security-groups --group-ids "$SG_ID" \
  --query 'SecurityGroups[].[GroupId,GroupName,VpcId,Tags,IpPermissions,IpPermissionsEgress]'
```

## 18. Solicite o plano de destruição {#cleanup}

Mantenha o state e a associação IAM até a AWS confirmar a remoção. Retome o terminal e o operador originais. Confira conta, endpoint, UID da stack e ID do grupo com seus registros. Pare se houver divergência, execução ativa ou resultado incerto.

```bash
set -eo pipefail
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
kubectl get iacstack "$STACK" -n platform-system
kubectl -n argo-workflows get pvc
test "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.closure}')" = Confirmed
test "$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].GroupId' --output text)" = "$SG_ID"
```

Solicite um plano novo para remover somente este grupo. Aguarde outra decisão `Pending`.

```bash
unset WORKFLOW_UID PLAN_ID
kubectl patch iacstack "$STACK" -n platform-system --type merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
kubectl -n platform-system wait iacstack/"$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
```

Como revisor, capture os novos IDs. Espere `0 to add, 0 to change, 1 to destroy` e apenas o grupo original do lab.

```bash
WORKFLOW_UID=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan "$STACK" -n platform-system
```

Aprove a remoção somente se todos os detalhes coincidirem. Em caso de rejeição, o grupo permanece. Pare e preserve o state.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve "$STACK" -n platform-system --plan-id "$PLAN_ID"
```

## 19. Confirme a destruição e remova o state {#verify-destroy}

Retome o operador original. Exija `Destroyed:Verified:Confirmed` e zero grupos. Registre o PV e sua política de retenção. Se alguma verificação falhar, preserve o armazenamento.

```bash
kubectl -n platform-system wait iacstack/"$STACK" --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=10m
RESULT=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.result}:{.status.execution.reason}:{.status.execution.closure}')
test "$RESULT" = Destroyed:Verified:Confirmed
test "$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)' --output text)" = 0
PV=$(kubectl -n argo-workflows get pvc iacstack-manual-sg-state -o jsonpath='{.spec.volumeName}')
test -n "$PV"
kubectl get pv "$PV"
```

Guarde antes as evidências necessárias. Estes comandos removem permanentemente a stack, os workflows encerrados e o PVC de state. Um PV retido pode deixar um volume EBS com cobrança.

```bash
test "$RESULT" = Destroyed:Verified:Confirmed
test "$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test -n "$STACK_UID"
kubectl delete -f stack.yaml
kubectl -n argo-workflows delete workflows.argoproj.io -l "iacstack.io/stack-uid=$STACK_UID" --cascade=foreground
kubectl -n argo-workflows delete pvc iacstack-manual-sg-state --timeout=2m
kubectl get pv "$PV" --ignore-not-found
```

## 20. Revogue as permissões do lab {#revoke}

Confira a role e a associação com o ARN registrado. Remova apenas o template selecionado, o manifesto de claim revisado, a associação e o runner.

```bash
test "$(aws iam get-role --role-name "$ROLE_NAME" --query Role.Arn --output text)" = "$ROLE_ARN"
test "$(aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --association-id "$ASSOC_ID" --query association.roleArn --output text)" = "$ROLE_ARN"
kubectl -n argo-workflows delete workflowtemplate "$STACK_TEMPLATE"
kubectl delete -f claim.yaml
aws eks delete-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID"
kubectl delete -f runner.yaml
```

Remova a política inline. Confirme a lista vazia antes de apagar a role temporária. Confira que o ID da associação desapareceu.

```bash
aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2
aws iam list-role-policies --role-name "$ROLE_NAME" --query PolicyNames
```

```bash
aws iam delete-role --role-name "$ROLE_NAME"
aws eks list-pod-identity-associations --cluster-name "$EKS_CLUSTER" --query 'associations[].associationId'
```

## 21. Remova as releases do lab {#uninstall}

```bash
helm uninstall iacstack-controller -n platform-system
helm uninstall argo-workflows -n argo-workflows
kubectl -n argo-workflows get pvc
```

O cluster original, os namespaces e as CRDs permanecem. Confira no EBS se há volumes retidos, inclusive de execuções com falha. Não apague namespaces para contornar verificações de armazenamento. Se a preparação parou antes do fim, remova apenas os recursos registrados.

## Outros caminhos {#how-to-read-the-lab-files}

[Diagnóstico]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}) · [Aplicação direta]({{< relref "/docs/eks-labs/direct-apply" >}}) · [OPA]({{< relref "/docs/eks-labs/opa-governance" >}}) · [Backend e artefatos em S3 privado]({{< relref "/docs/eks-labs/s3" >}})
