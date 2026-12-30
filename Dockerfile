# Small runtime image. No compilers: every dependency ships a wheel.
# Base image is pinned by digest and Python packages by --require-hashes.
FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements/requirements.txt ./
RUN python -m pip install --no-cache-dir --require-hashes -r requirements.txt

COPY ominis.py ./
COPY ominis_src ./ominis_src

# Running the container with no arguments prints help instead of waiting for
# a prompt: a guided first run needs a terminal.
ENTRYPOINT ["python", "ominis.py"]
CMD ["--help"]
