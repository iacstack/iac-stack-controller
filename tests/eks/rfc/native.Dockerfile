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
RUN cd /runner && /usr/bin/python3 native_build.py
USER 10001:10001
