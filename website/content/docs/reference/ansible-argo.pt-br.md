---
title: "Ansible · Argo e Tekton"
description: "Runner, playbook, check, apply"
weight: 42
---

Siga o [Quickstart Kind com Ansible]({{< relref "/docs/getting-started/ansible-kind" >}}) para um exemplo completo com Argo Workflows ou Tekton Pipelines. O runner é substituível. O playbook local administra uma página no volume servido pelo NGINX.

## Arquivos da referência

| Arquivo | Responsabilidade |
| --- | --- |
| [Dockerfile](https://github.com/iacstack/iac-stack-controller/blob/daa025414ec68fb51ab88b837c9263c28aa75b81/examples/ansible-nginx/Dockerfile.092) | Usa o [arquivo de versões do projeto](https://github.com/iacstack/iac-stack-controller/blob/e458ac07a136b4e1b9da9a6b3f597e9683edd2a0/licensing/native/ansible.lock) para instalar Ansible Runner 2.4.3 e Core 2.21.7 com a CLI 0.9.2. |
| [playbook.yml](https://github.com/iacstack/iac-stack-controller/blob/fd0e102696a45594bf64928359b0e491782e6b8e/examples/ansible-nginx/playbook.yml) | Recebe `inputs.message` e administra `/site/index.html` com `ansible.builtin.copy`. |
| [Scripts Ansible](https://github.com/iacstack/iac-stack-controller/tree/fd0e102696a45594bf64928359b0e491782e6b8e/scripts/ansible) | Validam origem, revisão e alvo. Executam syntax check, check, aplicação e verificação. |
| [Adaptadores de revisão](https://github.com/iacstack/iac-stack-controller/tree/fd0e102696a45594bf64928359b0e491782e6b8e/scripts/runner) | Publicam a revisão conforme o motor. O exemplo exige decisão humana e autorização técnica separadas. |

## Dependências do projeto {#requirements}

A imagem fornece o Ansible Runner e o Core. A etapa de plano faz checkout do projeto em `spec.sourceRef.path` e chama [runner.py](https://github.com/iacstack/iac-stack-controller/blob/fd0e102696a45594bf64928359b0e491782e6b8e/scripts/ansible/runner.py). Na mesma pasta de `playbook.yml`, você pode fornecer dois arquivos opcionais.

| Arquivo | Conteúdo | Como é instalado |
| --- | --- | --- |
| `requirements.yml` | Listas `collections` e/ou `roles` | `ansible-galaxy` instala cada grupo em um diretório próprio. |
| `requirements.txt` | Bibliotecas Python, por exemplo o SDK usado por um módulo | `pip` instala os pacotes em um diretório do workspace. |

Usar o nome de um módulo no playbook não dispara um download. Fixe as versões no projeto e instale ferramentas do sistema e de transporte na imagem. O NGINX usa apenas módulos incluídos no Core.

Use projetos e fontes de pacotes confiáveis. A instalação e a checagem podem executar código antes da aprovação. O runner prepara os arquivos uma vez por tentativa, rejeita links simbólicos nas dependências instaladas e confere o digest a cada fase. O apply reutiliza os arquivos do mesmo workspace.

## Eventos do Runner {#events}

O script usa a [API Python do Ansible Runner](https://docs.ansible.com/projects/runner/en/latest/python_interface/) para validar a sintaxe, prever a mudança, repetir a previsão, aplicar e verificar. A saída dos Pods inclui linhas JSON com a fase, o evento, o contador e a indicação de mudança. Cada fase concluída registra `status`, `rc` e `duration_ms`.

O callback seleciona apenas metadados. Os parâmetros, o conteúdo dos resultados das tarefas e o texto completo do Runner ficam fora desses eventos. Os arquivos brutos ficam em um diretório temporário privado do Pod. Para retenção, use a coleta de logs do cluster. O [Quickstart]({{< relref "/docs/getting-started/ansible-kind" >}}#verified) mostra como ler os logs. O resumo enviado à aprovação precisa conter apenas dados públicos e determinísticos.

## Contrato deste exemplo

O projeto confiável usa uma revisão Git imutável, um `playbook.yml` para `localhost` e variáveis sob `inputs`. A etapa de check monta o volume do site para leitura e gera o relatório local `/tmp/review.json`. O resumo deve ser determinístico, incluir `changed` booleano e identificar a mudança sem expor dados privados.

Sem alterações, o runner informa `NoChanges`. Para uma mudança, o token vincula revisão, alvo, intenção, dependências e resumo. Após a aprovação o runner repete o check, compara o token e obtém o claim. Se a previsão mudou, a aplicação para. Após gravar, exige um novo check com `changed: false` antes de retornar `Verified`.

A checagem do Ansible é uma previsão. Revise o suporte dos módulos a `check_mode`. Reserve um único escritor por alvo. Este exemplo aceita apenas `apply`, sem inventário remoto ou remoção automática.

## Outros perfis

O [tutorial de integração]({{< relref "/docs/tutorials/ansible" >}}) cobre inventário e transporte. O [laboratório de servidor web]({{< relref "/docs/labs/web-server" >}}) usa um runner próprio com SSM e remoção. A [proposta do PR 177](https://github.com/iacstack/iac-stack-controller/tree/9934f6ea4be319b7f1429dfb18400f6f482bcba7/references/workflows/ansible/argo) é separada. Na revisão indicada, há autorização técnica sem etapa de aprovação humana.
