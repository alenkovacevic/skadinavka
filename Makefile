PY := .venv/bin/python

.PHONY: setup pack test dev-api dev-web build serve

setup:            ## create venv, install Python and web dependencies
	python3 -m venv .venv
	$(PY) -m pip install -q -r backend/requirements.txt
	cd web && npm install

pack:             ## rebuild the dictionary pack from data/bs (writes packs/bs-N.json)
	$(PY) backend/tools/build_pack.py bs --strict

test:             ## engine + API tests, web type-check
	cd backend && ../$(PY) -m pytest -q tests
	cd web && npx tsc -b

dev-api:          ## API on :8000 with reload
	cd backend && ../.venv/bin/uvicorn api.main:app --reload --port 8000

dev-web:          ## Vite dev server on :5173, proxies /api to :8000
	cd web && npm run dev

build:            ## production frontend build into web/dist
	cd web && npm run build

serve: build      ## API + built frontend on :8000
	cd backend && ../.venv/bin/uvicorn api.main:app --port 8000
