# The base image is OSS-Fuzz's Python builder. It ships Python 3.11, so build.sh
# uses uv to build the Python 3.13 environment r9cam needs.
FROM gcr.io/oss-fuzz-base/base-builder-python@sha256:30ece0bc85d3fb059d89931e509c5e3b367434de2fa69a23d83eed61e44fe6f6
# Matches the app Dockerfile's uv image. The two pins are bumped separately by Renovate.
COPY --from=ghcr.io/astral-sh/uv:0.14-python3.13-trixie-slim@sha256:c6596cb2d83b5631eadfed47fc0e764ff04410627982464a773739d93a8a23a6 /usr/local/bin/uv /usr/local/bin/uv
COPY . $SRC/r9cam
WORKDIR $SRC/r9cam
COPY .clusterfuzzlite/build.sh $SRC/
