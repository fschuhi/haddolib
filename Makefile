# haddolib -- Makefile
#
# Cross-platform: macOS (native .venv) and Windows (native .venv-win, run from an
# MSYS2 / Git-Bash shell). GNU make sets OS=Windows_NT on Windows -- including
# inside MSYS2 -- so the block below flips only the things that actually differ:
# the venv dir, its bin/Scripts subdir, the Python launcher, and the reqs file;
# and SIDE, the terminal make runs in: vm (Git Bash in the VM) or mac.
#
# All targets and recipes are shared; coreutils (touch/rm/find/grep/awk) come
# from the POSIX shell on both sides.
#
# Note: on Windows, PYTHON = `py -3` so the venv is built by NATIVE Windows
# Python (required for PyXLL), not MSYS2's python. Override if needed, e.g.:
#   make setup PYTHON=python

# --- OS-specific variables ---
ifeq ($(OS),Windows_NT)
    VENV_DIR     = .venv-win
    VENV_BIN     = $(VENV_DIR)/Scripts
    PYTHON       = py -3
    REQUIREMENTS = requirements-win.txt
    SIDE         = vm
else
    VENV_DIR     = .venv
    VENV_BIN     = $(VENV_DIR)/bin
    PYTHON       = python3
    REQUIREMENTS = requirements.txt
    SIDE         = mac
endif

# --- Derived variables (shared) ---
VENV_ACTIVATE = $(VENV_BIN)/activate
ACTIVATE      = . $(VENV_ACTIVATE)
PIP           = $(ACTIVATE) && pip
RUN           = $(ACTIVATE) && python
SETUP_STAMP   = $(VENV_DIR)/.setup_stamp

# --- Phony targets ---
.PHONY: all setup
.PHONY: test test-verbose
.PHONY: patch commit-hash
.PHONY: clean help
.PHONY: vm-only mac-only
.PHONY: showtree gentree filesdump filesdump-detailed
.PHONY: bootstrap backup snapshot isbndb-lookup isbndb-search isbndb-query photo-analysis pdf-lst-to-queries isbndb-synopsis isbndb-synopsis-isbn13 scan-lookup
.PHONY: serve deploy-server copy-media push pull sync

all: setup

# --- Which terminal a target runs in ---
# A target that runs only in one terminal lists vm-only or mac-only as its FIRST
# prerequisite. In the other terminal the guard stops it before anything else
# runs (no backup, no venv setup) and says where it belongs. make help reads the
# same prerequisites to list only the targets for this terminal. Targets without
# a guard run in both terminals.
vm-only:
	@test "$(SIDE)" = vm || { echo "make $(MAKECMDGOALS) runs in the VM terminal (Git Bash), not in the Mac terminal."; exit 1; }

mac-only:
	@test "$(SIDE)" = mac || { echo "make $(MAKECMDGOALS) runs in the Mac terminal, not in the VM terminal (Git Bash)."; exit 1; }

# --- Virtual Environment & Setup ---

$(VENV_ACTIVATE):
	$(PYTHON) -m venv $(VENV_DIR)

$(SETUP_STAMP): $(VENV_ACTIVATE) $(REQUIREMENTS) pyproject.toml
	@echo "--- Installing dependencies ($(REQUIREMENTS)) ---"
	$(PIP) install -r $(REQUIREMENTS)
	@echo "--- Installing project in editable mode ---"
	$(PIP) install -e .
	@echo "--- Setup complete ---"
	@touch $(SETUP_STAMP)

setup: $(SETUP_STAMP) ## Create venv and install dependencies

# --- Testing ---

test: $(SETUP_STAMP) ## Run all tests (quiet mode)
	$(RUN) -m pytest -q

test-verbose: $(SETUP_STAMP) ## Run tests with verbose output
	$(RUN) -m pytest -v -s

# --- Tools ---

bootstrap: vm-only $(SETUP_STAMP) ## Initialize/reset haddolib.db in the VM (interactive)
	$(RUN) tools/bootstrap_db.py --url "$(NAS_URL)"

