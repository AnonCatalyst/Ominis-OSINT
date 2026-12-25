# Small runtime image. No compilers: every dependency ships a wheel.
# Base image is pinned by digest and Python packages by --require-hashes.
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --require-hashes -r requirements.txt

COPY ominis.py ./
COPY ominis_src ./ominis_src

# Running the container with no arguments prints help instead of waiting for
# a prompt: a guided first run needs a terminal.
ENTRYPOINT ["python", "ominis.py"]
CMD ["--help"]
