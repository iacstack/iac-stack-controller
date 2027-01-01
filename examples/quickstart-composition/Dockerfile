# SPDX-License-Identifier: Apache-2.0
FROM ghcr.io/iacstack/iacstack-runner-terraform:v0.9.1
ENV TERRAFORM_VERSION=1.17.3
RUN python3 /usr/share/iacstack/runtime.py prepare terraform /tmp/toolchain \
 && python3 /usr/share/iacstack/runtime.py verify terraform /tmp/toolchain
ENV PATH="/tmp/toolchain/payload/bin:${PATH}"
RUN terraform version
