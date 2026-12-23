# syntax=docker/dockerfile:1
#
# Duas imagens a partir do mesmo projeto:
#   --target pulso    só o pipeline (CLI `pulso`), para rodar à mão ou como tarefa em contêiner
#   --target airflow  Airflow com o pulso num ambiente virtual próprio, usado pela DAG
# Uso pelo compose.yaml; veja a seção "Docker e Airflow" do README.

ARG PYTHON_VERSION=3.12
ARG AIRFLOW_VERSION=3.4.1
ARG UV_VERSION=0.14

FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

# ---------------------------------------------------------------------------
# Pipeline: python slim + dependências travadas no uv.lock
# ---------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS pulso

COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/pulso-venv \
    PATH=/opt/pulso-venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    DO_NOT_TRACK=1

WORKDIR /opt/pulso-app
# Dependências primeiro: mudar o código não reinstala tudo.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY dbt ./dbt
# Instalação editável: o pacote acha dbt/ e data/ a partir de /opt/pulso-app.
RUN uv sync --frozen --no-dev

# Mesmo usuário da imagem do Airflow (uid 50000, grupo 0): os dois contêineres gravam nas
# mesmas pastas montadas (data/, dashboard/build/) e precisam conseguir sobrescrever os
# arquivos um do outro.
RUN useradd --create-home --uid 50000 --gid 0 pulso \
    && mkdir -p data dashboard/build \
    && chown -R pulso:0 data dashboard dbt \
    && chmod -R g+rwX data dashboard dbt
USER pulso

ENTRYPOINT ["pulso"]
CMD ["atualizar"]

# ---------------------------------------------------------------------------
# Airflow: o pulso fica fora do Python do Airflow (dbt e Airflow têm dependências
# incompatíveis); a DAG chama /opt/pulso-venv/bin/python via @task.external_python.
# ---------------------------------------------------------------------------
FROM apache/airflow:${AIRFLOW_VERSION}-python${PYTHON_VERSION} AS airflow

COPY --from=uv /uv /usr/local/bin/uv
USER root
RUN mkdir -p /opt/pulso-app /opt/pulso-venv && chown airflow:0 /opt/pulso-app /opt/pulso-venv
USER airflow

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/pulso-venv \
    PULSO_PYTHON=/opt/pulso-venv/bin/python \
    DO_NOT_TRACK=1

WORKDIR /opt/pulso-app
COPY --chown=airflow:0 pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project --python "$(command -v python)"
COPY --chown=airflow:0 src ./src
COPY --chown=airflow:0 dbt ./dbt
RUN uv sync --frozen --no-dev --python "$(command -v python)" \
    && mkdir -p data dashboard/build \
    && chmod -R g+rwX /opt/pulso-app

WORKDIR /opt/airflow
