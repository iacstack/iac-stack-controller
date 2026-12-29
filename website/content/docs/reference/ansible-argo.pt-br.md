---
title: "Ansible · Argo e Tekton"
description: "Runner, playbook, check, apply"
weight: 42
---

Siga o [Quickstart Kind + Ansible]({{< relref "/docs/getting-started/ansible-kind" >}}) para um exemplo completo com Argo Workflows ou Tekton Pipelines. O runner é substituível. O playbook local administra uma página no volume servido pelo NGINX.

## Arquivos da referência

| Arquivo | Responsabilidade |
| --- | --- |
| [Dockerfile](https://github.com/iacstack/iac-stack-controller/blob/5123a9127b85f82a4cc05403095db8d275a4002f/examples/ansible-nginx/Dockerfile) | Monta uma imagem local com Ansible Core, Git, jq e a CLI 0.8.5. Adicione suas coleções e plugins ao build. |
| [playbook.yml](https://github.com/iacstack/iac-stack-controller/blob/5123a9127b85f82a4cc05403095db8d275a4002f/examples/ansible-nginx/playbook.yml) | Recebe `inputs.message` e administra `/site/index.html` com `ansible.builtin.copy`. |
| [Scripts Ansible](https://github.com/iacstack/iac-stack-controller/tree/5123a9127b85f82a4cc05403095db8d275a4002f/scripts/ansible) | Validam origem, revisão e alvo. Executam syntax check, check, aplicação e verificação. |
| [Adaptadores de revisão](https://github.com/iacstack/iac-stack-controller/tree/5123a9127b85f82a4cc05403095db8d275a4002f/scripts/runner) | Publicam a revisão conforme o motor. O exemplo exige decisão humana e autorização técnica separadas. |

## Contrato deste exemplo

O projeto confiável usa uma revisão Git imutável, um `playbook.yml` para `localhost` e variáveis sob `inputs`. A etapa de check monta o volume do site para leitura e escreve somente o relatório local `/tmp/review.json`. O resumo deve ser determinístico, incluir `changed` booleano e identificar a mudança sem expor dados privados.

Sem alterações, o runner informa `NoChanges`. Para uma mudança, o token vincula revisão, alvo, intenção e resumo. Após a aprovação o runner repete o check, compara o token e obtém o claim. Se a previsão mudou, a aplicação para. Após gravar, exige um novo check com `changed: false` antes de retornar `Verified`.

A checagem do Ansible é uma previsão. Revise o suporte dos módulos a `check_mode`. Reserve um único escritor por alvo. Este exemplo aceita apenas `apply`, sem inventário remoto ou remoção automática.

## Outros perfis

O [tutorial de integração]({{< relref "/docs/tutorials/ansible" >}}) cobre inventário e transporte. O [Web Server]({{< relref "/docs/labs/web-server" >}}) usa um runner próprio com SSM e remoção. A [proposta do PR 177](https://github.com/iacstack/iac-stack-controller/tree/9934f6ea4be319b7f1429dfb18400f6f482bcba7/references/workflows/ansible/argo) é separada. Na revisão indicada, há autorização técnica sem etapa de aprovação humana.
