# Binaries come from published releases; no Controller/Gate source is rebuilt.
ARG RUNNER_BASE
FROM registry.k8s.io/kubectl:v1.35.0 AS kubectl
FROM ${RUNNER_BASE}
ARG ENGINE
ARG SOURCE_REVISION
ARG MODULE_REVISION=d0e4157e51a74a120e8a77da1945613f74d8ddf9
COPY --from=kubectl /bin/kubectl /usr/local/bin/kubectl
COPY --chmod=755 iac-policy-gate /usr/local/bin/iac-policy-gate
COPY --chown=10001:10001 --chmod=755 scripts /opt/policy/scripts
COPY --chown=10001:10001 policies /opt/policy/policies
COPY --chown=10001:10001 module /opt/policy/module
ENV IAC_ENGINE=${ENGINE} IACSTACK_SOURCE_REVISION=${MODULE_REVISION} IACSTACK_EXAMPLE_REVISION=${SOURCE_REVISION}
