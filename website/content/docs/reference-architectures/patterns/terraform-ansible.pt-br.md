---
title: Terraform / OpenTofu + Ansible
description: Conecte workflows reutilizáveis de provisionamento e configuração por uma dependência e um repasse explícito.
weight: 20
---

Criar a infraestrutura é só uma parte da entrega de um recurso funcional. Terraform ou OpenTofu pode provisionar um servidor, enquanto Ansible instala software, aplica configurações e verifica se o serviço funciona. O IaC Stack oferece um contrato comum de orquestração para as duas operações.

[![Duas IaCStacks coordenam o provisionamento e a configuração Ansible de forma independente, com dependência e repasse explícito dos dados do recurso.]({{< site-asset "media/reference-architectures/05-terraform-ansible.pt-br.svg" >}})]({{< site-asset "media/reference-architectures/05-terraform-ansible.pt-br.svg" >}})

## Como a arquitetura funciona

1. Versione duas declarações IaCStack no Git. A primeira seleciona um workflow Terraform/OpenTofu e a segunda, um workflow Ansible. A stack de configuração declara uma dependência (`spec.dependsOn`) na stack de provisionamento, no mesmo namespace.
2. O primeiro workflow provisiona e verifica a infraestrutura. Se necessário, avalie o plano com o [IaC Policy Gate](https://policygate.iacstack.io/pt/) antes do apply. O workflow de provisionamento é responsável pelo state, identidade do provider e resultado verificado.
3. Publique o identificador do alvo ou metadados de conexão por uma integração confiável, como o ConfigMap do diagrama, que contém apenas o ID não sigiloso do host, ou um serviço de parâmetros, e permita que o runner de configuração os consuma. Para o apply, o controller aguarda a condição Ready da dependência para a intenção e a geração atuais. Dê ao runner Ansible acesso de leitura ao ID do alvo e obtenha as credenciais de conexão separadamente.
4. O workflow de configuração resolve o alvo verificado, aguarda conectividade, confere seu cadastro, roda o playbook Ansible idempotente e verifica o serviço. Publique os resultados separadamente pelo [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}).

Por exemplo, Terraform cria uma máquina virtual e publica seu identificador. Ansible consome esse identificador, aguarda o caminho de conexão autorizado, instala Nginx e verifica a saúde via HTTP. As credenciais são obtidas separadamente pelas identidades autorizadas.

## Exemplo de organização dos repositórios

| Repositório | Responsável e conteúdo |
| --- | --- |
| `iac-modules` | Infraestrutura: módulos de rede e servidor com versões próprias. |
| `configuration-playbooks` | Configuração: playbooks, roles e modelo de inventory. |
| `infra-gitops` | Squad: `uat/server.yaml` e `uat/configuration.yaml`, declarações revisadas dos dois workflows. |
| `platform-config` | Plataforma: aliases registrados, imagens, identidades, contratos de artefatos e publicação de outputs. |

Um PR aprovado altera uma ou as duas declarações. Promova as revisões independentemente quando possível; o deploy da aplicação pode avançar quando a infraestrutura e a configuração necessárias estiverem verificadas.

## Trade-offs

- **Stacks separadas** oferecem responsabilidades, diagnósticos, novas tentativas e ciclos de vida independentes. Exigem repasse confiável, identidade estável do alvo e verificação de prontidão.
- **Um workflow composto** também pode executar ambos os motores em uma única tentativa, simplificando uma entrega fortemente acoplada. Nesse caso, o workflow é responsável pela ordem, tratamento de erros e evidências de ambas as fases.
- O check do Ansible não substitui um plan Terraform nem uma avaliação de política. Evite compartilhar o mesmo escritor de state entre workflows independentes.

## Aprofunde-se

[Use um playbook Ansible]({{< relref "/docs/tutorials/ansible" >}}) · [API da IaCStack e dependências]({{< relref "/docs/reference/iacstack-api" >}}) · [Crie um workflow]({{< relref "/docs/tutorials/create-workflow" >}}) · [Documentação do Policy Gate](https://policygate.iacstack.io/pt/)
