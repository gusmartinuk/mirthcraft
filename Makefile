.PHONY: install test lint info docker-build smoke-oielab smoke-mirthoss smoke-labs e2e-phase2 e2e-mirthoss e2e-mirthoss-mllp seed-mirthoss seed-mirthoss-mllp check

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

e2e-mirthoss:
	.venv/bin/python scripts/seed_mirthoss.py --strict
	.venv/bin/python scripts/e2e_mirthoss_pull.py --strict

e2e-mirthoss-mllp:
	.venv/bin/python scripts/e2e_mirthoss_mllp.py --strict

seed-mirthoss:
	.venv/bin/python scripts/seed_mirthoss.py

seed-mirthoss-mllp:
	.venv/bin/python scripts/seed_mirthoss_mllp.py

check: lint test
