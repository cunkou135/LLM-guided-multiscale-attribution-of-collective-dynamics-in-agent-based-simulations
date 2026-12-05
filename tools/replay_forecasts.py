"""Evaluate Exp 2 against the archived graphs and relocated analysis series."""
import argparse
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import yaml

from archive_paths import read_archive_json

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))
from nc_suite import exp2_cross_scale_targets as forecasts
from nc_suite.common import overlay
from nc_suite.stage6_exp2_forecast_eval import paired_errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    archive = args.archive.resolve(strict=True)
    output = args.output_dir.resolve()
    if output.is_relative_to(archive):
        parser.error("Choose a fresh output directory outside the archive.")
    data = archive / "data"
    inputs = data / "inputs"
    base = inputs / "abms_lab/nc_suite/configs/experiment_config.yaml"
    overlay_path = data / "configs_and_provenance/experiment_config_step4_v3.yaml"
    config = overlay(*(yaml.safe_load(p.read_text(encoding="utf-8")) for p in (base, overlay_path)))
    forecasts.FROZEN = inputs / "abms_lab/nc_suite/results/step4_v3/full"
    forecasts.read_json = lambda p: read_archive_json(p, inputs)
    sources = set()
    results = [forecasts.evaluate(model, config, sources) for model in forecasts.MACROS]
    rows, seed_rows, curve_groups, coverage, parents = [[row for block in part for row in block]
                                                         for part in zip(*results)]
    summary = pd.DataFrame(rows)
    reference = pd.read_csv(data / "exp2_cross_scale_targets/multi_horizon_forecast.csv")
    keys = ["Model", "Target", "Method", "Horizon", "Window"]
    cols = ["Test_NRMSE", "Test_R2", "Predictive_Gain_over_AR", "Edge_Count", "Heldout_Observations"]
    reference = reference.set_index(keys).sort_index()
    reproduced = summary.set_index(keys).sort_index()
    assert reproduced.index.equals(reference.index)
    np.testing.assert_allclose(reproduced[cols], reference[cols], rtol=0, atol=1e-12, equal_nan=True)
    output.mkdir(parents=True, exist_ok=False)
    summary.to_csv(output / "multi_horizon_forecast.csv", index=False)
    pd.DataFrame(seed_rows).to_csv(output / "per_seed_metrics.csv", index=False)
    pd.DataFrame(paired_errors(seed_rows)).to_csv(output / "paired_seed_errors_including_ar.csv", index=False)
    pd.concat(curve_groups, ignore_index=True).to_parquet(output / "heldout_seed301.parquet", index=False)
    pd.DataFrame(coverage).to_csv(output / "method_coverage.csv", index=False)
    pd.DataFrame(parents).to_csv(output / "forecast_parents.csv", index=False)
    print(f"Verified {len(summary)} summary rows against the archive.")


if __name__ == "__main__":
    main()
