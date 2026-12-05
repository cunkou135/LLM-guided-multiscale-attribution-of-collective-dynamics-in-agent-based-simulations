# Processed datasets and frozen analysis records

These files support the results reported in the manuscript. The linked paths below are relative to this directory.

| Path | Contents |
|---|---|
| [configs_and_provenance](configs_and_provenance/) | Frozen simulation and analysis settings, with the original SHA-256 inventory for the full experiment archive. |
| [exp1_synthetic_expanded](exp1_synthetic_expanded/) | Per-trial benchmark results, summary statistics, observation-noise and sequence-length sweeps, and the spurious-candidate stress test. |
| [exp2_cross_scale_targets](exp2_cross_scale_targets/) | Forecast and ablation metrics, graph parents, few-shot subsets and paired seed tests, the Covasim alias sensitivity check, and processed seed 301 prediction traces in Parquet. |
| [exp2_forecasting](exp2_forecasting/) | Original macro-target forecasting summaries, paired seed errors and the noise sweep. |
| [exp3_mechanisms](exp3_mechanisms/) | Evidence-funnel counts, candidate evidence and pathway tables. |
| [graphs_and_audits](graphs_and_audits/) | Fish and Covasim simulation-run manifests, frozen proposals, screened, ablated and baseline graphs, audit parameters and evidence, and frozen measurement operators. |
| [figure_data](figure_data/) | Network counts and the triplet lookup for the displayed examples. |
| [FINAL_PAPER_DATA_SUMMARY.md](FINAL_PAPER_DATA_SUMMARY.md) | Frozen experiment summary. |

[PROVENANCE.csv](PROVENANCE.csv) records the original and release SHA-256 hashes for each source artifact. The source paths are relative to the study workspace. Identified absolute paths in JSON metadata were made workspace-relative or removed from diagnostics, and repeated JSON whitespace was compacted in larger graph files. Scientific values and graph topology are preserved. The original archive manifest lists the complete experiment archive. To verify the files in this directory, use the release checksums in PROVENANCE.csv.

The companion reproducibility archive contains the full frozen inputs, original unmodified files, raw simulation trajectories, intermediate execution artefacts and figure generation code. Simulator run IDs and historical workspace-relative paths refer to the original archive layout. The trajectory Parquet in this directory contains processed observations and predictions for the seed 301 forecast figure.
