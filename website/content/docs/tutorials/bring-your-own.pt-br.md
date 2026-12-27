---
title: Traga seu próprio workflow
weight: 60
---

Escolha uma operação da sua pipeline. Mantenha o módulo e o backend de state. Leve os comandos para um workflow de confiança e conecte as entradas e os resultados ao contrato do IaC Stack.

[Gere e valide um exemplo localmente]({{< relref "/docs/getting-started/generate" >}}). No Argo Workflows, use um `WorkflowTemplate`. No Tekton Pipelines, use uma `Pipeline` com os [papéis das tarefas]({{< relref "/docs/reference/tekton-roles" >}}) e o [kit da plataforma]({{< relref "/docs/getting-started/tekton-setup" >}}). A transição do state vale para os dois motores.

Para outros tipos de automação, veja [playbooks Ansible]({{< relref "/docs/tutorials/ansible" >}}) ou [scripts de shell]({{< relref "/docs/tutorials/day2-scripts" >}}).

## O que você pode mudar e o que precisa manter

| Você decide | A integração precisa de |
| --- | --- |
| Módulo, inputs, imagens e etapas. Relatório HTML, OPA e formulário são opcionais. | Um `WorkflowTemplate` ou uma `Pipeline` que a stack tenha permissão para selecionar. O YAML de GitHub Actions não roda diretamente. |
| Identidade, alvo, backend e lock do state. | Um vínculo consistente com o alvo e um único escritor do state. Isso é responsabilidade da pipeline e do backend. |
| Quando revisar um plano, corrigir drift ou bloquear um apply. | A intenção e os resultados no formato do contrato. Se o alias exige autorização, publique o pedido e faça o claim antes de aplicar. Aprovação humana não substitui isso. |

Quer ver uma alteração antes de migrar? [Adicione uma etapa real ao workflow]({{< relref "/docs/tutorials/create-workflow" >}}). Para adoção de um state existente, siga o roteiro abaixo.

## Conecte uma pipeline existente

1. Identifique os passos de resolução de fonte e alvo, plan, revisão e apply.
2. Empacote as dependências do runner e a CLI `iacstack` versionada. Você também pode implementar o transporte descrito no contrato de execução.
3. Dê ao workflow uma ServiceAccount dedicada e configure separadamente o acesso Kubernetes e ao provedor para o alvo e state. Veja [RBAC e identidade]({{< relref "/docs/operations/rbac-identity" >}}). Configure um perfil autorizado para o motor ou registre um alias estático do Argo. Selecione o nome permitido em `spec.workflowRef.name`.
4. Confira identidade do alvo, vínculo com o backend, locking e propriedade do state. Desabilite escritas pela pipeline anterior durante a transição.
5. Rode o primeiro plan em um ambiente controlado. Se a configuração for idêntica, a adoção deve reportar `NoChanges` e preservar a identidade do recurso. Teste uma mudança controlada de input antes do uso regular.

![Pipeline existente antes e depois da adoção]({{< site-asset "diagrams/seamless-adoption.pt-br.svg" >}})

[Contrato de execução e CLI]({{< relref "/docs/reference/execution-contract" >}}) · [Operação]({{< relref "/docs/operations" >}})

## Exemplo com Argo Workflows e GitHub Actions

| Conceito no CI/CD existente | Equivalente no Argo / IaC Stack |
| --- | --- |
| Trigger, execução manual, inputs | Declaração da IaCStack, reconciliação e `intent` |
| Jobs e dependências | Steps ou DAG do WorkflowTemplate |
| Imagem e ferramentas do runner | `script.image` ou `container.image` por template |
| Credenciais de ambiente | ServiceAccount, workload identity e referências de secrets |
| Outputs de jobs / plano salvo | Parâmetros Argo para sinais pequenos; artifacts protegidos para o plano |
| Aprovação manual ou política | Suspend e steps de política no Argo; autorização do controller é separada |
| Resultado da pipeline | CLI publica o `execution-result` funcional |

Por exemplo, extraia a lógica shell dos jobs de plan/apply do GitHub Actions para scripts no runner ou no repositório. Troque os inputs de checkout/ref pela intenção validada e revisão imutável. Preserve a configuração do backend, lock file dos providers e versões das ferramentas. Use artifacts do Argo ou PVC com escopo apropriado para transportar o plano salvo e o contexto necessário entre Pods. Um Pod novo não herda arquivos nem variáveis de outro Pod.

## Conecte as saídas do Argo

- Leia `INTENT` e `WORKFLOW`; valide fonte, operação, alvo e binding existente.
- Resolva revisão imutável e binding de backend/alvo; publique `execution-binding`.
- Execute plan com detailed exit codes (0 = sem mudança, 2 = mudança, 1 = erro). Um apply sem mudança reporta `NoChanges`, sem mutação. Destroy deve ser verificado e reportar `Verified`, mesmo se o alvo já estiver ausente.
- Com autorização habilitada, execute política/aprovação, publique o pedido num step concluído, verifique plano e binding no step de mutação e faça o claim antes do apply.
- Aplique o plano salvo e verifique o resultado antes de reportar `Verified`. Uma recusa funcional reporta `Blocked`; um cancelamento deliberado sem mutação reporta `Cancelled`. Erros operacionais falham o step Argo. Não transforme falhas de apply em sucesso.
- Mapeie os arquivos de saída para parâmetros globais do Argo e registre os mesmos nomes nos values Helm.

Consulte [a referência da CLI]({{< relref "/docs/reference/execution-cli" >}}) para comandos concretos e [o laboratório de workflow]({{< relref "/docs/tutorials/create-workflow" >}}) para um exemplo completo de registro. Para uma implementação em múltiplos steps com artifacts, política e aprovação, veja o [fixture governado de testes](https://github.com/iacstack/iac-stack-controller/tree/main/tests/e2e/fixtures/governed) e [o tutorial de governança OPA]({{< relref "/docs/eks-labs/opa-governance" >}}). Os fixtures incluem imagens de desenvolvimento e configuração de storage de laboratório; não são manifests prontos para produção.

## Transição segura

1. Teste a pipeline adaptada com backend isolado e identidade de menor privilégio. Exercite ausência de mudanças, mudança, recusa, falha e destroy contra recursos descartáveis.
2. Inventarie o state real, chave do backend, credenciais, versões de Terraform/OpenTofu e providers. Faça backup do state e registre as identidades dos recursos.
3. Interrompa todas as escritas da pipeline antiga para aquele state e mantenha o locking do backend. Confirme que nenhuma outra IaCStack gerencia o mesmo state.
4. Faça um plan controlado sem apply, ou com aprovação impedindo mutação. Confira binding, revisão e diff esperado. Um plano não vazio exige investigação, não apply automático.
5. Habilite reconciliação somente após aceitar a transição; monitore status e logs. Para reverter, interrompa novas tentativas e drene execuções ativas antes de restaurar o escritor antigo. Nunca opere os dois sistemas simultaneamente sobre o mesmo state.

Siga o [guia de migração GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}) e o [guia de transporte de workspace]({{< relref "/docs/tutorials/workspace-artifacts" >}}). Para um WorkflowTemplate completo usando a release, veja [Construa uma pipeline do zero]({{< relref "/docs/tutorials/build-pipeline" >}}).
