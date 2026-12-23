---
title: Construa uma imagem de runner personalizada
description: Estenda o runner oficial ou use uma imagem própria com a CLI de execução.
weight: 70
---

A imagem do controller não é o runner. O Argo cria um Pod para cada step de execução usando a imagem declarada no template. O runner implementa sua automação IaC e usa a CLI `iacstack` versionada para se comunicar pelo contrato de execução. Os dois runners oficiais incluem Bash, Git, jq, certificados CA, a CLI e seu respectivo engine IaC. Executam com UID/GID 10001 e usam `/tmp` como HOME. Não incluem AWS CLI nem kubectl.

## Opção A — Estenda o runner oficial

Crie um Dockerfile em um diretório de build novo (fora dos arquivos baixados do quickstart). Por exemplo, adicione curl ao runner OpenTofu. Para estender Terraform, use a imagem Terraform correspondente.

```dockerfile
FROM ghcr.io/iacstack/iacstack-runner-opentofu:v0.5.0
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*
USER 10001:10001
```

Instale ferramentas, scripts e certificados adicionais durante o build, fixe versões quando possível e volte a usar um usuário não root. Não inclua credenciais na imagem.

## Opção B — Use uma imagem base própria

O Dockerfile abaixo não usa as imagens do projeto nem como base, nem como estágio de build. Ele compila a CLI da branch padrão (`main`) e copia o OpenTofu da distribuição upstream para uma base Debian. Use um diretório de build novo. Se já tem seu próprio toolchain, mantenha-o e adicione apenas a CLI.

```dockerfile
# syntax=docker/dockerfile:1
FROM --platform=$BUILDPLATFORM golang:1.26.12-bookworm AS cli-build
ARG TARGETOS
ARG TARGETARCH
WORKDIR /src
RUN git clone --depth 1 https://github.com/iacstack/iac-stack-controller.git .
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

A maneira mais simples de integrar sua pipeline ao controller é usar a CLI `iacstack`. Ela lê a intenção e escreve os sinais do contrato; o workflow expõe esses arquivos como parâmetros globais no Argo. A opção mais rápida para obter o binário já compilado é copiar `/usr/local/bin/iacstack` de um runner oficial da mesma versão em um estágio Docker separado. A release não publica o binário como um download separado no GitHub. Nos dois casos, forneça um diretório de saída gravável (padrão `/tmp`) e a identidade necessária para requisições à API do Kubernetes se houver autorização. Consulte [RBAC e identidade]({{< relref "/docs/operations/rbac-identity" >}}) para credenciais Kubernetes e do provedor.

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

## Use a imagem em um workflow

Conclua [Crie seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}) primeiro. Com a imagem OpenTofu personalizada, volte ao diretório do quickstart e mantenha `IMAGE` e `APP_VERSION` definidos. Drene tentativas ativas no alias antes de atualizar seu template.

```bash
sed "s|ghcr.io/iacstack/iacstack-runner-opentofu:$APP_VERSION|$IMAGE|" \
  my-workflow.yaml > my-workflow-custom-image.yaml
kubectl apply -f my-workflow-custom-image.yaml
kubectl -n platform-system patch iacstack custom-stack --type merge \
  -p '{"spec":{"inputs":{"message":"Hello from my runner"}}}'
```

Confira o novo Workflow, a imagem do Pod e a mensagem do ConfigMap. Para runner Terraform personalizado, ajuste tanto `script.image` quanto a variável de ambiente `IAC_ENGINE`. Uma pipeline com vários steps pode usar imagens distintas para política, plan e apply; apenas steps que publicam sinais do protocolo ou leem a intenção precisam da CLI.

Leia [a referência da CLI]({{< relref "/docs/reference/execution-cli" >}}) para o contrato e [Traga seu próprio workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) para migrar uma pipeline existente.
