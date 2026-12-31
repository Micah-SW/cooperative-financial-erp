# ==============================================================================
# Stage 1: Builder
# ==============================================================================
FROM python:3.15-slim AS builder

WORKDIR /build


RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY pyproject.toml .

# Install production dependencies only (no dev dependencies)
RUN --mount=type=cache,target=/root/.cache/pip \
    python -c "import tomllib; print(chr(10).join(tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']))" > runtime.txt && \
    pip install --timeout 150 --retries 5 --only-binary=:all: -r runtime.txt

# ==============================================================================
# Stage 2: Runtime
# ==============================================================================
FROM python:3.15-slim AS runtime

WORKDIR /app



# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
ENV PYTHONDONTWRITEBYTECODE=1

# Create non-root user and group
RUN groupadd -g 1000 coop && \
    useradd -u 1000 -g coop -s /bin/sh -d /app coop

# Copy application source code and entrypoint
COPY . .

# Ensure entrypoint is executable and owned by coop
RUN mkdir -p /app/storage && chmod +x /app/docker-entrypoint.sh && \
    chown -R coop:coop /app

USER coop

EXPOSE 8000

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
