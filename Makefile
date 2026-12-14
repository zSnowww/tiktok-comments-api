.PHONY: install dev test lint fmt run docker

install:
	python3 -m venv .venv
	.venv/bin/pip install -e ".[dev]"
	.venv/bin/python -m playwright install chromium
	.venv/bin/python -m playwright install-deps firefox
	.venv/bin/python -m camoufox fetch

dev:
	.venv/bin/uvicorn tiktok_comments_api.main:app --reload --port 8087

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check src tests

fmt:
	.venv/bin/ruff check --fix src tests
	.venv/bin/ruff format src tests

run:
	.venv/bin/python -m tiktok_comments_api.main

docker:
	docker compose up -d --build
