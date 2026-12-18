.PHONY: setup setup-server setup-web dev demo \
	lint lint-server lint-web \
	typecheck typecheck-server typecheck-web \
	test test-server test-web \
	e2e audit audit-server audit-web openapi \
	ci ci-full \
	profile migrate seed-synthetic seed-real train impact submit submit-sample verify-asof-sample verify-real backtest

setup: setup-server setup-web

setup-server:
	cd server && uv sync --locked

setup-web:
	cd web && pnpm install --frozen-lockfile

demo:
	cd web && pnpm demo

dev:
	@echo "Starting API on :8000 and web on :3000..."
	@bash -c 'trap "kill 0" EXIT; (cd server && uv run uvicorn app.main:app --reload --port 8000) & (cd web && pnpm dev --port 3000) & wait'

lint: lint-server lint-web

lint-server:
	cd server && uv run ruff check . ../scripts && uv run ruff format --check . ../scripts && uv run lint-imports && uv run python ../scripts/check_ci.py

lint-web:
	cd web && pnpm lint && pnpm exec prettier --check . && pnpm contrast

typecheck: typecheck-server typecheck-web

typecheck-server:
	cd server && uv run mypy app cli engine tests

typecheck-web:
	cd web && pnpm exec next typegen && pnpm exec tsc --noEmit

test: test-server test-web

test-server:
	cd server && uv run pytest

test-web:
	cd web && pnpm test

e2e:
	cd web && pnpm exec playwright test

audit: audit-server audit-web

audit-server:
	cd server && uv run pip-audit

audit-web:
	cd web && pnpm audit --audit-level high --prod

openapi:
	cd server && uv run python ../scripts/export_openapi.py --check

ci: lint typecheck test openapi audit

ci-full: ci e2e

# --- Stubs for later prompts (must fail non-zero until implemented) ---

profile:
	cd server && uv run python -m cli.profile

migrate:
	cd server && uv run alembic upgrade head

seed-synthetic:
	cd server && uv run python -m cli.seed_synthetic

seed-real:
	cd server && uv run python -m cli.seed_real

train:
	cd server && uv run python -m cli.train

impact:
	cd server && uv run python -m cli.impact

submit:
	cd server && uv run python -m cli.submit

submit-sample:
	cd server && uv run python -m cli.submit --sample

verify-asof-sample:
	cd server && uv run python ../scripts/verify_asof.py --sample

verify-real:
	cd server && uv run python -m cli.profile && uv run pytest tests_real/test_r1_real.py -v && uv run python ../data/raw/evaluate.py --submission ../reports/R1_predictions_dev.csv --truth ../data/raw/data/dev_truth.csv --out ../reports/r1_dev_score.json && uv run python ../scripts/validate_submission.py ../submission/R1_predictions.csv --store-master ../data/raw/data/store_master.csv && uv run python ../scripts/verify_asof.py

backtest:
	cd server && uv run python -m cli.backtest
