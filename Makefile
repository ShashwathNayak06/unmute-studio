ROOT := $(CURDIR)
export PATH := $(ROOT)/.venv/bin:$(PATH)
COMPOSE = docker compose --env-file .env -f infra/compose.yaml
.PHONY: setup infra migrate api worker web test integration lint build beat
setup:
	python3.14 scripts/setup.py
	python3.14 -m venv .venv
	.venv/bin/python -m pip install -r apps/api/requirements.txt
	cd apps/web && npm ci
infra:
	$(COMPOSE) up -d --wait
	cd apps/api && python -m app.services.storage
migrate:
	cd apps/api && alembic upgrade head && alembic check
api:
	cd apps/api && uvicorn app.main:app --no-access-log --port 8000
worker:
	cd apps/api && celery -A app.tasks.worker:celery_app worker -Q interactive,media --concurrency 2 -l INFO
beat:
	cd apps/api && celery -A app.tasks.worker:celery_app beat -l INFO
web:
	cd apps/web && npm run dev
test:
	cd apps/api && pytest -q tests/unit
integration:
	cd apps/api && pytest -q tests/integration
lint:
	ruff check --config apps/api/pyproject.toml apps/api scripts
	ruff format --check --config apps/api/pyproject.toml apps/api scripts
	cd apps/web && npm run typecheck && npm run lint
build:
	cd apps/web && npm run build
