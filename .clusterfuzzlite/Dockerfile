# The base image is OSS-Fuzz's Python builder. It ships Python 3.11, so build.sh
# uses uv to build the Python 3.13 environment r9cam needs.
FROM gcr.io/oss-fuzz-base/base-builder-python@sha256:082662bb4b0e1e1335bf1856ee2cfeee2198b1bf6f9314b534495f535f354726
# Matches the app Dockerfile's uv image. The two pins are bumped separately by Renovate.
COPY --from=ghcr.io/astral-sh/uv:0.13-python3.13-trixie-slim@sha256:38698d254ca91aa02369aafb0d5eddad6b1a0efae58c9cbd692b2668a7f5ea24 /usr/local/bin/uv /usr/local/bin/uv
COPY . $SRC/r9cam
WORKDIR $SRC/r9cam
COPY .clusterfuzzlite/build.sh $SRC/
