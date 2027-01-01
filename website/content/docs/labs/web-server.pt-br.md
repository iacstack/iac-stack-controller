---
title: Laboratório de servidor web
linkTitle: Servidor web
description: "Da VPC ao HTML verificado via SSM."
weight: 31
---

Crie uma rede, uma instância gerenciada e uma página. Use o mesmo desenho no [Backstage]({{< relref "/docs/labs/backstage" >}}). O exercício no EKS com 0.8.5 comprovou a sequência com um workflow Ansible próprio que executava ansible-playbook. Os manifestos sanitizados exigem raízes e perfis aprovados pela sua plataforma. O runner genérico do PR #177 não oferece destroy.

## 1. Pré-requisitos de plataforma

- Use sandbox dedicado com EKS, Controller, CRDs e CLI 0.9.1, Argo Workflows 4.1.7, revisão privada com TLS, chaves de estado S3 isoladas com versionamento e lock, artefatos privados e identidades distintas por carga. Confira conta, região, contexto e custos de computação, armazenamento, IPv4 público, NAT se houver e tráfego. Reserve tempo para limpeza.
- O operador fornece AMI aprovada, perfil da instância, agente SSM e conectividade de saída, identidade restrita do runner, plugin do Session Manager, bucket privado de transferência e dependências de transporte e role fixadas. Teste o SSM após criar a EC2. Não é preciso abrir HTTP ou SSH de entrada.
- Reutilize templates Argo aprovados ou instale o pacote revisado e registre aliases no perfil do Controller com aprovação manual, reviewDigest, autorização e claim. Exija coleta de saídas tipadas no Terraform e perfil Ansible qualificado para aplicação e remoção. Os Quickstarts com NGINX e S3 não incluem os perfis deste laboratório.

```bash
set -euo pipefail
NS=web-demo
ARGO_NS=argo-workflows
kubectl config current-context
aws sts get-caller-identity --query Account
kubectl -n "$ARGO_NS" get workflowtemplates
kubectl iacstack workflows list -n "$ARGO_NS" --engine argo
kubectl -n "$NS" get iacstacks
```

Comece com namespace vazio e chaves de estado novas. As raízes Terraform 1.17.2 usaram hashicorp/aws 6.75.0, terraform-aws-modules/vpc/aws 6.9.0, security-group/aws 6.0.0 e ec2-instance/aws 6.4.1 do mesmo mantenedor. Elas acrescentam padrões da plataforma e expõem as saídas abaixo. Execução direta dos módulos upstream não foi testada.

O operador sincroniza manualmente. O exercício não validou Argo CD. Use `web-demo` em todos os manifestos e comandos. Ajuste ARGO_NS ao namespace real dos workflows.

## 2. Salve três intenções

Substitua example.org, o SHA ilustrativo, os caminhos e aliases pelos vínculos aprovados. Mantenha os nomes dos arquivos. Nunca coloque segredos em saídas públicas. VPC publica duas strings e um array. EC2 consome esses valores e publica uma string e um objeto. Ansible recebe ambos. BUILD_ID é metadado informativo.

{{< quickstart-extra "web-vpc.yaml" >}}
```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStack
metadata:
  name: web-vpc
  namespace: web-demo
spec:
  workflowRef:
    name: web-vpc
  sourceRef:
    repository: https://example.org/platform/modules.git
    path: roots/vpc
    version: '1111111111111111111111111111111111111111'
  reconciliation:
    mode: Continuous
  lifecycle:
    deletionPolicy: Retain
  inputs:
    cidr: 10.42.0.0/16
  outputs:
  - vpc_id
  - subnet_id
  - security_group_ids
```
{{< /quickstart-extra >}}

