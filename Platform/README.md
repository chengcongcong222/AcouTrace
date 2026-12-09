# AcouTrace Platform

This directory contains the maintained C++23/ns-3.47 implementation.
See the [project introduction](../docs/about/index.html), [中文首页](../README.zh-CN.md)
or [technical documentation index](docs/README.md) for navigation.
The editable 5 m / 15 m cooperative cases are installed with
`scripts/install_yellow_river_cases.py`; their full inputs are versioned in
`acceptance/yellow_river_cases_v1.json`.

`Acceptance4Node` and `Extended6Node` remain historical compatibility presets.
The original bootstrap below creates `reference-shallow-water-v1`; it does not
restore a user's current drafts, results, or locally installed UWA datasets.
Existing deployments use their saved profile. Run these commands from the repository root:

```sh
./start-platform.sh start
./start-platform.sh status
```

To rebuild the editable shallow-water cases on a configured installation, use the
[case recovery instructions](docs/acceptance/yellow-river-cases-20261105/README.md).
Existing Windows desktop shortcuts can continue to open the saved WSL deployment.

## Offline preparation and one-command launch

All Python wheels, Node.js and npm artifacts are repository supplied. ns-3.47
is an external prerequisite and must be identified explicitly; no script
downloads or installs it.

```sh
cd Platform
PLATFORM_NS3_PREFIX="$HOME/.local/ns3/3.47" ./scripts/platform_demo.sh prepare
./scripts/platform_demo.sh start
```

Open the URL printed by `start`. The same entry point owns lifecycle actions:

```sh
./scripts/platform_demo.sh status
./scripts/platform_demo.sh restart
./scripts/platform_demo.sh stop
```

`prepare` configures an ns-3 ON build, runs the full CTest suite, builds the
frontend offline, creates and validates the demo environment repository, and
runs preflight. `start` refuses occupied ports, stale/incomplete dependencies,
an invalid environment catalog, a missing worker, or an incomplete frontend
build. Backend and frontend logs are separated under `.runtime/demo/logs/`;
PIDs and logs are runtime state and are ignored by Git.

The default ports are backend `8000` and frontend `4173`. Override them with
`PLATFORM_BACKEND_PORT` and `PLATFORM_FRONTEND_PORT`. Override the out-of-source
build or runtime state locations with `PLATFORM_DEMO_BUILD_DIR` and
`PLATFORM_DEMO_STATE_DIR`; repository files contain no developer-specific
absolute path.

## Acceptance flow

1. Select `Acceptance 4-Node Experiment`.
2. Create the Run from its exact identity and version.
3. Observe lifecycle and SSE projection; SSE is read-only and non-causal.
4. Open the formal Result.
5. Download the immutable acceptance evidence text bundle. The JSON bundle is
   available at `/runs/{run_id}/acceptance-evidence`.

The evidence verdict is copied from the backend `AcceptanceReport`. A failed
acceptance metric is a completed experiment outcome, not a backend/system
failure. `NoArrival` and `NotDecoded` remain distinct.

See [acceptance_baseline.md](docs/acceptance/acceptance_baseline.md),
[ReferenceShallowWaterV1](docs/environment/reference_shallow_water_v1.md),
[acceptance_evidence.md](docs/delivery/acceptance_evidence.md), and
[BUILDING.md](BUILDING.md).

## Formal offline release bundle

P0-S5-05 is built only from a clean committed revision. The canonical builder
performs an ns-3 ON Release build and test, builds the frontend from the
repository-supplied npm cache, assembles the locked Python wheelhouse and
reference environment, audits binary dependencies, and emits a deterministic
archive plus SHA-256 sidecar. Run the builder from the repository root:

```sh
python3 Platform/release/build_release.py \
  --ns3-prefix "$HOME/.local/ns3/3.47" \
  --work-dir /path/to/new-release-work \
  --output-dir /path/to/new-release-output
```

The archive is self-contained except for its documented Linux x86_64,
CPython 3.12, and external ns-3.47 runtime prerequisites. It does not fetch
dependencies at build or runtime. See
[release_reproduction.md](docs/release/release_reproduction.md) for the
reproduction and acceptance procedure.
