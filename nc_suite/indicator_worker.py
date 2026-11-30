"""Worker for projected indicator computation; one process per node."""
import argparse
from pathlib import Path
from types import SimpleNamespace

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
    result = execute(node["python_code"], node, data, config, tables)
    contract = node["analysis_contract"]
    if isinstance(result, pd.DataFrame):
        if "run_id" in result:
            if not result.run_id.eq(rid).all():
                raise ValueError("Indicator returned a different run_id")
            result = result.drop(columns="run_id")
        if "step" in result:
            clock = node.get("analysis_step_column")
            if clock:
                result["step"] = result[clock]
            result = result.drop(columns=node.get("legacy_reference_columns", []))
            if contract["entity_keys"]:
                result = result.set_index(["step", *contract["entity_keys"]])
    settings = SimpleNamespace(min_observations=1, missing_fraction_warning=.2)
    mapping = contract["mapping"]
    long, quality = check_result(result, rid, iid, steps, settings,
                                 allow_undefined_entities=mapping["kind"] == "entity_aggregate")
    if set(long.feature) != set(contract["output_features"]) or set(quality["entity_fields"]) != set(contract["entity_keys"]):
        raise ValueError("Returned features or entity keys differ from analysis_contract")
    matrix, _ = _adapt_frame(long, m1_options(contract))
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
