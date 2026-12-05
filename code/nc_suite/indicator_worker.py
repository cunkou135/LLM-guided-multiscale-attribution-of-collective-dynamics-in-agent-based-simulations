"""Worker for projected indicator computation; one process per node."""
import argparse
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from causal_discovery.m1_data import _adapt_frame
from causal_graph.indicator_runner import check_result
from observation_contract import m1_options
from simulations.common.trajectory_api import Trajectory
from stage1_graph_generation.graph import schema_tables
from .common import read_json, read_yaml, save_json
from .indicator_policy import execute


def run_one(node, record, tables, output):
    rid, iid = record["run_id"], node["node_id"]
    directory = Path(record["directory"])
    trajectory = Trajectory(directory)
    steps = sorted(trajectory.read("model_states", columns=["step"]).step.unique().tolist())
    config = read_yaml(directory / "resolved_config.yaml")["parameters"]
    config = {**config, **config.get("fish", {}), "steps": steps, **node.get("indicator_config", {})}
    data = {table: trajectory.read(table, columns=fields) for table, fields in node["required_data"].items()}
    if node.get("measurement_exclusion"):
        raise ValueError(node["measurement_exclusion"])
    result = execute(node["python_code"], node, data, config, tables)
    contract = node["analysis_contract"]
    output_features = contract["output_features"]
    entity_fields = None
    if isinstance(result, pd.DataFrame):
        if "run_id" in result and not result.run_id.eq(rid).fillna(False).all():
            raise ValueError("Indicator returned a different run_id")
        if "run_id" in result and ("step" not in result or "run_id" not in contract["entity_keys"]):
            result = result.drop(columns="run_id")
        if "step" in result:
            clock = node.get("analysis_step_column")
            if clock:
                result["step"] = result[clock]
            result = result.drop(columns=node.get("legacy_reference_columns", []))
            if contract["entity_keys"]:
                entity_fields = contract["entity_keys"]
                if "run_id" in entity_fields and "run_id" not in result:
                    result = result.assign(run_id=rid)
        if (len(output_features) == 1 and output_features[0] not in result.columns
                and result.columns.drop(["step", *contract["entity_keys"]], errors="ignore").tolist() == ["value"]):
            result = result.rename(columns={"value": output_features[0]})
        if len(output_features) == 1 and output_features[0] != "value":
            feature = output_features[0]
            if {feature, "value"} <= set(result.columns) and result.columns.is_unique:
                numeric = all(pd.api.types.is_numeric_dtype(result[col]) for col in (feature, "value"))
                if numeric and np.allclose(result[feature].to_numpy(dtype=float, na_value=np.nan),
                                           result["value"].to_numpy(dtype=float, na_value=np.nan),
                                           rtol=0, atol=1e-12, equal_nan=True):
                    result = result.drop(columns="value")
    settings = SimpleNamespace(min_observations=1, missing_fraction_warning=.2)
    mapping = contract["mapping"]
    long, quality = check_result(result, rid, iid, steps, settings,
                                 allow_undefined_entities=mapping["kind"] == "entity_aggregate",
                                 entity_fields=entity_fields)
    if set(long.feature) != set(output_features) or set(quality["entity_fields"]) != set(contract["entity_keys"]):
        raise ValueError("Returned features or entity keys differ from analysis_contract")
    matrix, _ = _adapt_frame(long, m1_options(contract))
    matrix = matrix.reindex(pd.Index(steps, name="step"))
    quality.update(recorded_clock=steps, recorded_steps=len(steps), undefined_analysis_steps=int(matrix.isna().all(axis=1).sum()),
                   absent_output_steps=len(set(steps) - set(long.step)))
    series_path = output / "indicator_series" / rid / f"{iid}.parquet"
    analysis_path = output / "analysis_series" / rid / f"{iid}.parquet"
    for path in (series_path, analysis_path):
        path.parent.mkdir(parents=True, exist_ok=True)
    long.to_parquet(series_path, index=False)
    matrix.rename_axis("step").reset_index().to_parquet(analysis_path, index=False)
    return {"status": "success", "series_file": str(series_path), "analysis_file": str(analysis_path),
            "quality": quality, "retrospective_only": bool(node.get("retrospective_only"))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    args = parser.parse_args()
    request = read_json(args.request)
    output = Path(request["output"])
    node = request["node"]
    tables = schema_tables(request["schema"])
    for record in request["runs"]:
        try:
            report = run_one(node, record, tables, output)
        except (Exception, SystemExit) as error:
            report = {"status": "failed", "error_type": type(error).__name__, "error": str(error)[:1600]}
        save_json(args.request.parent / f'{record["run_id"]}.json', report)


if __name__ == "__main__":
    main()
