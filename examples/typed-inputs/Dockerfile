# Provide an existing local e2e-runner-terraform or e2e-runner-opentofu tag.
ARG RUNNER
FROM ${RUNNER}
COPY --chmod=0555 main.tf run.py /opt/typed/
USER 10001:10001
