# AcouTrace

**Underwater Acoustic Network Simulation Platform**

Environment-driven acoustics. Measurement-based channels. Event-driven networks.

[Project website](https://chengcongcong222.github.io/AcouTrace/) · [中文说明](README.zh-CN.md) · [Getting started](#getting-started) · [Documentation](#documentation)

AcouTrace integrates environment-driven acoustic propagation, measurement-based channel experiments, and ns-3 discrete-event network simulation. It provides a common experimental environment for research on underwater acoustic communication, network protocols, and cooperative sensing and localization.

![AcouTrace architecture: environmental and recorded channel paths feeding a unified experimental workflow](docs/assets/architecture.svg)

## Research capabilities

- **Environment-driven propagation.** Construct acoustic fields from oceanographic and bathymetric data using offline BELLHOP calculations, and query versioned propagation assets during network simulation.
- **Measurement-based channel experiments.** Import recorded channel impulse responses (CIRs) and evaluate communication performance under compatible channel recordings, including independent multi-channel comparisons.
- **Discrete-event networks.** Use ns-3.47 as the simulation-time authority to model mobile nodes, acoustic propagation, half-duplex operation, and packet transmission and reception. A physical broadcast is executed once, with separate reception outcomes at individual nodes.
- **Communication and protocol evaluation.** Select packet-level or waveform-level execution in supported configurations. Compare TDMA and adaptive scheduling, and extend planning algorithms through the documented native interfaces.
- **Reproducible experiments.** Configure scenarios and channel assets, preserve run inputs and results, inspect event traces, and reproduce supported experimental configurations.

The environment-driven and recorded-channel paths serve different experimental purposes. A modeled acoustic field is not a site measurement; recorded-channel replay uses its declared link, time, frequency, and calibration conditions. Consult the documentation for the supported configurations and execution boundaries.

## Getting started

The maintained implementation is in [`Platform/`](Platform/).

For an **existing installation**, start or inspect the service using its existing configuration:

```bash
./start-platform.sh start
./start-platform.sh status
```

Use the URL reported by the launcher. Do not reinitialize a working installation or overwrite its existing experiment records.

For a **new installation**, follow the [platform setup guide](Platform/README.md) and [build requirements](Platform/BUILDING.md). The current implementation uses C++23 and an explicitly installed ns-3.47 runtime; the environment and waveform experiments also require their documented dependencies and assets.

The setup guide covers the reference experiment, recovery of the editable cooperative cases, and release reproduction. The repository's [environment documentation](Platform/docs/environment/reference_shallow_water_v1.md) records the reference modeled environment, data provenance, BELLHOP configuration, and validation evidence.

## Documentation

The [documentation index](Platform/docs/README.md) connects installation, research workflows, and archived evidence.
The [V3.1 acceptance baseline](Platform/docs/acceptance/stable-v3.1-20261209.md) links the tested source, run evidence, and reproducible configuration.

| Topic | Entry point |
|---|---|
| Installation and usage | [Platform guide](Platform/README.md) |
| Build and dependencies | [Building](Platform/BUILDING.md) |
| Architecture and development contracts | [Engineering guide](Platform/AGENTS.md) |
| Reference acoustic field | [Environment and provenance](Platform/docs/environment/reference_shallow_water_v1.md) |
| MAC algorithm extensions | [Algorithm integration](Platform/algorithms/README.md) |
| Recorded-channel experiments | [CIR experiment documentation](Platform/docs/acceptance/c-file-workbench/README.md) |
| Release reproduction | [Release guide](Platform/docs/release/release_reproduction.md) |
| Version and verification records | [System checkpoint](Platform/docs/acceptance/system-checkpoint-20261105.md) |

## Data and software foundations

AcouTrace uses established scientific software and data resources. Cite the specific version and dataset used in each experiment.

- [ns-3](https://www.nsnam.org/) — discrete-event simulation.
- [BELLHOP / Acoustics Toolbox](https://oalib-acoustics.org/) — acoustic propagation modeling.
- [World Ocean Atlas 2023](https://www.ncei.noaa.gov/access/world-ocean-atlas-2023/) (NOAA/NCEI) — oceanographic climatology.
- [GEBCO](https://www.gebco.net/) — bathymetric data.
- [Underwater Acoustic Channel Library](https://uwa-channels.github.io/) — recorded channel data and associated replay tools, when used.

Reference assets and locked offline dependencies are distributed with the source. Keep local runtime state, generated assets, and large source recordings in the deployment or evidence store. See [software and data notices](Platform/docs/distribution-sources.md).

## Citation

When reporting experiments using AcouTrace, identify the software repository and the exact release tag or commit, together with the environment assets and experiment configuration. Cite the original propagation models and datasets used in the experiment as well.

```text
AcouTrace: Underwater Acoustic Network Simulation Platform.
Software repository: https://github.com/chengcongcong222/AcouTrace
Version: the release tag or full commit used in the experiment
```

The project was previously developed under the name **NS3-BELLHOP-Platform**. Historical documentation and software identities remain available for reproducibility.
