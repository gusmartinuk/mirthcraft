.PHONY: install test lint info docker-build

install:
	python3 -m venv .venv
	.venv/bin/pip install -U pip
	.venv/bin/pip install -e ".[dev]"

test:
	.venv/bin/pytest

lint:
	.venv/bin/ruff check src tests
	.venv/bin/mypy src/mirthcraft tests

info:
	.venv/bin/mirthcraft info

docker-build:
	docker compose build
