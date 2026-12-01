---
title: Construa uma imagem de runner personalizada
description: Estenda o runner oficial ou use uma imagem própria com a CLI de execução.
weight: 70
---

A imagem do controller não é o runner. O Argo cria um Pod para cada step de execução usando a imagem declarada no template. O runner implementa sua automação IaC e usa a CLI `iacstack` versionada para se comunicar pelo contrato de execução. Os dois runners oficiais incluem Bash, Git, jq, certificados CA, a CLI e seu respectivo engine IaC. Executam com UID/GID 10001 e usam `/tmp` como HOME. Não incluem AWS CLI nem kubectl.

## Opção A — Estenda o runner oficial

Crie um Dockerfile em um diretório de build novo (fora dos arquivos baixados do quickstart). Por exemplo, adicione curl ao runner OpenTofu. Para estender Terraform, use a imagem Terraform correspondente.

```dockerfile
FROM ghcr.io/iacstack/iacstack-runner-opentofu:v0.1.0-alpha.1
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*
USER 10001:10001
```

Instale ferramentas, scripts e certificados adicionais durante o build, fixe versões quando possível e volte a usar um usuário não root. Não inclua credenciais na imagem.

## Opção B — Use uma imagem base própria

Copie a CLI versionada de um runner oficial com multi-stage build. Este exemplo também copia Terraform; substitua pelo seu toolchain existente se já o fornecer.

```dockerfile
FROM ghcr.io/iacstack/iacstack-runner-terraform:v0.1.0-alpha.1 AS contract-cli
FROM debian:trixie-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends bash ca-certificates git jq \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 iacstack \
    && useradd --uid 10001 --gid 10001 --home-dir /tmp --no-create-home iacstack
COPY --from=contract-cli /usr/local/bin/iacstack /usr/local/bin/iacstack
COPY --from=contract-cli /usr/local/bin/terraform /usr/local/bin/terraform
ENV HOME=/tmp TF_IN_AUTOMATION=true TF_INPUT=false
USER 10001:10001
ENTRYPOINT ["bash"]
```

A CLI está em `/usr/local/bin/iacstack` nos dois runners publicados. Use uma plataforma compatível, forneça diretório de saída gravável (padrão `/tmp`), ambiente/identidade para chamadas à API Kubernetes quando houver autorização e as ferramentas exigidas pela pipeline. O controller não inspeciona a imagem nem exige a base oficial. As imagens da release atual são Linux/amd64.

## Construa, verifique e publique

Para a opção A, autentique-se num registry sob seu controle e execute:

```bash
IMAGE=ghcr.io/YOUR_ORG/my-iac-runner:v1.0.0
# Replace YOUR_ORG with a writable registry namespace and authenticate first.
docker buildx build --platform linux/amd64 --load -t "$IMAGE" .
docker run --rm --entrypoint /usr/local/bin/iacstack "$IMAGE" --help
docker run --rm "$IMAGE" -ec 'id; git --version; jq --version; tofu version'
docker push "$IMAGE"
```

Para a opção B, substitua `tofu version` por `terraform version`. Use tags imutáveis ou digests em ambientes compartilhados. Analise sua própria imagem; os checks de segurança do projeto cobrem apenas os artefatos oficiais. Garanta que os nodes possam baixar a imagem, incluindo imagePullSecrets no WorkflowTemplate ou sua ServiceAccount quando necessário.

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
