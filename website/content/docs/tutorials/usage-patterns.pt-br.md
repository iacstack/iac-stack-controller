---
title: Padrões de uso
description: Arquiteturas de referência para provisionamento, operações de Day 2 e integração.
weight: 4
---

Quer saber se o IaC Stack resolve uma dor do seu time? Comece por estes padrões. Cada um mostra como dividir a responsabilidade entre IaC Stack, workflow e integrações, sem exigir que todo exemplo vire um tutorial.

Quer experimentar do zero? Vá para [Laboratórios]({{< relref "/docs/labs" >}}). Quer aprender a adaptar um workflow? Use os [Guias]({{< relref "/docs/tutorials" >}}).

**[Compare as arquiteturas para múltiplas contas]({{< relref "/docs/tutorials/multi-account-execution" >}}).** Escolha entre um executor central e um cluster por conta.

## Planeje uma mudança em vários ambientes {#plan-fleet}

Antes de promover uma revisão de módulo, descubra o impacto em cada ambiente sem aplicar nada.

**Fluxo:** Uma automação seleciona stacks autorizadas → workflows de plan → relatório por ambiente.

O controller não tem um modo nativo de somente plan. Registre um alias dedicado para um workflow que roda o plan e publica o relatório, sem executar apply. Sua automação seleciona as stacks e consolida os relatórios. Fixe a revisão do código e use o backend correspondente a cada alvo. Um relatório de plan não é um apply bem-sucedido nem comprova `NoChanges` quando o plano encontrou mudanças.

## Configure uma EC2 assim que estiver pronta {#external-event}

Instale um agente quando uma EC2 cadastrada ligar, sem rotina manual.

**Fluxo:** EventBridge detecta `running` → integração confere o escopo e pede reconciliação → Argo roda Ansible via SSM → verifica o serviço.

O IaC Stack recebe o pedido, não o evento. A ponte externa lida com duplicatas; o workflow espera o SSM e mantém a aprovação, quando exigida. [Veja o desenho EC2, EventBridge e Ansible]({{< relref "/docs/tutorials/ansible#ec2-eventbridge-ssm" >}}).

## Passe do provisionamento à configuração {#provisioning-handoff}

Coloque um serviço em funcionamento, não só uma máquina de pé.

**Fluxo:** Terraform ou OpenTofu provisiona EC2 → Ansible instala Nginx → verificação HTTP.

Use stacks separadas e uma dependência para ordenar. A dependência não passa o ID da EC2 nem garante que o SSM está pronto; seu workflow faz as duas checagens.

## Desligue homologação fora do horário {#finops}

Reduza horas ociosas sem depender de alguém lembrar de desligar.

**Fluxo:** Agenda → workflow com AWS CLI/Bash → liga ou desliga instâncias autorizadas → registra o resultado.

O IaC Stack acompanha a agenda. Seu workflow valida conta, região e alvos, respeita exceções e janelas, e checa o estado final. [Veja o guia de scripts]({{< relref "/docs/tutorials/day2-scripts" >}}).

## Detecte drift sem corrigir no escuro {#drift-review}

Saiba o que mudou fora da esteira antes de decidir se deve reverter.

**Fluxo:** Checagem periódica → workflow detecta e registra a diferença → operador revisa → apply só quando autorizado.

O controller dispara e registra o resultado; o workflow escolhe se apenas reporta ou se pode corrigir. Não use a agenda como autorização. [Veja os modos de aprovação]({{< relref "/docs/operations/approval" >}}).

## Atualize agentes e hardening por ondas {#agent-rollout}

Atualize um agente ou um baseline sem aplicar em toda a frota de uma vez.

**Fluxo:** Inventário aprovado → Ansible configura o grupo piloto → checagem de saúde → próxima onda, se aprovada.

Registre o resultado pelo IaC Stack; seu workflow define os lotes, as verificações e a parada na primeira falha. Não avance só porque o playbook retornou zero.

## Ofereça autosserviço sem dar acesso à nuvem {#portal}

Deixe times pedirem infraestrutura de um catálogo sem acesso direto às credenciais do runner.

**Fluxo:** Backstage ou formulário → abre um PR com a `IaCStack` → GitOps entrega a intenção → workflow aplica as regras → status na stack.

O portal é uma integração sua. Limite o que cada time pode solicitar e separe a aprovação do PR da aprovação do apply. [Veja a entrega pelo Git]({{< relref "/docs/tutorials/sync-from-git" >}}).

## Entregue os dados de conexão à aplicação {#gitops-bridge}

Evite copiar endpoint, região ou nome de recurso na mão depois do apply.

**Fluxo:** Workflow verifica a infraestrutura → publica metadados não sensíveis no Parameter Store → External Secrets Operator (ESO), por exemplo, sincroniza esses metadados para a aplicação.

O IaC Stack registra o resultado; publicação e sincronização pertencem ao seu workflow e às integrações. Separe metadados das credenciais e restrinja quem publica e quem lê.
