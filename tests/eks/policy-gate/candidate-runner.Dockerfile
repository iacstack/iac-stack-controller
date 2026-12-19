# Lab fixture only: never a release artifact.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}
COPY --chmod=0755 iac-policy-gate /usr/local/bin/iac-policy-gate
COPY third-party/ /usr/share/licenses/iacstack/policy-gate/
