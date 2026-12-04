.PHONY: env infra-up infra-down infra-ps infra-logs setup-js setup-py setup db-migrate dev-api dev-web dev-py dev-worker test build

PYTHON ?= /opt/homebrew/opt/python@3.12/bin/python3.12
COMPOSE := docker compose --env-file .env -f infra/docker-compose.yml

env:
	@test -f .env || cp .env.example .env
	@echo ".env ready"

infra-up: env
	$(COMPOSE) up -d

infra-down:
	$(COMPOSE) down

infra-ps:
	$(COMPOSE) ps

infra-logs:
	$(COMPOSE) logs -f --tail=100

setup-js:
	yarn install
	yarn contracts:build
	yarn db:generate

setup-py:
	cd services/analytics && $(PYTHON) -m venv .venv && .venv/bin/pip install --upgrade pip && .venv/bin/pip install -e ".[dev]"

setup: env setup-js setup-py

db-migrate:
	yarn db:migrate

dev-api:
	yarn dev:api

dev-web:
	yarn dev:web

dev-py:
	cd services/analytics && .venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

dev-worker:
	cd services/analytics && .venv/bin/arq --watch app app.workers.worker.WorkerSettings

test:
	yarn contracts:typecheck
	yarn test:api
	cd services/analytics && .venv/bin/pytest -v

build:
	yarn build
