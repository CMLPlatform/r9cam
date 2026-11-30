# Contributing

This document is for developers changing the plugin. For operator setup, see [INSTALL.md](INSTALL.md). For internal design, see [ARCHITECTURE.md](ARCHITECTURE.md).

Everyone taking part follows the [Code of Conduct](.github/CODE_OF_CONDUCT.md). [GOVERNANCE.md](GOVERNANCE.md) says who maintains the project and how decisions are made, and [docs/roadmap.md](docs/roadmap.md) says what is planned.

To report a bug, open an [issue](https://github.com/CMLPlatform/r9cam/issues) and say what you did, what you expected, what happened, and the plugin version. Report a vulnerability as [SECURITY.md](SECURITY.md) says, not in an issue.

## Local Development

Prepare the development environment:

```sh
./scripts/local_setup.sh --dev
```

Start the API with reload:

```sh
just dev
```

`just dev` serves on `http://localhost:8000`: API docs at `/docs`, setup UI at `/setup`. Off a Pi the camera is unavailable, so the app starts without a preview thumbnail and camera routes return errors.

## Common Commands

Prefer the `justfile` targets for local work:

```sh
just lint
just typecheck
just test
just test-unit
just test-integration
just test-slowest
just bench
just check
just mutation
just fuzz
```

`just mutation` mutation-tests the relay seam and the upload queue.
It writes survivors to `reports/mutation/survivors.txt` and lists each function whose survivor count differs from `tests/mutation-baseline.txt`.
When one does, the recipe fails.
Read a new survivor with `uv run mutmut show <name>` from `.mutation/`, then kill it with a test or record it in the baseline.
Give each equivalent mutant you accept a one-line reason.

To check one function, pass a mutmut pattern, such as `just mutation 'app.relay.service.x__send_error*'`.
That run keeps `.mutation/`, so only mutants of changed files are regenerated, and lists only the matching survivors.
It skips the baseline comparison, because that needs a full run.
Run `just clean` to start from an empty `.mutation/` again.

`just mutation-diff` runs that check on only the functions your branch changed since it split off `origin/main`, and fails when one has more survivors than the baseline lists.
A pull request that touches `app/delivery`, `app/relay` or `r9cam_models/src` gets it as the advisory "mutation diff" check.
It is not a required check and cannot see survivors in code the branch left alone, so run `just mutation` after you change the tests.

`just fuzz` runs the Atheris harness in `fuzz/relay_frames.py` for a minute.
It feeds raw backend frames through the relay seam and fails when anything but a `ValidationError` escapes, or when an allowlisted command routes to a route outside the allowlist.
A crashing input lands in `reports/fuzz/`.
Replay it with `uv run --group fuzz python fuzz/relay_frames.py <file>`.
ClusterFuzzLite runs the same harness on each pull request that changes `app/`, `r9cam_models/`, `fuzz/` or the dependencies.

## Code Quality

The repository uses:

- Ruff for linting and formatting
- `ty` for type checking
- pytest for unit and integration tests
- coverage threshold enforcement in the test gate

Before opening a PR, run:

```sh
just check
```

Use `prek run --all-files` when changing hooks or repository policy files.

## Translations

The setup UI and the operator-facing API errors come from a gettext catalogue in `app/locale/`, in English (the source text) and Dutch (`nl`).
The server picks the language from `Accept-Language` and answers English when it asks for anything else.
Log messages and fields a machine reads stay English.

To add or change a string:

1. Write the English text in the code. In a template use `{{ _('Text') }}` or a `{% trans %}` block. For a string the page's JS shows, add it to the `page_strings` dict at the top of the template and read it in the JS through `loadStrings` in `app/static/i18n.js`, with the English as the fallback. For an `HTTPException` detail, wrap it in `N_()` from `app/core/i18n.py`.
2. Run `just i18n-update`. It rewrites `app/locale/messages.pot` and adds the new entries, empty, to each language's `.po`.
3. Fill in the empty `msgstr` entries and clear any `fuzzy` flag, then run `just i18n-compile`.
4. Commit the `.pot`, the `.po` and the compiled `.mo`.

`tests/integration/test_i18n.py` fails when the `.pot` is stale, when a Dutch entry is empty or fuzzy, or when the `.mo` does not match the `.po`.

To add a language, add its code to `SUPPORTED_LANGUAGES` in `app/core/i18n.py`, run `uv run pybabel init -i app/locale/messages.pot -d app/locale -l <code>`, translate, and compile.
Add the language to the tests in `tests/integration/test_i18n.py`, and render `/` and `/setup` at a 390 px width: translated text is often longer than the English.

## Security Maintenance

Keep the runtime small and the risky paths easy to spot:

- Fix critical and high dependency, Action, and image findings within 7 days. Fix medium findings within 30 days.
- Keep `pyproject.toml`, `uv.lock`, Dockerfile and Compose image pins, pinned GitHub Actions, Renovate PRs, `uv audit`, secret scanning, and Trivy current.
- Pay extra attention to camera capture, preview and streaming, MediaMTX `runOnReady` and ffmpeg, the upload queue, the S3 sink, relay dispatch, and telemetry and log shipping.

## Choosing Dependencies

Add a dependency only when the standard library or an existing dependency cannot do the job. A new one must be:

- maintained, with recent releases and a response to security reports
- under a licence compatible with AGPL-3.0, such as MIT, BSD, Apache-2.0 or LGPL
- added with `uv add`, so it lands in `pyproject.toml` and is pinned in `uv.lock`

`exclude-newer = "3 days"` in `pyproject.toml` keeps uv from locking a release younger than three days. Renovate opens the update pull requests, and `uv audit` runs in CI as the required `Dependency Audit` check.

## Test Suite Policy

The suite has two primary layers:

- `tests/unit/`: pure functions, services, small collaborators, and focused worker behavior
- `tests/integration/`: ASGI app, route, auth, middleware, and lifespan behavior

Custom markers mirror that split. `tests/conftest.py` adds `unit` and `integration` by file path, so do not add them by hand; only `slow` is also set by test name there:

- `@pytest.mark.unit`
- `@pytest.mark.integration`
- `@pytest.mark.slow`

Prefer these patterns:

- use shared runtime/app fixtures from `tests/conftest.py`
- use the shared fakes in `tests/fakes.py` and constants in `tests/constants.py`
- test externally meaningful behavior before internal call choreography
- patch private module internals only when there is no stable seam
- keep integration tests focused on route behavior and app wiring

When removing or refactoring tests, keep coverage for public behavior and delete tests that only pin removed implementation details.

## Benchmarks

`tests/benchmarks/` holds [pytest-codspeed](https://codspeed.io/docs/reference/pytest-codspeed) benchmarks for CPU-bound hot paths: preview JPEG encoding, relay command parsing and allowlisting, schema validation, redacting JSON log formatting, and a few end-to-end ASGI requests. They also run as plain tests in the normal suite.

The `CodSpeed` workflow runs them on PRs that touch `app/`, `r9cam_models/`, `tests/` or the dependencies, and on every push to `main`, with CodSpeed's CPU simulation instrument and reports regressions on the PR. To run them locally:

```sh
just bench
```

Add a benchmark when a change touches a hot path that is not covered yet. Keep setup out of the measured function and assert on the result so the benchmark also checks behavior.

## Project Layout

The app is feature-first. Each feature package owns its HTTP layer and local services. Shared infrastructure lives as peer packages at `app/` root.

Read [ARCHITECTURE.md](ARCHITECTURE.md) before changing runtime ownership, relay flow, pairing, auth, image sinks, upload queue behavior, or shared DTOs.

Key directories:

- `app/camera/` - controls, captures, HLS preview, streaming, and camera backends
- `app/pairing/` - pairing flow, setup UI, local-access, and local-key routes
- `app/auth/` - API-key/session auth and browser login/logout
- `app/core/` - settings, runtime, lifespan, middleware, bootstrap, and templates config
- `app/relay/` - outbound WebSocket relay service and state
- `app/delivery/` - backend and S3 capture persistence
- `r9cam_models/` - shared backend-to-plugin DTO package

## Common Changes

### Add Or Change An Endpoint

1. Find the owning feature package.
1. Add or update a router under the feature's `routers/` directory.
1. Register the router in the feature's `router.py`.
1. Keep HTTP translation in the router and orchestration in services.
1. Put request/response models in the feature's `schemas.py`.
1. Mirror test placement under `tests/unit/<feature>/` or `tests/integration/`.

### Change Camera Behavior

Start with the camera manager and backend contract:

- `app/camera/services/manager.py`
- `app/camera/services/backend.py`
- `app/camera/services/picamera2_backend.py`
- `tests/unit/camera/`
- `tests/integration/test_camera.py`

Hardware-sensitive changes should be tested on an actual Pi when possible.

### Change Runtime Services

Long-lived services belong on `AppRuntime`. Avoid module-level singletons for runtime-owned state. See [ARCHITECTURE.md#runtime-container](ARCHITECTURE.md#runtime-container).

### Change Shared DTOs

Cross-repo device payloads live in `r9cam_models`.

1. Update the DTO package.
1. Update `r9cam_models/pyproject.toml`.
1. Refresh the lock file with `uv lock --upgrade r9cam-models`.
1. Add focused contract tests.

## Debugging

Docker logs:

```sh
docker compose logs -f app
```

Direct dev logs:

```sh
just dev
```

Common debugging settings:

- `DEBUG=true`
- `CAMERA_DEVICE_NUM=0`
- `OTEL_ENABLED=true`
- `OTEL_EXPORTER_OTLP_ENDPOINT=...`

## PR Checklist

Before submitting:

1. Run `just check`.
1. Add or update tests for behavior changes.
1. Update the owning doc when behavior, setup, architecture, or developer workflow changes.
1. Test camera hardware changes on a Pi when practical.
1. Keep commits scoped and easy to review.

## Sign Off Your Commits

Every commit in a pull request carries a `Signed-off-by:` line. It says you wrote the change or have the right to submit it under the project's licenses (AGPL-3.0-or-later for the plugin, Apache-2.0 for `r9cam_models` and the API specification): the [Developer Certificate of Origin 1.1](https://developercertificate.org/). `git commit -s` adds it; `git rebase --signoff upstream/main` (the branch you started from) adds it to commits you already made. The `DCO sign-off` check fails any pull request with a commit that lacks it, maintainers' and Renovate's included. Renovate adds the line itself.

## Release Process

Plugin app releases and `r9cam_models` releases are versioned independently.

### Plugin App

`CHANGELOG.md` follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and is written by hand. A pull request that changes what users see adds its line under `## [Unreleased]`, with upgrade steps first and breaking changes marked **Breaking**.

1. Run `just release-prep X.Y.Z` with a clean working tree. It branches `release/vX.Y.Z` off `origin/main`, writes the version into `pyproject.toml`, `app/__version__.py`, `openapi.r9cam.json`, `CITATION.cff`, `codemeta.json` and `uv.lock`, sets today's date in `CITATION.cff` and `codemeta.json`, and turns `[Unreleased]` into `[X.Y.Z]` with its compare link. It prints the commits since the last tag.
1. Finish the `[X.Y.Z]` section, commit, push the branch and open a pull request. Merge it once its checks pass.
1. Run `just release-publish X.Y.Z` on an up-to-date `main`. It checks `main` is at that version, then signs the tag `vX.Y.Z` with your git signing key (the key must be listed in `.github/allowed_signers`) and pushes it.
1. The tag starts the Release workflow. It checks the tag signature and that the tag matches the version files, drafts the GitHub release with the CHANGELOG section as its notes, then builds the wheel, the sdist and the sdist's CycloneDX SBOM (`<sdist>.cdx.json`), attests them, and uploads them to the draft. In parallel it builds the arm64 image on an arm64 runner, runs the startup smoke test, pushes it to `ghcr.io/cmlplatform/r9cam` as `X.Y.Z`, `X.Y` and `latest`, and attests its provenance and SBOM. When the assets and the image are in, it publishes the release. If a job fails, re-run the failed jobs from the workflow run: the draft is reused and the asset upload overwrites files that are already there.
1. Only after the first image push: GitHub creates the `r9cam` package as private, and Pis cannot pull it. Under the CMLPlatform organization, open Packages > r9cam > Package settings, check the package is connected to the `r9cam` repository (the Dockerfile's source label should do this), and change its visibility to public.

### `r9cam_models`

The contract package publishes independently to PyPI.

1. Update `r9cam_models/pyproject.toml`.
1. Run `uv lock --upgrade r9cam-models`.
1. Merge the package changes.
1. Create and push `r9cam-models-vX.Y.Z`.

The publish workflow verifies the tag version, runs package-focused checks, builds distributions, and publishes via GitHub trusted publishing.

## Who Maintains This

Simon van Lierde ([@simonvanlierde](https://github.com/simonvanlierde)) maintains the plugin, in the Department of Industrial Ecology at the Institute of Environmental Sciences (CML), Leiden University. He reviews and merges pull requests and cuts releases. Only maintainers merge to `main`. A new maintainer would be named here first.

If Simon cannot continue, Franco Donati ([@FDonati](https://github.com/FDonati)) takes over. If nobody can continue, the README says so and the repository is archived; anyone may fork it under its licenses.
