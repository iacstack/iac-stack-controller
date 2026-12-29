---
title: Construa uma imagem de runner personalizada
description: Estenda o runner de referência ou use uma imagem própria com a CLI de execução.
weight: 70
---

**Você escolhe o runner.** A plataforma pode usar sua própria imagem com provedores, plugins, coleções Ansible e certificados internos. O controller coordena a tentativa. A execução fica com o motor e o runner. O requisito é cumprir o [contrato do perfil]({{< relref "/docs/reference/execution-contract" >}}) selecionado.

As imagens de referência trazem Bash, Git, jq, certificados CA, a CLI `iacstack` e Terraform ou OpenTofu. Usam UID/GID 10001 e `HOME=/tmp`. Instale kubectl ou AWS CLI somente quando o seu script precisar. Para outro exemplo de imagem própria, veja o [Kind com Ansible]({{< relref "/docs/getting-started/ansible-kind" >}}).

## Opção A — Estenda o runner de referência

Crie um Dockerfile em um diretório de build novo (fora dos arquivos baixados do quickstart). Por exemplo, adicione curl ao runner OpenTofu. Para estender Terraform, use a imagem Terraform correspondente.

```dockerfile
FROM ghcr.io/iacstack/iacstack-runner-opentofu:v0.8.5
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*
USER 10001:10001
```

Instale ferramentas, scripts e certificados adicionais durante o build, fixe versões quando possível e volte a usar um usuário não root. Não inclua credenciais na imagem.

## Opção B — Use uma imagem base própria

O Dockerfile abaixo não usa as imagens do projeto nem como base, nem como estágio de build. Ele compila a CLI da tag `v0.8.5` e copia o OpenTofu da distribuição upstream para uma base Debian. Use um diretório de build novo. Se já tem seu próprio toolchain, mantenha-o e adicione apenas a CLI.

```dockerfile
# syntax=docker/dockerfile:1
FROM --platform=$BUILDPLATFORM golang:1.26.12-bookworm AS cli-build
ARG TARGETOS
ARG TARGETARCH
WORKDIR /src
RUN git clone --depth 1 --branch v0.8.5 https://github.com/iacstack/iac-stack-controller.git .
RUN CGO_ENABLED=0 GOOS="$TARGETOS" GOARCH="$TARGETARCH" \
    go build -mod=readonly -trimpath -o /iacstack ./cmd/iacstack

FROM ghcr.io/opentofu/opentofu:1.13.11-minimal AS engine
FROM debian:trixie-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends bash ca-certificates git jq \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 iacstack \
    && useradd --uid 10001 --gid 10001 --home-dir /tmp --no-create-home --no-log-init iacstack
COPY --from=cli-build /iacstack /usr/local/bin/iacstack
COPY --from=cli-build /src/LICENSE /src/NOTICE /src/THIRD_PARTY_NOTICES.md /usr/share/licenses/iacstack/
COPY --from=engine /usr/local/bin/tofu /usr/local/bin/tofu
ENV HOME=/tmp TF_IN_AUTOMATION=true TF_INPUT=false
USER 10001:10001
ENTRYPOINT ["bash"]
```

A maneira mais simples de integrar sua pipeline ao controller é usar a CLI `iacstack`. Ela lê a intenção e grava os sinais do contrato. O workflow os expõe como parâmetros globais no Argo ou resultados de tarefas no Tekton. A opção mais rápida para obter o binário já compilado é copiar `/usr/local/bin/iacstack` de um runner de referência da mesma versão em um estágio Docker separado. A release não publica o binário como um download separado no GitHub. Nos dois casos, forneça um diretório de saída gravável (padrão `/tmp`) e a identidade necessária para requisições à API do Kubernetes se houver autorização. Consulte [RBAC e identidade]({{< relref "/docs/operations/rbac-identity" >}}) para credenciais Kubernetes e do provedor.

## Construa, verifique e publique

Para qualquer uma das opções, autentique-se num registry sob seu controle e execute:

```bash
IMAGE=ghcr.io/YOUR_ORG/my-iac-runner:v1.0.0
# Troque YOUR_ORG pelo namespace do seu registry e autentique-se primeiro.
docker buildx build --platform linux/amd64 --load -t "$IMAGE" .
docker run --rm --entrypoint /usr/local/bin/iacstack "$IMAGE" --help
docker run --rm --entrypoint bash "$IMAGE" -ec 'id; git --version; jq --version; tofu version'
docker push "$IMAGE"
```

Use tags imutáveis ou digests em ambientes compartilhados. Analise sua própria imagem; os checks de segurança do projeto cobrem apenas os artefatos oficiais. Garanta que os nodes possam baixar a imagem, incluindo imagePullSecrets no WorkflowTemplate ou sua ServiceAccount quando necessário.

## Use sua imagem em um workflow

Em uma cópia do [workflow]({{< relref "/docs/tutorials/create-workflow" >}}), altere `image` nas etapas que precisam das ferramentas. Preserve uma imagem com Git no checkout. Um runner específico de OpenTofu precisa de scripts que executem `tofu`. O exemplo Terraform chama `terraform`. Verifique versões e plugins antes da publicação.

No Argo, revise os containers e initContainers. No Tekton, ajuste os steps da Task e atualize o digest da Pipeline admitida. Valide a cópia antes de registrar o perfil. Preserve tentativas e artefatos existentes até encerrar a migração.