backup: vm-only $(SETUP_STAMP) ## Safely back up haddolib.db in the VM to configured shares
	$(RUN) tools/backup_db.py --dest /y/Projects/haddolib/bak --dest /x/SQLite-bak/haddolib

snapshot: vm-only $(SETUP_STAMP) ## Write full catalogue to data/import/YYYYMMDD_HHMMSS_snapshot.xlsx
	$(RUN) tools/write_snapshot.py

isbndb-lookup: $(SETUP_STAMP) ## Look up list of ISBN13s (only!) via ISBNdb, generates csv
	$(RUN) scripts/isbndb_lookup.py $(ARGS)

isbndb-search: $(SETUP_STAMP) ## Use ISBNdb search repeatedly on passed list, generates csv
	$(RUN) scripts/isbndb_search.py $(ARGS)

isbndb-query: $(SETUP_STAMP) ## Search one query, return csv with all editions
	$(RUN) scripts/isbndb_query.py $(ARGS)

photo-analysis: mac-only $(SETUP_STAMP) ## Analyse book cover photos via VLM (ARGS="path/to/photos.csv")
	$(RUN) scripts/photo_analysis.py $(ARGS)

pdf-lst-to-queries: mac-only $(SETUP_STAMP) ## Convert a *.lst of PDF filenames into an ISBNdb query CSV
	$(RUN) scripts/pdf_lst_to_queries.py -i data/input/pdfs.lst -o data/output/pdfs_query.csv $(ARGS)

isbndb-synopsis: mac-only $(SETUP_STAMP) ## Fetch synopses for pdf-annotations PDFs (ARGS to override, or add --force)
	$(RUN) scripts/isbndb_synopsis.py -i data/output/pdfs_query.csv -o data/output/pdfs_query_result.csv --synopses-dir ~/Obsidian/Papers/Collection/Synopses $(ARGS)

isbndb-synopsis-isbn13: mac-only $(SETUP_STAMP) ## Fetch synopses of all ISBNdb books in the newest snapshot (ARGS: -i FILE, --force)
	$(RUN) scripts/isbndb_synopsis_isbn13.py $(ARGS)

scan-lookup: mac-only $(SETUP_STAMP) ## Scan sheet -> lookup sheet via ISBNdb (ARGS="-i data/input/<name>.xlsx")
	$(RUN) scripts/scan_lookup.py $(ARGS)

# --- haddoapp ---
# The folder of haddoapp on the Mac. Its data/haddolib-copy.db is what make serve works
# on, never haddolib.db in the VM.
# Override the folder on the command line, e.g.  make serve APP_DIR=~/Projects/haddoapp
APP_DIR ?= ../haddoapp

# --- server.py on the Mac ---
# Runs server.py on the Mac at http://localhost:8000 (/docs lists the endpoints),
# against haddolib-copy.db on the Mac and data/synopses/.
# Stop it with Ctrl+C.
serve: mac-only $(SETUP_STAMP) ## Run server.py on the Mac at http://localhost:8000 (APP_DIR=...)
	@test -f "$(APP_DIR)/data/haddolib-copy.db" || { echo "Not found: $(APP_DIR)/data/haddolib-copy.db - copy haddolib.db from the VM there, or pass APP_DIR=..."; exit 1; }
	HADDOLIB_DB="$(APP_DIR)/data/haddolib-copy.db" HADDOLIB_SYNOPSES=data/synopses \
		$(RUN) -m uvicorn --factory haddolib.server:app_from_environment --port 8000

# Copies what the Docker image of server.py on the NAS is built from to the NAS (on the Mac,
# with the shared folder docker open in the Finder): Dockerfile, compose.yaml,
# requirements-server.txt, src/haddolib/ and nginx/ (haddoapp's nginx config). Container Manager builds the image
# there. rsync copies only what changed, so running it again is safe; nothing on
# the NAS is deleted.
NAS_SERVER ?= /Volumes/docker/haddolib/server
SERVER_FILES = Dockerfile compose.yaml requirements-server.txt

