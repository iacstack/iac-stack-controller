FROM python:3.12.12-slim-bookworm
COPY --chmod=0555 probe.py /iacstack-check
USER 10001:10001
ENTRYPOINT ["/iacstack-check"]
