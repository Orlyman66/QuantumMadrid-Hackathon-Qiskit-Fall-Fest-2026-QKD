# KME simulado = paquete ETSI 014 + QRNG proporcionado (raíz del repo), sin modificar.
FROM python:3.11-slim
WORKDIR /srv
COPY pyproject.toml MANIFEST.in README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
EXPOSE 22222
CMD ["qstart-https-service", "--host", "0.0.0.0", "--port", "22222"]
