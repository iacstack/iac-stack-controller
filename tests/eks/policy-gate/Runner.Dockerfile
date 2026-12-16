ARG BASE
FROM ${BASE}
COPY --chmod=0755 iac-policy-gate /usr/local/bin/iac-policy-gate