{{< quickstart-extra "web-ec2.yaml" >}}
```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStack
metadata:
  name: web-ec2
  namespace: web-demo
spec:
  workflowRef:
    name: web-ec2
  sourceRef:
    repository: https://example.org/platform/modules.git
    path: roots/ec2
    version: '1111111111111111111111111111111111111111'
  reconciliation:
    mode: Continuous
  lifecycle:
    deletionPolicy: Retain
  inputs:
    instance_type: t3.micro
  dependsOn:
  - name: web-vpc
  inputRefs:
    vpc_id:
      stack: web-vpc
      output: vpc_id
    subnet_id:
      stack: web-vpc
      output: subnet_id
    security_group_ids:
      stack: web-vpc
      output: security_group_ids
  outputs:
  - instance_id
  - host_vars
```
{{< /quickstart-extra >}}

{{< quickstart-extra "web-nginx.yaml" >}}
```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStack
metadata:
  name: web-nginx
  namespace: web-demo
spec:
  workflowRef:
    name: web-nginx
  sourceRef:
    repository: https://example.org/platform/modules.git
    path: roots/nginx
    version: '1111111111111111111111111111111111111111'
  reconciliation:
    mode: Continuous
  lifecycle:
    deletionPolicy: Retain
  inputs:
    listen_port: 80
  dependsOn:
  - name: web-ec2
  inputRefs:
    instance_id:
      stack: web-ec2
      output: instance_id
    host_vars:
      stack: web-ec2
      output: host_vars
  executionData:
  - BUILD_ID
```
{{< /quickstart-extra >}}

## 3. Sincronize e revise cada mudança

```bash
kubectl apply --dry-run=server --validate=strict -n "$NS" -f web-vpc.yaml -f web-ec2.yaml -f web-nginx.yaml
kubectl apply -n "$NS" -f web-vpc.yaml -f web-ec2.yaml -f web-nginx.yaml
kubectl -n "$NS" get iacstacks
STACK=web-vpc
```

