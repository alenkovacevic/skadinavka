PY := .venv/bin/python

.PHONY: setup pack test dev-api dev-web build serve bank sources lexicon

CLARIN := https://www.clarin.si/repository/xmlui/bitstream/handle/11356
HUNSPELL_BS := https://raw.githubusercontent.com/ebukva/bs_BA/master

setup:            ## create venv, install Python and web dependencies
	python3 -m venv .venv
	$(PY) -m pip install -q -r backend/requirements.txt
	cd web && npm install

pack:             ## rebuild the dictionary pack from data/bs (writes backend/packs/bs-N.json)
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

PER_KEY ?= 5
bank:             ## fill the ready-puzzle bank; set DATABASE_URL to fill production (PER_KEY=5)
	cd backend && ../$(PY) -m api.bank --per-key $(PER_KEY)

sources:          ## download open word sources into data/sources (~2.1 GB, gitignored)
	mkdir -p data/sources/hrlex data/sources/srlex data/sources/hunspell_bs data/sources/bswac
	curl -sL -o data/sources/hrlex/hrLex_v1.3.gz "$(CLARIN)/1232/hrLex_v1.3.gz?sequence=1&isAllowed=y"
	curl -sL -o data/sources/srlex/srLex_v1.3.gz "$(CLARIN)/1233/srLex_v1.3.gz?sequence=3&isAllowed=y"
	curl -sL -o data/sources/hunspell_bs/bs_BA.dic "$(HUNSPELL_BS)/bs_BA.dic"
	curl -sL -o data/sources/hunspell_bs/bs_BA.aff "$(HUNSPELL_BS)/bs_BA.aff"
	curl -sL -o data/sources/hunspell_bs/license.txt "$(HUNSPELL_BS)/license.txt"
	curl -sL -o data/sources/bswac/bsWaC1.1.01.xml.gz "$(CLARIN)/1062/bsWaC1.1.01.xml.gz?sequence=3&isAllowed=y"
	curl -sL -o data/sources/bswac/bsWaC1.1.02.xml.gz "$(CLARIN)/1062/bsWaC1.1.02.xml.gz?sequence=4&isAllowed=y"
	curl -sL -o data/sources/bswac/bsWaC1.1.03.xml.gz "$(CLARIN)/1062/bsWaC1.1.03.xml.gz?sequence=5&isAllowed=y"

lexicon:          ## build data/bs/lexicon.tsv (Bosnian answer candidates) from data/sources
	$(PY) backend/tools/count_bswac.py
	$(PY) backend/tools/import_lexicon.py
