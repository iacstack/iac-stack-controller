FROM python:3.12-slim
RUN pip install --no-cache-dir 'moto[server]==5.1.15'
USER 10001:10001
ENTRYPOINT ["moto_server"]
