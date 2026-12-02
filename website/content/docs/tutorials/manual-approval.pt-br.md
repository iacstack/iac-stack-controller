---
title: Workflow de aprovação manual
weight: 20
---

Use o cluster isolado da [Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}). Em [Exemplos para consumidores]({{< relref "/docs/tutorials/consumer-examples" >}}), execute apenas a seção de instalação. Ela baixa os manifestos e registra o alias governed-lab. É necessário ter uma StorageClass dinâmica padrão. Mantenha o mesmo contexto e diretório.

## 1. Encontre a tentativa em espera

```bash
kubectl apply -f consumer-manual.yaml
kubectl -n platform-system get iacstack consumer-manual -w
```

Quando a tentativa aguardar aprovação manual, encerre o watch. Consulte na stack o nome do workflow atual. Na primeira criação, o alvo ainda deve estar ausente.

```bash
WORKFLOW=$(kubectl -n platform-system get iacstack consumer-manual -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WORKFLOW"
kubectl -n iacstack-quickstart get cm consumer-manual --ignore-not-found
```

## 2. Revise e decida

[Abrir a interface do Argo]({{< relref "/docs/operations/argo-ui" >}}). Selecione esse workflow, abra **plan → Logs → main** e confira o endereço do recurso, a ação e a mensagem proposta. Abra o nó **approval** em espera, selecione **Approve** e retome a execução. O template da release usa Reject como padrão e suspende por até 24 horas. O guia de exemplos para consumidores também mostra o comando equivalente na CLI.

## 3. Confira a aprovação e rejeite uma atualização

Após a conclusão, confira o resultado Verified e o ConfigMap com a mensagem Hello from manual. Anote o UID e o valor.

```bash
kubectl -n platform-system get iacstack consumer-manual -o json | jq '.status'
kubectl -n iacstack-quickstart get cm consumer-manual --ignore-not-found \
  -o custom-columns=UID:.metadata.uid,MESSAGE:.data.message
```

Solicite uma atualização que possa rejeitar.

```bash
kubectl -n platform-system patch iacstack consumer-manual --type merge \
  -p '{"spec":{"inputs":{"message":"Review this update"}}}'
kubectl -n platform-system get iacstack consumer-manual -w
```

No novo gate, repita a consulta do passo 1 para obter o novo workflow. Revise a atualização e selecione **Reject**. Repita as consultas de status e ConfigMap acima. O esperado é `Blocked / ApprovalRejected`, apply pulado e o UID e a mensagem originais.

## O que o template do laboratório EKS acrescenta

A tentativa do SG aguardava no nó amarelo. Os relatórios de plano e governança já estavam disponíveis.

![Grafo do SG com o gate em espera e os artefatos de revisão]({{< site-asset "images/tutorials/manual-sg-graph.png" >}})

No laboratório, abra **plan-review** e **policy-review** nos artefatos do workflow antes de retomar **manual-approval**. Confira se os fingerprints correspondem e leia o diff completo em **Plan → Logs → main**. O exercício da release acima usa o log nativo do plan e um campo de aprovação.

![Formulário de aprovação do Argo com decisão, ticket e comentário]({{< site-asset "images/tutorials/manual-sg-gate.png" >}})

O perfil PROD do laboratório exigia ticket e comentário após a retomada. UAT aceitava ambos vazios. Na aprovação do SG, a EC2 confirmou a criação. Em outro teste, a rejeição de uma atualização preservou o alvo e a versão do state no S3. A conta compartilhada registrada pelo Argo identifica a credencial usada. A atribuição individual ainda precisa de validação.

[Governança com OPA]({{< relref "/docs/tutorials/opa-governance" >}}) · [Limpeza e propriedade do state]({{< relref "/docs/operations/helm-lifecycle" >}})