deploy-server: mac-only ## Copy the files of server.py and nginx to the NAS (NAS_SERVER=...)
	@test -d "$(NAS_SERVER)" || { echo "NAS not connected, or no folder haddolib/server: open docker in the Finder ($(NAS_SERVER) not found)"; exit 1; }
	@echo "--- Copying the files of server.py and nginx -> $(NAS_SERVER) ---"
	rsync -rt $(SERVER_FILES) "$(NAS_SERVER)/"
	rsync -rt --exclude __pycache__ --exclude '*.egg-info' src "$(NAS_SERVER)/"
	rsync -rt nginx "$(NAS_SERVER)/"
	@echo "--- Checking that every file arrived unchanged ---"
	@for file in $(SERVER_FILES) $$(find src/haddolib -type f -not -path '*/__pycache__/*') $$(find nginx -type f); do \
		cmp -s "$$file" "$(NAS_SERVER)/$$file" || { echo "Not arrived: $$file - run make deploy-server again"; exit 1; }; \
	done
	@echo "Copied to $(NAS_SERVER). Rebuild the project in Container Manager."

# --- Media to the NAS (on the Mac) ---
# Copies the media -- data/covers/, data/photos/ and data/synopses/ -- to the
# haddolib folder on the NAS (with the shared folder docker open in the Finder),
# where nginx and server.py on the NAS read them. rsync copies only what is new or
# changed: a file whose size and modification time match the one on the NAS is
# skipped. Nothing on the NAS is deleted. During big copies, no Finder window may
# be open on a destination folder.
# Comparing takes time even when nothing is copied: through the mounted share,
# rsync asks the NAS about every file separately.
# The shell shows how many files were copied per folder; their names go to the end
# of COPY_MEDIA_LOG, below a line with the time of the run (like pull.log).
# For new books: run it before make sync in the VM.
NAS_HADDOLIB ?= /Volumes/docker/haddolib
COPY_MEDIA_LOG = data/output/copy-media.log

copy-media: mac-only ## Copy covers, photos and synopses to the NAS (NAS_HADDOLIB=...)
	@test -d "$(NAS_HADDOLIB)" || { echo "NAS not connected, or no folder haddolib: open docker in the Finder ($(NAS_HADDOLIB) not found)"; exit 1; }
	@mkdir -p "$$(dirname "$(COPY_MEDIA_LOG)")"
	@echo "Copy $$(date '+%Y-%m-%dT%H:%M:%S%z'):" >> "$(COPY_MEDIA_LOG)"
	@copied_list=$$(mktemp); \
	for folder in covers photos synopses; do \
		test -d "data/$$folder" || { echo "Not found: data/$$folder"; rm -f "$$copied_list"; exit 1; }; \
		echo "--- $$folder: comparing $$(find "data/$$folder" -type f | wc -l | tr -d ' ') files with the NAS (this can take a minute) ---"; \
		rsync -rt --out-format='%n' "data/$$folder/" "$(NAS_HADDOLIB)/$$folder/" > "$$copied_list"; \
		status=$$?; \
		copied=$$(grep -v '/$$' "$$copied_list" | grep -c .); \
		echo "  $$folder, $$copied copied:" >> "$(COPY_MEDIA_LOG)"; \
		grep -v '/$$' "$$copied_list" | sed 's/^/    /' >> "$(COPY_MEDIA_LOG)"; \
		if [ $$status -ne 0 ]; then \
			echo "  $$folder: rsync failed" >> "$(COPY_MEDIA_LOG)"; \
			echo "rsync failed for $$folder after $$copied file(s) - run make copy-media again"; \
			rm -f "$$copied_list"; exit 1; \
		fi; \
		echo "$$folder: $$copied copied"; \
	done; \
	rm -f "$$copied_list"
	@echo "Copied media to $(NAS_HADDOLIB). File names: $(COPY_MEDIA_LOG)"

# --- Push (in the VM) ---
# Sends haddolib.db in the VM to server.py on the NAS, which puts it in place of
# haddolib.db on the NAS (PUT /api/database). make backup runs first; if it fails,
# nothing is sent. NAS_URL is server.py on the NAS itself (port 8081), not nginx (8080):
# nginx refuses uploads over 1 MB. Override it on the command line, e.g.
#   make push NAS_URL=http://192.168.178.137:8081
NAS_URL ?= http://192.168.178.137:8081

