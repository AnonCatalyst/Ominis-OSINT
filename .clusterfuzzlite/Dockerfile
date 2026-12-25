# ClusterFuzzLite builder for the Ominis-OSINT Python/Atheris fuzz target.
# Build steps are in .clusterfuzzlite/build.sh.
FROM gcr.io/oss-fuzz-base/base-builder-python@sha256:a90e015e403ee65634d35172325978698c2547af67d04d1dc2fd92b621da8059

RUN git clone --depth 1 https://github.com/AnonCatalyst/Ominis-OSINT.git $SRC/ominis-osint
WORKDIR $SRC/ominis-osint
COPY .clusterfuzzlite/build.sh $SRC/build.sh
