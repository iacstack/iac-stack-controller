---
title: "Backstage · Web Server"
description: "Instale, configure, desenhe e consuma um Golden Path."
weight: 32
---

[Plugin do Backstage v0.5.0](https://github.com/iacstack/backstage-plugin-iacstack/releases/tag/v0.5.0) já foi publicado separadamente. A compatibilidade com o Controller 0.9.2 ainda não foi homologada. Confira as permissões antes de habilitar ações.

**Exercício histórico · Plugin 0.3.0 com Controller 0.8.5.** A compatibilidade com a 0.9.2 ainda não foi validada. Use um Backstage existente. O exercício no EKS usou host efêmero com Dex e PostgreSQL, sincronização manual e identidades separadas. Mantenha a autenticação corporativa e o banco da empresa.

**Studio → Git → Catálogo de infraestrutura → Git → Sincronização → Argo**

## 1. Plataforma · instale os dois pacotes

Use um host de teste com frontend e backend novos, Auth, Catalog, Permission e Scaffolder. O exercício usou Node 24. Confira compatibilidade de React e roteador, build e reversão no host. Na raiz dele, use GitHub CLI, Yarn e sha256sum. Pare se algum checksum falhar.

```bash
PKG=$(mktemp -d)
gh release download v0.3.0 --repo iacstack/backstage-plugin-iacstack --dir "$PKG"
(cd "$PKG" && sha256sum --strict -c SHA256SUMS)
yarn --cwd packages/app add "file:$PKG/iacstack-backstage-plugin-iacstack-0.3.0.tgz"
yarn --cwd packages/backend add "file:$PKG/iacstack-backstage-plugin-iacstack-backend-0.3.0.tgz"
```

Registre o frontend uma vez em features de createApp se não houver descoberta automática. Antes de backend.start(), adicione os dois registros de backend. Preserve o Scaffolder existente.

```tsx
import iacstack from '@iacstack/backstage-plugin-iacstack';
```

```ts
backend.add(import('@iacstack/backstage-plugin-iacstack-backend'));
backend.add(import('@iacstack/backstage-plugin-iacstack-backend/scaffolder'));
```

Recompile o host, entre e abra `/iacstack`. Confira o histórico do navegador e a aba Infrastructure numa entidade autorizada. Consulte a [instalação](https://github.com/iacstack/backstage-plugin-iacstack/blob/v0.3.0/docs/install.md) para integrar ao host.

## 2. Plataforma · conecte repositórios e destino

1. Use a mesma configuração protegida no backend e Scaffolder. Configure a integração Git para ler módulos, tags e propostas e gravar branches de proposta e PRs só nos repositórios autorizados. Proteja branches base, dados das tarefas e ações. Releia a revisão exata, os arquivos alterados e seus bytes. Mantenha credenciais fora do frontend.
2. Parta do [exemplo versionado](https://github.com/iacstack/backstage-plugin-iacstack/blob/v0.3.0/examples/golden-path-085/app-config.yaml). Substitua todos os valores ilustrativos. Defina ID do catálogo, origem e repositório dos módulos. Comece com `registry.entries: []` e três `registry.bindings` para as raízes web. Em cada um defina repositório, caminho, tag de release, revisão exata, engine argo e alias de workflow existente. Confira se a tag resolve para o commit.
3. Defina repositório GitOps protegido, branch, cluster e namespace. Valide os [pré-requisitos do lab]({{< relref "/docs/labs/web-server" >}}), nativeRuntime v0.8.5, ControllerClaimV1, digests de artefatos, esquemas dos CRDs instalados e perfis dos workflows. Nunca copie digests ilustrativos.
4. Mapeie usuários corporativos e grupos verificados para permissões do host e concessões correspondentes. Separe iacstack.design e iacstack.consume. Mantenha o revisor independente. A squad precisa de leitura separada e restrita de fleet, detail, topology e execution. Acesso ao catálogo por si só não libera operações. Teste com sessões separadas.

## 3. Designer · monte Web Server a partir do catálogo vazio

Abra **IaC Stack → Golden Path Studio**. Confirme zero ofertas e três origens. Clique em **Nova oferta**, selecione o vínculo, v1, Continuous e native-json-v1. Cadastre os campos abaixo.

| Etapa | Entradas | Saídas públicas |
|---|---|---|
| VPC | cidr (string, 10.42.0.0/16) | vpc_id, subnet_id (string), security_group_ids (array) |
| EC2 | instance_type (string, t3.micro), vpc_id, subnet_id, security_group_ids | instance_id (string), host_vars (object) |
| NGINX | instance_id, host_vars, listen_port (integer, 80) | BUILD_ID (apenas metadado) |

Em cada oferta clique em **Revisar arquivos → Enviar para revisão**. O revisor confere esquema, origem e CI. Após o merge, registre o commit integrado e o SHA-256 dos bytes exatos incluindo a quebra final. Exemplo num checkout limpo do catálogo.

```bash
git rev-parse HEAD
git show HEAD:offerings/vpc/v1.yaml > "$PKG/vpc.yaml" && sha256sum "$PKG/vpc.yaml"
```

Recarregue ambos os serviços e confira três entradas. **Novo Golden Path → Adicionar ofertas**. Nomeie as etapas vpc, ec2 e nginx. Em EC2 marque **Depende de → vpc** e ligue as três saídas da VPC por nome. Em NGINX marque ec2 e conecte instance_id e host_vars. Fixe a porta 80. Exponha apenas CIDR e tipo de instância além do nome da solicitação.

Use **Simular como squad** e confira os três manifestos. Envie o blueprint para revisão independente. Após o merge, fixe o blueprint com as três ofertas em requires, autorize catalogVersions exatas e habilite essas versões no destino. Para atualizar, revise nova versão e renove referências das ofertas e do caminho. Retire concessões antigas de forma planejada. Retain preserva recursos quando um arquivo é removido.

## 4. Squad · solicite e acompanhe o serviço

1. Em **Catálogo de infraestrutura → Web Server → Solicitar**, escolha o destino autorizado. Use web como nome, confirme o CIDR e escolha t3.micro. Revise os três YAMLs. Compare dependsOn, inputRefs tipados, caminhos e namespace com o lab. Envie para revisão e acompanhe a tarefa do Scaffolder até o PR.
2. O revisor compara o diff e o destino atual com a prévia e verifica colisões de nomes antes do merge. O operador então seleciona a revisão integrada e sincroniza manualmente só os três arquivos como na etapa 3 do lab. O merge por si só não iniciou a sincronização.
3. Após a observação, vincule o leitor operacional aos UIDs, gerações e hashes de integração atuais em scopes. Em **Operações**, abra cada stack, execução e topologia. EC2 e NGINX devem aguardar. O operador autorizado revisa cada artefato em privado e aprova separadamente o Plan ID correspondente. A squad continua só com leitura.
4. Confira BUILD_ID na tentativa final. Siga o lab para verificar HTTP 200 e HTML exato via SSM e depois limpar na ordem inversa.

[EKS]({{< relref "/docs/eks-labs/s3" >}}) · [Ansible]({{< relref "/docs/reference/ansible-argo" >}}) · [Laboratório de servidor web]({{< relref "/docs/labs/web-server" >}}) · [Backstage]({{< relref "/docs/labs/backstage" >}})
