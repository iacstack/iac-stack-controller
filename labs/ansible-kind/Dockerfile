ARG RELEASE=v0.2.0
FROM ghcr.io/iacstack/iacstack-runner-opentofu:${RELEASE} AS contract
FROM python:3.12.12-slim
RUN python -m pip install --no-cache-dir ansible-core==2.19.5 \
    && python -m pip check
COPY --from=contract /usr/local/bin/iacstack /usr/local/bin/iacstack
COPY playbook.yaml project_inputs.py /lab/
COPY run-workflow.sh /lab/run-workflow.sh
ENV HOME=/tmp PYTHONUNBUFFERED=1 ANSIBLE_NOCOLOR=1
USER 10001:10001
