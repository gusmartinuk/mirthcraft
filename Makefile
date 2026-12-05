.PHONY: install test lint info docker-build smoke-oielab smoke-mirthoss smoke-labs e2e-phase2 seed-mirthoss check

install:
	python3 -m venv .venv
	.venv/bin/pip install -U pip
	.venv/bin/pip install -e ".[dev]"

test:
	.venv/bin/pytest

lint:
	.venv/bin/ruff check src tests scripts
	.venv/bin/mypy

info:
	.venv/bin/mirthcraft info

docker-build:
	docker compose build

smoke-oielab:
	.venv/bin/python scripts/smoke_oielab.py

smoke-mirthoss:
	.venv/bin/python scripts/smoke_mirth_oss.py

smoke-labs: smoke-oielab smoke-mirthoss

e2e-phase2:
	.venv/bin/python scripts/e2e_phase2_oielab.py --strict

seed-mirthoss:
	.venv/bin/python scripts/seed_mirthoss.py

check: lint test
