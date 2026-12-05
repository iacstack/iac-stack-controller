# Aceite no Kind: alpha.2 → candidata alpha.3

**Resultado em 5 de dezembro de 2026: aprovado em Terraform e OpenTofu.**

- Versão de origem: chart OCI publicado `0.1.0-alpha.2` e imagens publicadas correspondentes, código `ecf1e127ec9e5f75641412714669f9151795d7f9`.
- Candidata: `742b47fdb6d914fa2630e3092144d3b10f3e592d`; imagens construídas localmente no CI e chart empacotado como `0.1.0-alpha.3`, sem publicação.
- [Execução aprovada](https://github.com/iacstack/iac-stack-controller/actions/runs/47487762497): [Terraform](https://github.com/iacstack/iac-stack-controller/actions/runs/47487762497/job/145573266251) · [OpenTofu](https://github.com/iacstack/iac-stack-controller/actions/runs/47487762497/job/145573266493).
- [Workflow com os passos exatos](../../.github/workflows/alpha3-kind-upgrade.yml).

| Verificação | Terraform | OpenTofu |
|---|---|---|
| Alpha.2 instalada, stack aplicada e state persistido no backend Kubernetes | PASS | PASS |
| CRD de IaCStack atualizada sem mudar o UID; CRD de aprovação estabelecida | PASS | PASS |
| Upgrade do chart sem recriar IaCStack ou ConfigMap, alterar state ou disparar outro workflow na janela observada | PASS | PASS |
| Alteração intencional após o upgrade aplicada no mesmo ConfigMap pelo runner candidato | PASS | PASS |
| Cluster Kind descartável removido | PASS | PASS |

## Ordem validada

1. Instalar a alpha.2 publicada e deixar uma stack de exemplo reconciliar. Registrar UIDs, IDs dos workflows e hash do state, sem divulgar o state.
2. Empacotar o chart candidato. Verificar que `iacstacks.iacstack.io` existe e que o Helm é um dos gerenciadores registrados (`kubectl get crd iacstacks.iacstack.io -o json --show-managed-fields`).
3. Rodar o dry-run de servidor das duas CRDs, com os mesmos parâmetros de aplicação. No lab, a migração da CRD existente transferiu propriedade do campo em conflito apenas para `iacstacks.iacstack.io`. A CRD nova de aprovação não precisou de `--force-conflicts`.
4. Aplicar as duas CRDs sem deletá-las, aguardar `Established` e verificar que o UID original permaneceu. Só então rodar `helm upgrade ... --skip-crds --wait`, apontando para o chart e as imagens da candidata.
5. Conferir os recursos e o state sem alterar a stack; depois mudar a entrada de propósito e confirmar a reconciliação no mesmo recurso.

O [teste inicial da migração](https://github.com/iacstack/iac-stack-controller/actions/runs/47486325718) expôs o conflito em `.spec.versions` com o gerenciador `helm`. O caminho aprovado foi uma migração explícita do schema antes do Helm upgrade, não um Helm upgrade isolado. O comando de transferência do workflow se aplica à CRD conhecida, com os pré-requisitos do lab; não aplique a opção às cegas a um cluster com outro gerenciador de CRDs.

Este teste prova a atualização do controller, chart e CRDs e a reconciliação da stack existente no Kind. Não prova upgrade em EKS, instalação limpa da alpha.3, jornada pelo navegador ou aprovação via CLI durante o upgrade.