push: vm-only $(SETUP_STAMP) backup ## Back up haddolib.db in the VM, then send it to server.py on the NAS (NAS_URL=...)
	$(RUN) tools/push_db.py --url "$(NAS_URL)"

# --- Pull (in the VM) ---
# Applies the tag changes made through server.py on the NAS (tag_log.db on the NAS)
# to haddolib.db in the VM, all or none; then tells server.py on the NAS how far it got.
# make backup runs first; if it fails, nothing is changed. Same NAS_URL as push.
pull: vm-only $(SETUP_STAMP) backup ## Back up haddolib.db in the VM, then apply the tag changes from the NAS to it (NAS_URL=...)
	$(RUN) tools/pull_db.py --url "$(NAS_URL)"

# --- Sync (in the VM) ---
# The daily way: pull, then push. make backup runs once, first. make stops at
# the first recipe line that fails, so the push runs only if the pull worked
# ("Nothing to pull" counts as worked). Same NAS_URL as push and pull.
sync: vm-only $(SETUP_STAMP) backup ## Back up haddolib.db in the VM, pull the tag changes from the NAS, then push haddolib.db to it (NAS_URL=...)
	$(RUN) tools/pull_db.py --url "$(NAS_URL)"
	$(RUN) tools/push_db.py --url "$(NAS_URL)"

# --- Utilities ---

clean: ## Remove venv, cache, and tmp files
	rm -rf $(VENV_DIR) .pytest_cache tmp
	find . -name "__pycache__" -type d -prune -exec rm -rf {} +
	find . -name "*.egg-info" -type d -prune -exec rm -rf {} +

# Leaves out the targets whose prerequisites name the other terminal's guard.
help: ## Show this help message (only the targets for this terminal)
	@echo "You are in the $(if $(filter vm,$(SIDE)),VM terminal (Git Bash),Mac terminal)."
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | grep -v -E '^[a-zA-Z0-9_-]+:[^#]*$(if $(filter vm,$(SIDE)),mac-only,vm-only)' | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# --- Collaboration ---
patch: ## Apply all *.patch files in the repo root, then move them to tmp/applied-patches/
	@ls *.patch >/dev/null 2>&1 || { echo "No *.patch files in the repo root"; exit 1; }
	git apply --check *.patch
	git apply *.patch
	@mkdir -p tmp/applied-patches
	mv *.patch tmp/applied-patches/

commit-hash: mac-only ## Copy the current commit hash to the clipboard, for the start of a session
	@printf 'Commit hash: `%s`' "$$(git rev-parse --short HEAD)" | pbcopy
	@echo "Commit hash copied to clipboard"

# --- Project Documentation ---

showtree: mac-only ## Show project directory structure (needs `tree`; mac-side)
	@tree -I ".venv|.venv-win|__pycache__|tmp|*.egg-info|.git|*.jpg|*_rejected.*|bak|*-private" -L 3

gentree: mac-only ## Save tree to tmp/project_tree.txt (needs `tree`; mac-side)
	@mkdir -p tmp
	@tree -I ".venv|.venv-win|__pycache__|tmp|*.egg-info|.git|*.jpg|*_rejected.*|bak|*-private" > tmp/project_tree.txt
	@echo "Project tree saved to tmp/project_tree.txt"

filesdump: mac-only gentree ## Create context dump for LLMs
	@echo "--- Generating filesdump ---"
	$(RUN) tools/concat_files.py manifest.lst > tmp/filesdump.txt
	@echo "Filesdump created at tmp/filesdump.txt"

filesdump-detailed: mac-only gentree ## Create context dump for LLMs with per-file size details
	@echo "--- Generating filesdump ---"
	$(RUN) tools/concat_files.py --detailed --sort manifest.lst > tmp/filesdump.txt
	@echo "Filesdump created at tmp/filesdump.txt"
