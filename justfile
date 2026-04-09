default:
    @just --list

# Run all tests
test:
    uv run pytest tests/ -v

# Run a specific test pattern
test-k pattern:
    uv run pytest tests/ -k "{{pattern}}" -v

# Run the service locally — DB stored in ./data/ (gitignored)
run:
    mkdir -p data && DB_PATH=./data/cache.db uv run python app.py

# Lint
lint:
    uv run ruff check .

# Format
fmt:
    uv run ruff format .

# Lint + format check (CI)
check:
    uv run ruff check .
    uv run ruff format --check .

# Open a PR from the current branch into main on Forgejo
pr:
    @echo "Open in browser:"
    @echo "  https://forgejo.patilla.es/patillacode/yt-shorts-proxy/compare/main...$(git branch --show-current)"

# Create a git tag and push it to trigger the CI release build
# Usage: just release v0.1.0
release version:
    #!/usr/bin/env bash
    set -euo pipefail
    if [[ "{{ version }}" != v* ]]; then
        echo "Error: version must start with 'v' (e.g. just release v0.1.0)"
        exit 1
    fi
    if [[ "$(git branch --show-current)" != "main" ]]; then
        echo "Error: you must be on the main branch to release"
        exit 1
    fi
    git fetch origin main
    if ! git diff --quiet HEAD origin/main; then
        echo "Error: local main is not up to date with origin/main — run git pull"
        exit 1
    fi
    if ! git diff --quiet; then
        echo "Error: working tree has uncommitted changes"
        exit 1
    fi
    if git tag | grep -q "^{{ version }}$"; then
        echo "Error: tag {{ version }} already exists"
        exit 1
    fi
    git tag "{{ version }}"
    git push origin "{{ version }}"
    echo ""
    echo "Tag {{ version }} pushed. CI will build and publish the Docker image."
    echo ""
    echo "Create the release on Forgejo:"
    echo "  https://forgejo.patilla.es/patillacode/yt-shorts-proxy/releases/new?tag={{ version }}"

# Build Docker image
docker-build:
    docker build -t yt-shorts-proxy .

# Run Docker container for local testing
docker-run:
    docker run --rm -d --name yt-test -p 8080:8080 yt-shorts-proxy
    @echo "Running at http://localhost:8080"
    @echo "Stop with: docker stop yt-test"
