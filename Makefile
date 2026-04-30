.PHONY: setup api appi kill-api frontend frontend-install frontend-build doctor doctor-strict test help

setup: ## Install Python dependencies
	uv sync --extra dev

frontend-install: ## Install frontend dependencies
	cd frontend && npm install

kill-api: ## Kill any process listening on the configured backend port (default 8000)
	@PORT=$$(grep -E '^VESSIA_PORT=' .env 2>/dev/null | cut -d= -f2 | tr -d '\r'); \
	if [ -z "$$PORT" ]; then \
	  PORT=$$(grep -E '^VOXA_PORT=' .env 2>/dev/null | cut -d= -f2 | tr -d '\r'); \
	fi; \
	PORT=$${PORT:-8000}; \
	PID=$$(lsof -ti:$$PORT -sTCP:LISTEN 2>/dev/null); \
	if [ -n "$$PID" ]; then \
	  echo "Killing stale backend on port $$PORT (PID $$PID)"; \
	  kill $$PID 2>/dev/null || true; \
	  sleep 1; \
	fi

api: kill-api ## Run the FastAPI backend (kills any existing instance first)
	.venv/bin/python main.py

appi: api ## Alias for api (common typo)

frontend: ## Run the Vite frontend
	cd frontend && npm run dev

frontend-build: ## Build the frontend
	cd frontend && npm run build

doctor: ## Check local services and optional connectors
	.venv/bin/python scripts/doctor.py

doctor-strict: ## Check local services and return non-zero on failures
	.venv/bin/python scripts/doctor.py --strict

test: ## Run backend tests
	.venv/bin/python -m pytest

help:
	@awk 'BEGIN {FS = ":.*##"} /^[a-zA-Z_-]+:.*##/ {printf "%-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
