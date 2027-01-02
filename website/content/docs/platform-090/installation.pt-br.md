---
title: Prepare o destino e planeje a volta à 0.8.7
linkTitle: Instalação e recuperação
archiveVersion: v0.9.0
weight: 1
description: Escolha o perfil necessário, teste a autorização e mantenha um caminho seguro de volta às stacks diretas.
---

Este guia usa a v0.9.0. Para o novo laboratório, use a [CLI v0.9.2]({{< relref "/docs/getting-started/install-cli#cli-091" >}}). Para mudar uma instalação existente, veja a [atualização para a v0.9.2]({{< relref "/docs/operations/helm-lifecycle#upgrade-092" >}}).

Comece em uma instalação 0.8.7 com cópia de segurança ou em um namespace limpo de teste. Mantenha motor, backend de state, locks, identidades e registros de workflow sob controle dos respectivos responsáveis. O Controller coordena o trabalho. O workflow registrado planeja, aplica e verifica.

## Instale a CLI v0.9.0 {#cli}

Com `kubectl` instalado, abra um terminal em uma pasta vazia. Escolha o sistema em que o `kubectl` será executado. No WSL, use Linux. Na [release v0.9.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.0), `amd64` corresponde a x86-64 e `arm64` a ARM64, incluindo Apple Silicon.

| Sistema | ZIP para amd64 ou arm64 | Lista SHA-256 | Manifesto Krew local |
|---|---|---|---|
| Linux | `kubectl-iacstack-v0.9.0-linux-<arch>.zip` | `kubectl-iacstack-SHA256SUMS` | `iacstack.yaml` |
| Windows | `kubectl-iacstack-v0.9.0-windows-<arch>.zip` | `kubectl-iacstack-windows-SHA256SUMS` | `iacstack-windows.yaml` |
| macOS | `kubectl-iacstack-v0.9.0-darwin-<arch>.zip` | `kubectl-iacstack-darwin-SHA256SUMS` | `iacstack-darwin.yaml` |

Execute apenas o bloco do seu sistema em um terminal novo, sem outra cópia do plugin no `PATH`. Os comandos instalam a CLI localmente sem alterar o cluster.

O bloco compara o SHA-256 da lista com o valor publicado no GitHub e só extrai o ZIP se o hash do arquivo coincidir com a entrada correspondente. Se faltar algum arquivo ou uma verificação falhar, pare. Para usar Krew localmente, confira também o SHA-256 do manifesto da mesma linha na lista verificada.

### Linux, WSL e macOS

Use Bash, `curl`, `unzip` e `awk`, com `sha256sum` no Linux ou `shasum` no macOS.

```bash
set -euo pipefail
VERSION=v0.9.0
case "$(uname -m)" in
  x86_64) arch=amd64 ;;
  arm64|aarch64) arch=arm64 ;;
  *) echo "Unsupported architecture" >&2; exit 1 ;;
esac
case "$(uname -s)" in
  Linux)
    os=linux
    sums=kubectl-iacstack-SHA256SUMS
    expected=31685614c5544d41404027094d0fdf7cb581edf356606dfbd232b173c4d119fb
    hash=(sha256sum) ;;
  Darwin)
    os=darwin
    sums=kubectl-iacstack-darwin-SHA256SUMS
    expected=1594972b8540ebb1f3351949a8997eecce457e607b24a2ae28247dda47714fa8
    hash=(shasum -a 256) ;;
  *) echo "Unsupported OS" >&2; exit 1 ;;
esac
base="https://github.com/iacstack/iac-stack-controller/releases/download/$VERSION"
asset="kubectl-iacstack-$VERSION-$os-$arch.zip"
curl -fsSL "$base/$sums" -o "$sums"
printf '%s  %s\n' "$expected" "$sums" | "${hash[@]}" -c -
awk -v file="$asset" '$2 == file {print; n++} END {if (n != 1) exit 1}' "$sums" > selected.sha256
curl -fsSL "$base/$asset" -o "$asset"
"${hash[@]}" -c selected.sha256

bin="$HOME/.local/opt/kubectl-iacstack/$VERSION"
test ! -e "$bin"
mkdir -p "$bin"
unzip -q "$asset" -d "$bin"
chmod +x "$bin/kubectl-iacstack"
export PATH="$bin:$PATH"
kubectl plugin list
kubectl iacstack version
kubectl iacstack --help
```

