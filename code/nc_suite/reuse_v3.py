"""Stage verified copies of the small indices; Parquet execution paths remain read-only."""
from pathlib import Path
from shutil import copy2
import tempfile
import os

from causal_discovery._common import sha256
from .common import read_json,root_path

INPUTS = ("stage0_manifest.json","stage1_index.json","stage1_semantic_graph.json",
          "camp_b_llm_cot_graph.json","camp_b_llm_pairwise_graph.json","executable_graph.json",
          "execution_funnel.json","stage2_shared_series.parquet")


def prepare(experiment):
    source = root_path(experiment.config["reuse_inputs"]).resolve()
    dest = experiment.output.resolve()
    if dest == source or dest.is_relative_to(source) or source.is_relative_to(dest):
        raise ValueError("The output directory must be separate from the frozen inputs")
    for stage in (0,2):
        if read_json(source/".completed"/f"{stage}.json")["stage"] != stage:
            raise ValueError(f"Frozen stage {stage} is incomplete")
    for model in experiment.models:
        origin = source/model
        target = dest/model
        if target.resolve() != target:
            raise ValueError("Cannot stage reused inputs in a linked model directory")
        graph = read_json(origin/"executable_graph.json")
        manifest = read_json(origin/"stage0_manifest.json")
        index = read_json(origin/"stage1_index.json")
        if [e["index"] for e in index["graphs"]] != [0]:
            raise ValueError("Only frozen Graph 0 is supported")
        discovered = [r["run_id"] for r in manifest["discovery_runs"]]
        held = [r["run_id"] for r in manifest["test_runs"]]
        item = experiment.config[model]
        if (graph["run_ids"] != discovered or set(discovered)&set(held)
            or [r["seed"] for r in manifest["discovery_runs"]] != item["discovery_seeds"]
            or [r["seed"] for r in manifest["test_runs"]] != item["heldout_test_seeds"]):
            raise ValueError(f"{model}: frozen discovery/test manifest differs from the requested split")
        for node in graph["nodes"]:
            for rid,record in node["execution"].items():
                if rid not in discovered:
                    raise ValueError("Discovery graph contains an unexpected run")
                for name in ("series_file","analysis_file"):
                    p = Path(record[name])
                    if not p.is_absolute() or not p.resolve().is_relative_to(origin) or not p.is_file():
                        raise ValueError(f"Missing or unexpected immutable artifact: {p}")
        target.mkdir(parents=True,exist_ok=True)
        for filename in INPUTS:
            a,b = origin/filename,target/filename
            if not a.is_file():
                raise ValueError(f"Missing input: {a}")
            if b.is_file() and sha256(a)==sha256(b):
                continue
            with tempfile.NamedTemporaryFile(dir=target,delete=False) as stream:
                staged = Path(stream.name)
            try:
                copy2(a,staged)
                os.replace(staged,b)  # Replace the copy, even if an old staging used a hard link.
            finally:
                staged.unlink(missing_ok=True)
