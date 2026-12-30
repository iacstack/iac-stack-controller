# Seven-day hosted custody for v0.8.7

The protected build ends after it uploads encrypted transports and the
canonical review packet. It has no write permission for contents or packages.
A separate promotion starts only after a protected G2 review. It uses the
original producer identity, even though its own run and control commit differ.
The earlier live-disk protocol cannot recover payloads after a timeout.

## Administrator setup

Configure the existing main-only `controller-release` environment once.
Use a dedicated age X25519 key, never an SSH identity. Only its public recipient
is available to the build. The private identity is an environment secret used
only in the final promotion steps. Keep the environment restricted to the
single protected branch. Do not rotate either value while a packet is pending.

An authorized administrator can run this in Bash with age-keygen and GitHub CLI
on a trusted workstation. The script stops if either name already exists.
It does not print the private key or put it in arguments or files. If only
one write succeeds, stop and resolve the configuration before building.

```bash
(
  set +x
  set -euo pipefail
  repo=iacstack/iac-stack-controller
  env=controller-release
  before=$(gh secret list --repo "$repo" --env "$env" --json name --jq '.[].name')
  vars=$(gh variable list --repo "$repo" --env "$env" --json name --jq '.[].name')
  if grep -qx CONTROLLER_CUSTODY_IDENTITY <<<"$before" ||
     grep -qx CONTROLLER_CUSTODY_RECIPIENT <<<"$vars"; then
    echo "Existing custody configuration requires inspection" >&2
    exit 1
  fi
  identity=$(age-keygen | grep '^AGE-SECRET-KEY-')
  recipient=$(printf '%s\n' "$identity" | age-keygen -y)
  printf '%s' "$identity" | gh secret set CONTROLLER_CUSTODY_IDENTITY --repo "$repo" --env "$env"
  unset identity
  gh variable set CONTROLLER_CUSTODY_RECIPIENT --repo "$repo" --env "$env" --body "$recipient"
)
```

## Evidence and recovery

1. **Hosted Controller distribution** runs selection on protected main.
   Each native host builds and accepts one CLI archive. Linux also runs
   the chart, image, upstream, security and packaged acceptance checks.
   Encrypt only the allowlisted transport files with age v1.2.1. Recheck
   the producer measurements. Never upload the stage or unencrypted archives.
2. The review job runs after both native jobs succeed. It binds the original
   run and attempt, scope, candidate, receipts, legal inputs and plaintext
   inventories to the encrypted file digests, Actions artifact IDs, sizes,
   expiration times and ZIP digests. Retrieve `receipt.json` in
   `review-<run>-1`. Verify SHA-256 against the summary. Review the actual
   payload evidence, notices and all existing G2 requirements.
3. Only the G2 record may change protected main. Use the full packet and
   exact digest. Allow enough time before the first artifact expiry for
   review, the checks on the PR, and promotion. No runner waits for a person.
4. Dispatch **Hosted Controller promotion** with the phase, version and
   exact packet digest. It requires a successful original build and first
   attempt. It replays source qualification and reconstructs the packet.
   It checks the reviewed envelope and rehashes restored files before writing.
   For Linux the corresponding source must pass anonymous verification
   before binary publication. Subsequent phases must prove the earlier
   promotions and match the public assets. Never replace an existing asset.
5. If the key or any artifact is lost or expired, stop. New bytes or a new
   producer require a new packet and G2. On partial publication inspect the
   public state before a reviewed recovery. Never retry writes blindly.

## Operação em português

O build encerra após guardar os arquivos cifrados e os recibos por até sete
dias. A chave privada fica no ambiente protegido. Não a envie por mensagem.
Revise o pacote e registre o G2 exato em uma PR protegida. Depois execute
a promoção na main com a fase, a versão e o SHA-256 do pacote. A aprovação
vale apenas para aquele build. Se os arquivos expirarem, interrompa a
promoção. Linux vem primeiro, seguido por Windows e macOS, sem substituir
os arquivos já publicados.