### Windows

Use o PowerShell 7. O plugin no Windows é `kubectl-iacstack.exe`.

```powershell
$ErrorActionPreference = 'Stop'
$Version = 'v0.9.0'
$Arch = switch ([Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()) {
  X64 { 'amd64' }
  Arm64 { 'arm64' }
  default { throw 'Unsupported architecture' }
}
$Base = "https://github.com/iacstack/iac-stack-controller/releases/download/$Version"
$Asset = "kubectl-iacstack-$Version-windows-$Arch.zip"
$Sums = 'kubectl-iacstack-windows-SHA256SUMS'
$Expected = 'e67943474e8c4a121194da75bdf0c718f1b2f61fbb2d7c3166e4f33d24443b80'
Invoke-WebRequest "$Base/$Sums" -OutFile $Sums
if ((Get-FileHash -LiteralPath $Sums -Algorithm SHA256).Hash -ne $Expected) {
  throw 'Checksum list mismatch'
}
Invoke-WebRequest "$Base/$Asset" -OutFile $Asset
$Digest = (Get-FileHash -LiteralPath $Asset -Algorithm SHA256).Hash.ToLowerInvariant()
if ("$Digest  $Asset" -cnotin (Get-Content -LiteralPath $Sums)) { throw 'ZIP checksum mismatch' }

$Bin = Join-Path $env:LOCALAPPDATA "kubectl-iacstack/$Version"
if (Test-Path -LiteralPath $Bin) { throw 'Choose a fresh installation directory' }
Expand-Archive -LiteralPath $Asset -DestinationPath $Bin
$env:PATH = "$Bin;$env:PATH"
kubectl plugin list
kubectl iacstack version
kubectl iacstack --help
```

### Confira a instalação

Confira se há apenas um plugin `kubectl-iacstack` ativo e se o comando de versão mostra `kubectl-iacstack v0.9.0`. Se aparecer outra versão, confira a ordem das pastas no `PATH`.

A alteração do `PATH` vale para esta sessão. Para manter a instalação, adicione a pasta verificada ao `PATH` do usuário. Preserve a pasta `legal` junto ao executável. Para voltar à CLI anterior, restaure a entrada anterior no `PATH`.

## Inspecione antes de mudar o cluster

Na raiz do checkout revisado, use Helm e Python 3. Os dois comandos renderizam o chart padrão e mostram a ajuda do utilitário de retorno. Não instalam software nem revertem uma versão.

```sh
helm template review charts/iacstack-controller -n platform --include-crds > rendered.yaml
python3 scripts/downgrade-controller.py --help
```

Espere sete CRDs com armazenamento `v1alpha1` e versões servidas `v1alpha1` e `v1beta1`. O chart no código ainda aponta para a imagem v0.8.6 por padrão. Use imagem verificada do Controller da revisão esperada e confira a imagem efetiva e o escopo de observação. Não instale esse resultado padrão como v0.9.0.

| Perfil | Preparação do operador | Descoberta |
|---|---|---|
| Direto | Ambas as opções desligadas. Preserve aliases e integrações explícitas. | Registro opcional dispensável |
| Composition | `composition.enabled=true`, CRD alpha opcional, catálogo e admissão funcionando | `composition=v1alpha1`, `catalog=v1` |
| Output Contracts V2 | `outputContracts.enabled=true` e imagens de checker isoladas e autorizadas por digest em `outputContracts.checkerImages` | `outputContracts=v2` |
| Ambos | Cumpra os dois conjuntos de pré-requisitos na mesma revisão. | Três campos ativos |

