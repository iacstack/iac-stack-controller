---
title: Stack ou Composition?
linkTitle: Conceitos
description: Escolha entre declarar uma automação e solicitar um ambiente pelo catálogo. Veja como o time revisa a correção de apenas uma das Stacks.
keywords: ["Composition", "Stack Composition", "IaCStackComposition", "catálogo", "composição", "autosserviço"]
weight: 20
---

[O que é o IaC Stack?]({{< relref "/docs/what-is-iacstack" >}}) · [Como funciona uma execução]({{< relref "/docs/how-it-works" >}}) · [Quem cuida de cada parte]({{< relref "/docs/architecture" >}})

## Como pedir infraestrutura {#stack-ou-composition}

Use uma **IaCStack** quando você escolhe o workflow e seus parâmetros. A Stack continua na API do Kubernetes depois de cada execução. Para uma operação pontual em uma Stack existente, envie uma [RunRequest]({{< relref "/docs/reference/run-requests" >}}).

Use uma **IaCStackComposition** para solicitar uma oferta versionada do catálogo. A plataforma define quais Stacks o controller cria, as dependências entre elas e os parâmetros que o time pode informar. A Composition é opcional. A plataforma registra esse tipo de recurso no Kubernetes, configura o catálogo e limita o acesso com [papéis e políticas de admissão]({{< relref "/docs/operations/rbac-identity" >}}).

No [laboratório com Kind]({{< relref "/docs/getting-started/composition-kind" >}}), a plataforma publica a oferta `web-pair`. O time faz o pedido `demo`. O controller cria duas Stacks filhas. O NGINX (`web`) aguarda o HTTP Echo (`echo`) ficar pronto. Cada uma tem plano, aprovação e resultado próprios.

{{< composition-flow >}}

**O que exige atenção?** Alguém aumentou as réplicas do NGINX de duas para cinco fora do Terraform. Neste laboratório, só `web` tem checagem periódica de drift. A Composition mostra `WaitingForApproval` e indica `web` em `status.nextAction`. A filha mostra `Detected` na coluna DRIFT. Revise o novo plano para voltar a duas réplicas. Após a correção, confirme que o workflow do Echo não rodou de novo.

[Confira o pedido e as filhas]({{< relref "/docs/getting-started/composition-kind#verified" >}}) · [Interprete o status na CLI]({{< relref "/docs/reference/operator-cli#operational-status" >}})

Já tem duas Stacks? Use `dependsOn` para ordenar a execução e `inputRefs` para ler uma saída publicada. Ambos funcionam independentemente da Composition. [Passe um endpoint a outra Stack]({{< relref "/docs/getting-started/composition-kind#inputrefs" >}}).

## Por que usar o IaC Stack Controller?

Imagine uma pipeline que roda Terraform e termina com sucesso. O plano foi aplicado. Na semana seguinte, alguém altera o recurso pelo console. Quem percebe a diferença? Qual versão deveria prevalecer? A correção pode ser automática ou precisa passar pela mesma aprovação da mudança original?

Com uma `IaCStack`, a intenção fica declarada na API do Kubernetes depois que o workflow termina. Você registra **qual código executar, com quais inputs e qual workflow governa aquela stack**. O controller acompanha essa intenção e coordena novas tentativas quando a declaração muda ou chega a hora de checar drift. A pipeline continua responsável por gerar e aplicar o plano, e o resultado fica disponível no status da stack.

- **Reconciliação contínua.** Uma alteração no manifesto pode iniciar uma nova execução. Uma checagem programada pode detectar diferenças feitas fora do código. O workflow decide se corrige automaticamente, aguarda aprovação ou apenas reporta a diferença, conforme a política configurada.
- **Governança por stack.** A mesma API pode selecionar um workflow direto para um laboratório e outro com OPA e aprovação humana para um ambiente compartilhado. As regras de execução ficam no workflow escolhido.
- **Uma interface para a plataforma.** Um time pode entregar uma stack por PR, `kubectl` ou um formulário de autosserviço que gere o mesmo YAML. A plataforma controla os aliases e identidades disponíveis, enquanto a equipe acompanha o resultado na API do Kubernetes.

