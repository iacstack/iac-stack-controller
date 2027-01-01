---
title: Conceitos
description: Veja por que adotar o controller, como reaproveitar pipelines e onde GitOps entra.
weight: 20
---

[O que é o produto?]({{< relref "/docs/what-is-iacstack" >}}) · [Siga uma execução]({{< relref "/docs/how-it-works" >}}) · [Veja as fronteiras]({{< relref "/docs/architecture" >}})

## Stack ou Composition?

Use uma **Stack** quando você já sabe qual automação deve executar e com quais parâmetros. Use uma **Composition** quando quem faz o pedido só precisa escolher uma oferta e informar os dados que ela pede.

Por exemplo, a plataforma pode publicar uma oferta com HTTP Echo e NGINX. A oferta define a ordem e o workflow de cada serviço. A squad envia um pedido em vez de escrever os dois manifestos. Cada Stack mantém o próprio plano, aprovação e resultado.

Já tem duas Stacks independentes e só precisa passar um valor entre elas? Use `inputRefs`. [Output Contracts V2]({{< relref "/docs/platform-090/impact" >}}) permite investigar o efeito de uma mudança nas saídas sem exigir uma Composition.

[Sua primeira Composition no Kind]({{< relref "/docs/getting-started/composition-kind" >}})

## Por que usar o IaC Stack Controller?

Imagine uma pipeline que roda Terraform e termina com sucesso. O plano foi aplicado. Na semana seguinte, alguém altera o recurso pelo console. Quem percebe a diferença? Qual versão deveria prevalecer? A correção pode ser automática ou precisa passar pela mesma aprovação da mudança original?

Com uma `IaCStack`, a intenção fica declarada na API do Kubernetes depois que o workflow termina. Você registra **qual código executar, com quais inputs e qual workflow governa aquela stack**. O controller acompanha essa intenção e coordena novas tentativas quando a declaração muda ou chega a hora de checar drift. A pipeline continua responsável por gerar e aplicar o plano, e o resultado fica disponível no status da stack.

- **Reconciliação contínua.** Uma alteração no manifesto pode iniciar uma nova execução. Uma checagem programada pode detectar diferenças feitas fora do código. O workflow decide se corrige automaticamente, aguarda aprovação ou apenas reporta a diferença, conforme a política configurada.
- **Governança por stack.** A mesma API pode selecionar um workflow direto para um laboratório e outro com OPA e aprovação humana para um ambiente compartilhado. As regras de execução ficam no workflow escolhido.
- **Uma interface para a plataforma.** Um time pode entregar uma stack por PR, `kubectl` ou um formulário de autosserviço que gere o mesmo YAML. A plataforma controla os aliases e identidades disponíveis, enquanto a equipe acompanha o resultado na API do Kubernetes.

O controller coordena o ciclo de vida, incluindo dependências, novas tentativas, suspensão e exclusão. Terraform ou OpenTofu calculam e aplicam a mudança. A pipeline mantém a responsabilidade pelo destino e o backend continua responsável por guardar e proteger o state. [Como funciona]({{< relref "/docs/how-it-works" >}})

## Reaproveite sua automação {#traga-sua-automação-existente}

Se uma pipeline do GitHub Actions já gerencia sua infraestrutura, comece mapeando o que ela faz hoje. Por exemplo, uma esteira típica clona o repositório, escolhe um backend, faz plan, espera aprovação e aplica o plano. Os módulos, os scripts, a imagem do runner e a lógica de governança podem ser reaproveitados quando forem compatíveis com o novo ambiente.

1. **Adapte as etapas para o Argo.** Coloque a sequência ou DAG num `WorkflowTemplate`. A pipeline recebe a intenção da stack e devolve ao controller a revisão usada e o resultado, através da CLI `iacstack` ou do contrato de execução.
2. **Registre a integração.** Configure um alias, o namespace, o template e a ServiceAccount. Uma stack pode selecionar esse alias com `spec.workflowRef.name`.
3. **Valide a adoção do state.** Confira revisão, inputs, identidade, destino, endereço do state e lock. Restrinja a escrita da automação antiga durante a transferência de controle. Se o código corresponde aos recursos existentes, o primeiro plan deve retornar `NoChanges`. Investigue mudanças inesperadas antes de aplicar.

![Antes e depois da adoção do workflow]({{< site-asset "diagrams/seamless-adoption.pt-br.svg" >}})

[Use um workflow existente]({{< relref "/docs/tutorials/bring-your-own" >}}) · [Contrato de execução]({{< relref "/docs/reference/execution-contract" >}})

## Onde o GitOps entra

No GitOps, o estado desejado fica versionado em Git e um agente acompanha o repositório e sincroniza as declarações. Aqui, o objeto sincronizado pode ser justamente a `IaCStack`. Pense em três passos, cada um com um responsável:

1. **Git → Kubernetes.** Uma pessoa muda um input ou a versão do módulo em um PR. Após o merge, Argo CD ou Flux sincroniza o manifesto `IaCStack` na API do Kubernetes.
2. **Kubernetes → execução.** O IaC Stack Controller observa a alteração no objeto e coordena a próxima tentativa. O alias da stack determina o workflow que o Argo Workflows vai executar.
3. **Execução → infraestrutura e status.** O workflow faz plan, aplica as regras de governança e, quando permitido, executa o apply. O controller publica o resultado na stack.

Por exemplo, uma alteração de `instance_count: "2"` para `"3"` pode chegar pelo mesmo caminho de revisão que o time já usa. O merge autoriza a mudança do manifesto no Git. Se a pipeline da stack também pede aprovação do plano, essa decisão acontece no workflow, depois que o impacto real aparece.

Um agente GitOps observa diferenças entre o Git e o objeto Kubernetes. Uma checagem de drift da stack compara o recurso gerenciado com a infraestrutura declarada no IaC. Assim, um manifesto pode estar sincronizado enquanto o recurso na AWS ainda aguarda correção. Para experimentar o produto, você pode aplicar o manifesto diretamente com `kubectl`.

[Princípios do OpenGitOps](https://opengitops.dev/) · [Arquitetura]({{< relref "/docs/architecture" >}})

Quer ver a entrega por Git na prática? [Sincronize uma stack do lab com Argo CD]({{< relref "/docs/tutorials/sync-from-git" >}}).

## Escolhendo uma abordagem

[Compare controle do workflow e modelos de adoção]({{< relref "/docs/concepts/choosing-a-controller" >}}) entre IaC Stack Controller, Tofu Controller e Burrito.
