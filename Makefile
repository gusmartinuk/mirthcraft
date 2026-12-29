.PHONY: install test lint info docker-build smoke-oielab smoke-oielab-db smoke-mirthoss smoke-bridgelink smoke-labs e2e-phase2 e2e-mirthoss e2e-mirthoss-mllp e2e-code-templates seed-mirthoss seed-mirthoss-mllp seed-code-templates seed-demo record-demo check verify-onboarding mirthoss-admin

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

smoke-oielab-db:
	.venv/bin/python scripts/smoke_oielab_db.py

smoke-mirthoss:
	.venv/bin/python scripts/smoke_mirth_oss.py

smoke-bridgelink:
	.venv/bin/python scripts/smoke_bridgelink.py

smoke-labs: smoke-oielab smoke-oielab-db smoke-mirthoss smoke-bridgelink

e2e-phase2:
	.venv/bin/python scripts/e2e_phase2_oielab.py --strict

e2e-mirthoss:
	.venv/bin/python scripts/seed_mirthoss.py --strict
	.venv/bin/python scripts/e2e_mirthoss_pull.py --strict

e2e-mirthoss-mllp:
	.venv/bin/python scripts/e2e_mirthoss_mllp.py --strict

seed-mirthoss:
	.venv/bin/python scripts/seed_mirthoss.py

# Java Admin without IcedTea/javaws (filesystem jars + OpenJFX). First run: make mirthoss-admin SYNC=1
mirthoss-admin:
	labs/mirthoss/scripts/launch-admin.sh $(if $(SYNC),--sync,)

seed-mirthoss-mllp:
	.venv/bin/python scripts/seed_mirthoss_mllp.py

seed-code-templates:
	.venv/bin/python scripts/seed_code_templates.py

e2e-code-templates:
	.venv/bin/python scripts/e2e_code_templates.py --strict

check: lint test

verify-onboarding:
	.venv/bin/python scripts/verify_wheel_onboarding.py

# OPS-012 live OBS prep (requires sibling oielab up). EMPTY=1 clears channels/ first.
seed-demo:
	.venv/bin/python scripts/seed_demo.py $(if $(EMPTY),--empty-channels,)

# MC-105: offline CLI GIF → docs/assets/mirthcraft-demo.gif (vhs + ttyd under .tools/)
record-demo:
	bash scripts/record_demo.sh
