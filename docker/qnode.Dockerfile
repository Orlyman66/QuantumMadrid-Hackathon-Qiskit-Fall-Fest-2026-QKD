# Imagen única para node-a/node-b (qnode-node) y para los KMEs BB84 (qnode-kme).
FROM python:3.11-slim
ARG EXTRAS=""
WORKDIR /srv
COPY qnode/pyproject.toml ./
COPY qnode/src ./src
RUN pip install --no-cache-dir ".${EXTRAS:+[$EXTRAS]}"
EXPOSE 8443