O controller coordena o ciclo de vida, incluindo dependências, novas tentativas, suspensão e exclusão. Terraform ou OpenTofu calculam e aplicam a mudança. A pipeline mantém a responsabilidade pelo destino e o backend continua responsável por guardar e proteger o state. [Como funciona]({{< relref "/docs/how-it-works" >}})

## Reaproveite sua automação {#traga-sua-automação-existente}

Se uma pipeline do GitHub Actions já gerencia sua infraestrutura, comece mapeando o que ela faz hoje. Por exemplo, uma esteira típica clona o repositório, escolhe um backend, faz plan, espera aprovação e aplica o plano. Os módulos, os scripts, a imagem do runner e a lógica de governança podem ser reaproveitados quando forem compatíveis com o novo ambiente.

1. **Adapte as etapas para o motor escolhido.** Use um `WorkflowTemplate` no Argo ou uma `Pipeline` no Tekton. A pipeline recebe a intenção da stack e devolve ao controller a revisão usada e o resultado, através da CLI `iacstack` ou do contrato de execução.
2. **Registre a integração.** Configure um alias, o namespace, o template e a ServiceAccount. Uma stack pode selecionar esse alias com `spec.workflowRef.name`.
3. **Valide a adoção do state.** Confira revisão, inputs, identidade, destino, endereço do state e lock. Restrinja a escrita da automação antiga durante a transferência de controle. Se o código corresponde aos recursos existentes, o primeiro plan deve retornar `NoChanges`. Investigue mudanças inesperadas antes de aplicar.

![Antes e depois da adoção do workflow]({{< site-asset "diagrams/seamless-adoption.pt-br.svg" >}})

[Use um workflow existente]({{< relref "/docs/tutorials/bring-your-own" >}}) · [Contrato de execução]({{< relref "/docs/reference/execution-contract" >}})

## Onde o GitOps entra

No GitOps, o estado desejado fica versionado em Git e um agente acompanha o repositório e sincroniza as declarações. Aqui, o objeto sincronizado pode ser justamente a `IaCStack`. Cada uma das três etapas tem um responsável.

1. **Git → Kubernetes.** Uma pessoa muda um input ou a versão do módulo em um PR. Após o merge, Argo CD ou Flux sincroniza o manifesto `IaCStack` na API do Kubernetes.
2. **Kubernetes → execução.** O IaC Stack Controller observa a alteração no objeto e coordena a próxima tentativa. A integração selecionada inicia um Workflow no Argo Workflows ou uma PipelineRun no Tekton.
3. **Execução → infraestrutura e status.** O workflow faz plan, aplica as regras de governança e, quando permitido, executa o apply. O controller publica o resultado na stack.

Por exemplo, uma alteração de `instance_count: "2"` para `"3"` pode chegar pelo mesmo caminho de revisão que o time já usa. O merge autoriza a mudança do manifesto no Git. Se a pipeline da stack também pede aprovação do plano, essa decisão acontece no workflow, depois que o impacto real aparece.

Um agente GitOps observa diferenças entre o Git e o objeto Kubernetes. Uma checagem de drift da stack compara o recurso gerenciado com a infraestrutura declarada no IaC. Assim, um manifesto pode estar sincronizado enquanto o recurso na AWS ainda aguarda correção. Para experimentar o produto, você pode aplicar o manifesto diretamente com `kubectl`.

[Princípios do OpenGitOps](https://opengitops.dev/) · [Arquitetura]({{< relref "/docs/architecture" >}})

Quer ver a entrega por Git na prática? [Sincronize uma stack do lab com Argo CD]({{< relref "/docs/tutorials/sync-from-git" >}}).

## Escolhendo uma abordagem

[Compare controle do workflow e modelos de adoção]({{< relref "/docs/concepts/choosing-a-controller" >}}) entre IaC Stack Controller, Tofu Controller e Burrito.
