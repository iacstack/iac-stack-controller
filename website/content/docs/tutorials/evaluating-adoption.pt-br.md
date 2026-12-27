---
title: Avalie a adoção
description: Avalie escopo, custo operacional, recuperação e credenciais antes de um piloto.
weight: 5
---

Comece com um módulo existente e uma stack isolada. Preserve o backend atual e confira se o primeiro plan reporta `NoChanges` antes de transferir a operação. Não deixe duas automações escrevendo no mesmo state. Use o [guia de adoção de uma esteira existente]({{< relref "/docs/tutorials/bring-your-own" >}}) para planejar a transição.

## O que teremos de operar?

Rode IaC Stack Controller e Argo Workflows no Kubernetes. Reaproveite o Argo se ele já observa os namespaces de execução. Considere separadamente os controllers que ficam ativos, os Pods temporários do runner (CPU, memória e concorrência) e o armazenamento de state e artefatos escolhido pelo time. Dimensione o piloto pelo número de plans simultâneos, tamanho das imagens e retenção, não por um número fixo de nós. O time dono do workflow mantém templates e imagens do runner; o time de plataforma mantém permissões e upgrades do cluster.

## Um controller observa vários clusters?

Uma instalação observa namespaces pela API Kubernetes do seu cluster, não clusters remotos. Instale o controller em cada cluster cujas `IaCStacks` precisam ser reconciliadas ou use GitOps para entregar as declarações a um cluster central de execução. O runner pode operar em outro destino se estiver configurado e autorizado; isso não é observação multicluster. Namespace não separa state: mantenha propriedade, chaves de state e credenciais de nuvem isoladas por destino.

## E se o controller reiniciar durante o apply?

O Workflow existente e seus Pods são do Argo, não do processo do IaC Stack Controller. Ao voltar, o controller acompanha a tentativa registrada; reiniciar só o controller não inicia outro apply. A regressão em Kind cobre apply ativo e espera por aprovação. Se o Workflow ou o runner foi perdido, o destino pode ter mudado parcialmente: confira Argo, state e lock antes de pedir outra execução. Não presuma que o reinício desfez mudanças. [Diagnóstico e solução de problemas]({{< relref "/docs/operations/troubleshooting" >}}).

## Identidade e credenciais do runner {#runner-credentials}

- Use uma ServiceAccount Kubernetes dedicada por workflow ou fronteira de confiança. Dê ao runner só o acesso necessário ao destino, ao state e seu lock, e ao armazenamento de artefatos.
- Prefira o mecanismo de workload identity suportado pelo cluster e pelo provedor de destino a credenciais estáticas. Separe as permissões de state e de artefatos de revisão. [RBAC, identidade e permissões]({{< relref "/docs/operations/rbac-identity" >}}).
- Se uma credencial não puder ser substituída por identidade do workload, use seu gerenciador de segredos ou um Secret do namespace referenciado pelo workflow. Não coloque credenciais no Git, nos inputs da stack, no status nem nos logs. O controller não cria gerenciadores de segredos nem roles de IAM.


## Compare as abordagens {#compare-approaches}

Escolha a arquitetura que combina com a forma como seu time quer consumir infraestrutura. As ferramentas têm pontos em comum; a tabela não é um ranking de funcionalidades.

| Abordagem | Quando considerar |
| --- | --- |
| [Atlantis](https://www.runatlantis.io/guide) | O pull request é a interface principal para planejar, revisar e aplicar mudanças de Terraform. |
| [Crossplane](https://docs.crossplane.io/latest/managed-resources/managed-resources/) | Criar APIs declarativas para recursos de nuvem com providers e reconciliar continuamente suas propriedades no Kubernetes. |
| [Tofu Controller](https://flux-iac.github.io/tofu-controller/) | Operar stacks Terraform/OpenTofu com GitOps no Flux e seu modelo de recurso Terraform. |
| **IaC Stack Controller** | Reaproveitar módulos e state, oferecer uma API Kubernetes para pedidos e status e definir a execução, governança e automação Day 2 em Argo Workflows. |

O IaC Stack usa Argo Workflows por padrão. Tekton Pipelines é suportado por meio de perfis autorizados configurados explicitamente. Você pode usar uma esteira existente de Terraform adaptada ao Argo, e a [integração com IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}) é opcional. Não deixe dois controllers ou pipelines escreverem no mesmo state ou gerenciarem independentemente os mesmos recursos. Antes de um piloto, consulte [licença e código-fonte]({{< relref "/docs/legal" >}}#license-faq) e o escopo de homologação da release atual.

**Próximo passo:** [Adapte uma esteira existente]({{< relref "/docs/tutorials/bring-your-own" >}}).
