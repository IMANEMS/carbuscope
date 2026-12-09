FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install ".[transformation,api]"
COPY dbt ./dbt
COPY deploiement/transformer.sh ./transformer.sh

# On ne tourne pas en administrateur.
USER nobody

ENTRYPOINT ["carbuscope"]
CMD ["collecte", "carburants"]
