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

# Build Docker image
docker-build:
    docker build -t yt-shorts-proxy .

# Run Docker container for local testing
docker-run:
    docker run --rm -d --name yt-test -p 8080:8080 yt-shorts-proxy
    @echo "Running at http://localhost:8080"
    @echo "Stop with: docker stop yt-test"