Continuous inicia a cadeia. DependencyBlocked é esperado até o produtor ficar pronto com saídas Fresh. Com a [conexão privada do revisor]({{< relref "/docs/eks-labs/s3" >}}#review), repita o ciclo por tentativa Pending. Primeiro revise CIDR, sub-rede e saída. Para web-ec2 confira IDs publicados, uma instância, AMI aprovada, disco criptografado e perfil SSM. Para web-nginx confira a instância e a revisão da página.

```bash
kubectl get iacstack "$STACK" -n "$NS"
PLAN_ID=$(kubectl -n "$NS" get iacstack "$STACK" -o json |
  jq -er '.status.execution | select(.approvalState=="Pending" and .workflowUID==.approval.workflowUID) | .approval.planID | select(length>0)')
kubectl iacstack plan "$STACK" -n "$NS"
```

Só após revisar o artefato inteiro desse ID, confirme que a tentativa continua atual e aprove uma vez. Caso contrário, pare.

```bash
test "$PLAN_ID" = "$(kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.status.execution.approval.planID}')"
kubectl iacstack approve "$STACK" -n "$NS" --plan-id "$PLAN_ID"
```

```bash
kubectl iacstack steps "$STACK" -n "$NS" --verbose
kubectl -n "$NS" get iacstack "$STACK" -o json | jq '.status | {execution: .execution.reason, outputPublication, outputs}'
```

Exija Verified e execução confirmada para aquele workflow antes de seguir. Defina STACK=web-ec2 e repita. Antes de aprovar STACK=web-nginx, verifique se o SSM mostra Online.

```bash
INSTANCE=$(kubectl -n "$NS" get iacstack web-ec2 -o json | jq -er 'select(.status.outputPublication.state=="Fresh") | .status.outputs.instance_id')
aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$INSTANCE" --query 'InstanceInformationList[].PingStatus'
```

## 4. Verifique a página

Abra um túnel em um terminal. Em outro, compare o corpo com expected.html renderizado do playbook aprovado para a stack. Confira também título e cabeçalho.

```bash
aws ssm start-session --target "$INSTANCE" --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["80"],"localPortNumber":["18080"]}'
```

```bash
test -s expected.html
curl -fsS -o actual.html -w '%{http_code}\n' http://127.0.0.1:18080/
cmp expected.html actual.html
```

Salve a referência renderizada de forma independente antes da primeira comparação. Mantenha o mesmo arquivo nas sequências 1 e 2. Nunca use a resposta alterada como referência.

## 5. Repita e corrija uma alteração controlada

O operador prepara um IaCStackReconcileRequest chamado web-nginx com o stackUID atual e sequência 0. Num registro novo e ocioso, confira UID e sequência e incremente uma vez. Repita a revisão e confira changed=0, failed=0 e HTML idêntico.

```bash
kubectl -n "$NS" get iacstack web-nginx -o jsonpath='{.metadata.uid}'
kubectl -n "$NS" get iacstackreconcilerequest web-nginx -o yaml
kubectl -n "$NS" patch iacstackreconcilerequest web-nginx --type=json \
  -p='[{"op":"test","path":"/spec/sequence","value":0},{"op":"replace","path":"/spec/sequence","value":1}]'
```

Opcional e só no sandbox. O operador autorizado altera apenas o cabeçalho via SSM. Repita curl e cmp. HTTP ainda pode retornar 200 enquanto cmp falha. Teste essa diferença no segundo terminal e volte ao terminal do operador. Concluída a sequência 1, solicite correção explícita. Não houve detecção automática do HTML.

```bash
kubectl -n "$NS" patch iacstackreconcilerequest web-nginx --type=json \
  -p='[{"op":"test","path":"/spec/sequence","value":1},{"op":"replace","path":"/spec/sequence","value":2}]'
```

Aprove a nova tentativa separadamente. Confira o recap e a igualdade do conteúdo novamente. Se houver dúvida sobre a entrega, consulte a sequência existente antes de agir.

## 6. Remova na ordem inversa

Feche o túnel e coordene o GitOps para evitar reaplicação. Retain preserva recursos na exclusão. Mantenha as dependências. Execute primeiro para web-nginx, depois troque STACK para web-ec2 e por último web-vpc. Pare se qualquer resultado ficar incerto.

```bash
STACK=web-nginx
kubectl -n "$NS" patch iacstack "$STACK" --type=merge -p '{"spec":{"lifecycle":{"destroy":true}}}' -o json |
  jq -er '[.metadata.uid,.metadata.generation] | @tsv' > "$STACK.destroy.tsv"
kubectl -n "$NS" get iacstack "$STACK" -o json | jq '.status.execution | {intent: .intent.operation,workflowUID,approvalState}'
```

Aguarde destroy e Pending. Repita a etapa 3 apenas para esse Plan ID. Confira a remoção e o workflow correspondente antes de avançar.

Em outro terminal retome `NS=web-demo`, o nome exato da stack e o mesmo cluster. Transfira apenas UID e geração pelo recibo `.destroy.tsv` correspondente em canal confiável.

```bash
read -r UID_EXPECTED GENERATION < "$STACK.destroy.tsv"
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=12m
kubectl -n "$NS" get iacstack "$STACK" -o json |
  jq -e --arg u "$UID_EXPECTED" --argjson g "$GENERATION" '
    .metadata.uid==$u and .metadata.generation==$g and .status.observedGeneration==$g and
    (.status.execution | .result=="Destroyed" and .reason=="Verified" and .closure=="Confirmed")'
```

Após as três confirmações, confira instância encerrada, rede removida, estado sem recursos gerenciados e ausência de locks. Remova só estes objetos do lab. Preserve evidências. O operador confere discos residuais, objetos de transferência, buckets versionados e custos ativos.

```bash
kubectl -n "$NS" delete iacstackreconcilerequest web-nginx
kubectl -n "$NS" delete iacstack web-nginx
kubectl -n "$NS" delete iacstack web-ec2
kubectl -n "$NS" delete iacstack web-vpc
```
[EKS]({{< relref "/docs/eks-labs/s3" >}}) · [Ansible]({{< relref "/docs/reference/ansible-argo" >}}) · [Laboratório de servidor web]({{< relref "/docs/labs/web-server" >}}) · [Backstage]({{< relref "/docs/labs/backstage" >}})
