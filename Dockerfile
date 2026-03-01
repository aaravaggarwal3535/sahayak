# ── Sahayak Backend — Docker Image ────────────────────────────────────
# Uses the official Microsoft Playwright Python image so that
# Chromium + all system dependencies are pre-installed.
# Platform: linux/amd64  (App Runner / ECS Fargate)

FROM mcr.microsoft.com/playwright/python:v1.40.0-jammy

WORKDIR /app

# ── Python dependencies ───────────────────────────────────────────────
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Playwright browsers are already baked into the base image.
# Run the install step so the Python package registers the path.
RUN playwright install chromium

# ── Application code ──────────────────────────────────────────────────
COPY sahayak/ ./sahayak/

# ── Runtime config ────────────────────────────────────────────────────
EXPOSE 8000

# Uvicorn: single worker is fine (stateless; LangGraph graph is module-level)
CMD ["uvicorn", "sahayak.server:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--workers", "1", \
     "--log-level", "info"]
