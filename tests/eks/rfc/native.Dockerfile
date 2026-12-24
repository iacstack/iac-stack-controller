ARG BASE_IMAGE
FROM openpolicyagent/opa:1.11.0-static AS opa
FROM ${BASE_IMAGE}
ARG SOURCE_SHA
ENV SOURCE_SHA=$SOURCE_SHA PATH=/opt/checkov/bin:$PATH
USER root
COPY --from=opa /opa /usr/local/bin/opa
RUN apt-get update && apt-get install -y --no-install-recommends python3-venv \
    && python3 -m venv /opt/checkov && /opt/checkov/bin/pip install --no-cache-dir checkov==3.3.17 \
    && rm -rf /var/lib/apt/lists/*
COPY scripts/ /runner/scripts/
COPY policy/ /runner/policy/
COPY policy-gate/ /lab/policy-gate/
COPY execute.py forward.sh native_build.py policy_gate.py /runner/
COPY --chmod=0555 check.py /iacstack-check
# prepare-test copies these public fixture files under umask 077. Keep the staging
# directory private and grant only read/traverse in the derivative image.
RUN cd /runner && /usr/bin/python3 native_build.py \
    && find /runner /lab/policy-gate -type d -exec chmod 0555 {} + \
    && find /runner /lab/policy-gate -type f -exec chmod 0444 {} +
USER 10001:10001
RUN test -r /runner/execute.py && test -r /runner/scripts/helpers/backend.sh \
    && test -r /runner/policy/engine.rego && test -r /lab/policy-gate/evaluate.sh \
    && test -x /iacstack-check && test -x /usr/local/bin/iac-policy-gate \
    && test ! -w /runner/execute.py && python3 -c 'compile(open("/runner/execute.py").read(), "execute.py", "exec")'
