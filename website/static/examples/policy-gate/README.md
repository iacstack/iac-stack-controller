# IaC Policy Gate learning example / Exemplo de aprendizado

Controller/runners v0.4.0; Gate v1.1.0; Linux/amd64. A complete, short reference with visible prepare → plan → evaluate-policy → review/deny/apply → verify steps. It uses native Argo approval, not the reinforced RFC-001 evidence profile. The module creates a real local Kubernetes ConfigMap; no AWS operation is performed.

Use the example revision printed in the English/Portuguese integration guide at https://iacstack.io/docs/tutorials/policy-gate/ or https://iacstack.io/pt-br/docs/tutorials/policy-gate/. Pass that immutable SHA explicitly when building from this download:

```bash
ENGINE=terraform # or opentofu
EXAMPLE_REVISION=REPLACE_WITH_THE_GUIDE_REVISION
IMAGE=iacstack-policy-example:$ENGINE
RUN=policy-gate-$(date -u +%Y%m%d%H%M%S)
bash build-runner.sh "$ENGINE" "$IMAGE" "$EXAMPLE_REVISION"
bash kind-example.sh up "$RUN" "$ENGINE" "$IMAGE" "$EXAMPLE_REVISION"
source "${TMPDIR:-/tmp}/iacstack-policy-examples-$(id -u)/$RUN/use.sh"
kubectl apply -f "$IACSTACK_EXAMPLE_DIR/stack.yaml"
kubectl iacstack status "policy-example-$ENGINE" -n platform-system -o json
# After exploring Allow, review/reject and Deny:
bash kind-example.sh down "$RUN"
```

The image builder does not push images. The setup refuses an existing run/cluster and uses an explicit kubeconfig. Use a disposable cluster; do not replace another installation's Helm values or permissions. The YAML is the source; render.py substitutes configuration only. Keep plans, state, kubeconfigs and credentials outside the website directory and Git.

Para acompanhar em português, abra o guia PT-BR acima. Escolha `terraform` ou `opentofu`, use o SHA imutável mostrado no guia e leia `workflow.yaml`. Criação com owner é Allow; atualização pede aprovação; owner vazio é Deny. O exemplo usa o gate nativo do Argo, com Reject como padrão. Ele não é segurança de produção. O guia separado de workflows seguros explica aprovação gerenciada, evidência imutável, vínculo de plano e RBAC.
