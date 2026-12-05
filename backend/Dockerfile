# Recipe for the backend's Docker image: everything the API needs to run,
# packed into one box that runs the same on any machine (your Mac, Render...).
#
# Build and run it from the backend/ folder:
#   docker build -t music-store-api .
#   docker run --rm --env-file .env -p 8000:8000 music-store-api
# Then open http://localhost:8000/api/health

# 1. Start from an official image that already has Python 3.11 installed
#    ("slim" = a small Linux without extras we don't need).
FROM python:3.11-slim

# 2. Python settings for servers:
#    - don't write .pyc cache files (nothing to reuse in a fresh container)
#    - print logs straight away instead of buffering them, so they show up
#      in the host's log viewer immediately
#    - pip: don't keep a download cache (smaller image), no update nagging
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# 3. All following commands run inside /app in the image.
WORKDIR /app

# 4. Install the Python packages first, on their own. Docker saves each step
#    as a "layer" and reuses it while its inputs are unchanged, so editing
#    code later doesn't reinstall every package (much faster rebuilds).
COPY requirements.txt .
RUN pip install -r requirements.txt

# 5. Copy the code (and chinook.db). .dockerignore keeps out .env, .venv,
#    memory.db and other files that must not be inside the image.
COPY . .

# 6. Don't run as "root" (the all-powerful admin user): if someone ever broke
#    into the app, they'd only have this limited user's rights. It owns /app
#    so it can write memory.db there.
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

# 7. Documents the port the app listens on by default.
EXPOSE 8000

# 8. The production start command:
#    --host 0.0.0.0        accept connections from outside the container
#                          (the default, 127.0.0.1, only accepts its own)
#    --port ${PORT:-8000}  hosts like Render choose the port and pass it in
#                          $PORT; 8000 when it isn't set
#    --proxy-headers --forwarded-allow-ips '*'
#                          visitors reach the app through the host's proxy, so
#                          every request seems to come from the proxy. These
#                          read the visitor's real IP from the X-Forwarded-For
#                          header the proxy adds; the rate limiter needs it.
#    No --reload: that's only for development (it watches files for changes).
#    "sh -c" runs it through a shell so ${PORT:-8000} is filled in; "exec"
#    lets uvicorn receive the host's stop signal and shut down cleanly.
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips '*'"]
