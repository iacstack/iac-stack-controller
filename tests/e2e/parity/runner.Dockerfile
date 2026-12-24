ARG LAB=local
FROM parity-e2e-runner-opentofu:${LAB} AS alternate
FROM openpolicyagent/opa:1.11.0-static AS policy
FROM parity-e2e-runner-terraform:${LAB}
USER root
COPY --from=alternate /usr/local/bin/tofu /usr/local/bin/tofu
COPY --from=policy /opa /usr/local/bin/opa
COPY website/static/examples/quickstart/module/main.tf /tmp/mirror/main.tf
RUN cd /tmp/mirror && terraform init -backend=false -input=false && \
    mkdir -p /plugins && cp -R .terraform/providers/registry.terraform.io /plugins/ && \
    cp -a /plugins/registry.terraform.io /plugins/registry.opentofu.org && \
    printf 'provider_installation {\n filesystem_mirror {\n path = "/plugins"\n }\n}\n' >/etc/fixture.tfrc
ENV TF_CLI_CONFIG_FILE=/etc/fixture.tfrc
COPY examples/composable-pipeline/scripts /runner/scripts
COPY examples/composable-pipeline/policy /runner/policy
COPY examples/tekton/execute.py /runner/execute.py
COPY tests/e2e/parity/interrupt.tf /runner/interrupt.tf
COPY tests/e2e/parity/overlay.py /runner/overlay.py
COPY --chown=10001:10001 tests/e2e/parity/source /runner/source
COPY --chmod=0555 tests/e2e/parity/check.py /iacstack-check
RUN cd /runner && python3 overlay.py
USER 10001:10001
