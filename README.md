# Cross-scale causal discovery in agent-based simulations

This release supports the manuscript *Cross-scale causal discovery in agent-based simulations with large language models*. It contains Fish and Covasim simulation adapters, analysis code, frozen Stage 1 proposals and the [processed results and audit records](dataset/README.md).

Project repository on GitHub: [LLM-guided multiscale attribution of collective dynamics in agent-based simulations](https://github.com/cunkou135/LLM-guided-multiscale-attribution-of-collective-dynamics-in-agent-based-simulations).

## Layout

| Path | Contents |
|---|---|
| `code/simulations/`, `code/scenarios/` | Fish and Covasim simulation interfaces, scenario definitions and observation code. The shared runner also imports the legacy Schelling classes for compatibility. |
| `code/stage1_graph_generation/`, `code/frozen_stage1/` | Proposal interface, observation declarations and the frozen semantic and pairwise graph bundle. |
| `code/causal_discovery/` | Protocol v3 lagged predictive tests, joint/group comparisons, conditional path tests and multiplicity correction. Legacy modules m2, m3 and m4 are included for compatibility. |
| `code/nc_suite/` | Stages 0 through 7, synthetic validation, frozen graph forecast evaluation and mechanism summaries. |
| `tools/` | Read-only companion-archive replay entry points. |
| `dataset/` | Frozen settings, processed experiment results, graphs, audit records and file-level provenance. |
| `exp/configs_and_provenance/` | Two lightweight configurations required by the expanded benchmark. |

## Installation

Use Python 3.12 for the main environment.

```sh
python -m venv .venv
# Activate .venv for your shell.
python -m pip install -r requirements.txt
python -m pip install -e . --no-deps
```

Covasim 2.0.0 runs as a separate interpreter. Use the reference Python 3.10.2 environment for its compatible NumPy/Numba stack, install `requirements-covasim-compat.txt` there, and set the environment variable `NC_SUITE_COVASIM_PYTHON` to that interpreter. The platform-specific lock describes the reference dependency versions. The simulation adapter uses the external engine under its original terms, listed in `THIRD_PARTY_NOTICES`.

## Entry points

```sh
# Validate bundled inputs and imports without running simulations.
python -B code/reproduce.py --check

# Fish and Covasim with the frozen Stage 1 proposals. Writes under code/nc_suite/results/reproduction.
python -B code/reproduce.py --skip-existing

# Expanded Exp 1, including the five published baseline comparisons. Run from the release root.
python -B code/nc_suite/exp1_expanded_benchmark.py --no-plot

# Exp 2 frozen-graph forecasts and the supplemental few-shot/alias checks.
python -B tools/replay_forecasts.py --archive ../reproducibility_archive --output-dir run_outputs/forecasts
python -B tools/replay_seed_audits.py --archive ../reproducibility_archive --output-dir run_outputs/seed_audits
```

The bundled reproduction configuration uses discovery seeds 201–208 and held-out seeds 301–308. Run `code/reproduce.py` with the supplied simulation configurations, seeds and engine versions to regenerate the full raw trajectories. Full simulation reproduction uses the native model Python environments and may take substantial compute time and disk space. The smaller downstream replay reads the frozen graph and analysis-series data from the companion archive. These replays use four autoregressive observations, ridge strength 1.0, and horizons 1, 2, 4 and 8. No credentials are needed by the bundled offline route.

For the manuscript's frozen simulation settings, consult the Stage 4 v3 configuration in `dataset/configs_and_provenance/` and use the dedicated reproduction entry point above. The v2 analysis configurations and the Schelling scenario are retained for legacy compatibility.

The Stage 1 proposal interface supports a provider supplied by the operator. Copy the example configuration to a private location and use environment variables for credentials if testing that optional interface. The public review bundle includes the existing scientific graph content. Four historical worker-path diagnostic strings have been sanitised in the release copies. The companion archive preserves the original bytes.

## Data and provenance

The [dataset inventory](dataset/README.md) lists the processed results, graphs and audit tables shipped here. [PROVENANCE.csv](dataset/PROVENANCE.csv) provides source and release checksums, and records local path sanitisation.

The companion archive is available from the study authors. It includes the exact frozen inputs, full trajectories, rendered figures and the archive SHA-256 inventory. The two offline forecast commands require that archive and write new outputs to an empty destination.

The quantitative main-figure entry point is `reproducibility_archive/plotting_code/rebuild.py` in the companion archive. The build scripts are in its `plotting_code/` directory, and panel-to-Source-Data mappings are given in `reproducibility_archive/HANDOFF_MANIFEST.md`.

See `LICENSE` for repository code and `THIRD_PARTY_NOTICES` for the simulation dependencies.
