# Imagen del piloto: Python 3.12 + Java 17 + las versiones de requirements.txt.
# Corre igual en cualquier máquina (tu Mac, un servidor, la nube).
#
#   docker build -t piloto-medallon .
#   docker run --rm -v "$PWD/lakehouse:/app/lakehouse" \
#     -v ~/Developer/vigia-prueba/privado:/vigia/privado:ro -e VIGIA_PRIVADO=/vigia/privado \
#     piloto-medallon python pipeline.py
#
# Vigía queda afuera, en solo lectura (:ro). La clave de los seudónimos se pasa con
# -e CLAVE_SEUDONIMO=... o montando ~/.config/piloto-medallon; nunca va en la imagen.
FROM python:3.12-slim-bookworm

RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-17-jre-headless procps \
 && rm -rf /var/lib/apt/lists/*
# JAVA_HOME sin depender de la arquitectura (Intel o Apple Silicon).
RUN ln -s "$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")" /opt/java
ENV JAVA_HOME=/opt/java \
    PYTHONUNBUFFERED=1 \
    TZ=America/Argentina/Buenos_Aires

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Los scripts usan .venv/bin/python y .venv/bin/dbt: en la imagen, el Python del sistema.
RUN mkdir -p .venv/bin && ln -s "$(command -v python)" .venv/bin/python && ln -s "$(command -v dbt)" .venv/bin/dbt

# Sin permisos de administrador al correr.
RUN useradd --create-home piloto && chown -R piloto /app
USER piloto
CMD ["python", "estado.py"]