1. Inventarie objetos da API, release e state. Revise os [sete CRDs](https://github.com/iacstack/iac-stack-controller/tree/a9a4388f424331988d95db924b5165f1f4cdeb76/config/crd) e atualize-os explicitamente antes do upgrade do Controller. O upgrade do Helm preserva os CRDs instalados. Comece com as duas extensões desligadas. Confira UIDs das stacks, chaves de state e efeitos antes de ativá-las.
2. Para qualquer extensão, use eleição de líder e um `configRevision` exclusivo da configuração aprovada. Confira o [registro de capacidades]({{< relref "/docs/platform-090" >}}) contra essa revisão. Em V2, proteja o prefixo `impact-`, a imutabilidade dos pedidos de Check e a escrita de status, mesmo sem Composition.
3. Composition exige Kubernetes 1.30+ com ValidatingAdmissionPolicy. Instale o [CRD opcional](https://github.com/iacstack/iac-stack-controller/blob/a9a4388f424331988d95db924b5165f1f4cdeb76/charts/iacstack-controller/optional/iacstackcomposition.yaml) separadamente. Resolva colisões de nomes `iacsc-` e marcas `iacstack.io/composition-` antes da admissão. Restrinja a criação de filhas ao manager nos namespaces habilitados.
4. Fixe cada origem de catálogo por commit Git completo e cada template pelo SHA-256 dos bytes exatos. Preserve o acesso às versões anteriores. Fixe também a origem do código executado. Os [valores de exemplo](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1/install.yaml) ilustram os campos. Forneça volumes, montagens, integrações, digests dos checkers e identidades autorizadas reais. Proteja o ConfigMap de catálogo de cada público e sincronize a revisão com o manager.
5. Confira status da política, vínculo Fail/Deny e pedidos permitidos e proibidos antes de liberar a escrita. Exija RBAC do Kubernetes e grants distintos para criar, editar, atualizar a versão, excluir e destruir. Uma mudança de versão exige autorização nas duas ofertas. Separe revisão e operação de submissão. Suspenda novos pedidos se a proteção falhar.

## Retenção e remoção

Uma composição aceita de 1 a 16 filhas e até 64 dependências locais. As filhas começam suspensas. O DELETE comum do pai mantém as filhas suspensas e pode manter custos de infraestrutura. Não exclua filhas para desbloquear o pai.

A destruição é uma operação separada e irreversível sobre o pai vivo em Ready. Exige `spec.teardown.mode=Destroy`, `parentUID` exato, `renderDigest` vigente, oferta autorizada com `allowDestroy` e apenas filhas Continuous com política Destroy. Revise dependências e aprovações. A destruição ocorre em ordem inversa, uma filha por vez. Em `TeardownBlocked`, confira primeiro os dependentes externos. Após remover um bloqueio sob controle de mudança, aguarde a reconciliação periódica de cinco minutos. Confira UID nativo, sequência, encerramento e efeito real antes de intervir. Nunca force a retirada de um finalizer nem repita uma etapa concluída.

## Volta à 0.8.7

Interrompa **todos** os escritores, inclusive envios pelo GitOps e portal. Drene pedidos, Checks, claims e entregas pendentes. Resolva incertezas. Inventarie as duas versões da API em todos os namespaces. Preserve os CRDs atualizados. Pai vivo, filha marcada, finalizer incompatível, filtro ou estado V2, histórico experimental e inventário incompleto podem impedir a reversão.

Somente com controle exclusivo, pare o manager e confirme zero réplicas. Siga o [procedimento protegido](https://github.com/iacstack/iac-stack-controller/blob/a9a4388f424331988d95db924b5165f1f4cdeb76/docs/platform-090-pt-br.md#migração-e-retorno-suportado) com chart 0.8.7 verificado de forma independente e valores compatíveis. O utilitário confere o inventário duas vezes e pode realmente chamar o Helm. Ele não bloqueia outro escritor. Na recusa, resolva a causa na versão compatível. Se a resposta se perder, confira primeiro a revisão efetiva do Helm. Antes de retomar, confirme UIDs, linhagem do backend e ausência de novos efeitos. Nunca exclua CRDs para forçar o retorno.
