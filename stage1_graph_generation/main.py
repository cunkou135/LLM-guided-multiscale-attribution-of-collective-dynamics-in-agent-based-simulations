"""Six LLM stages that fill one graph; generated Python is never executed."""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from graph import (empty_graph, read_json, save_graph, schema_tables,
                   validate_code, validate_edges, validate_nodes, validate_phenomena)
from llm import ask, load_config


PHENOMENA = """Stage 1: identify possible emergent macroscopic phenomena from the
scenario's agent rules, interactions and evolution. Choose their number freely;
do not assume a phenomenon actually occurs. Return only {"phenomena": [...]}.
Each entry needs phenomenon_id, name and description. IDs must be unique.
Do not generate variables, edges or code at this stage. An empty array is valid
if the scenario supplies no defensible phenomenon.
"""

NODES = """Stage 2: generate distinct computable variables at micro, meso and macro
scales using the scenario, identified phenomena and available log fields.
Return only {"nodes": [...]} with node_id, name, scale (micro/meso/macro),
phenomenon_id, description, mathematical_definition, required_data,
observation_unit and time_coordinate for every node. phenomenon_id must refer
to an existing phenomenon; node_id must be unique ASCII letters/digits/_/-
starting with a letter. required_data maps actual table names to column lists.
Choose counts freely. There are NO minimum, target or fixed counts per scale
or in total. Different scales may have different counts, including zero.
Do not add variables merely to cover a scale.

Before selecting variables, consider which intermediate organizations or
collective processes could connect the scenario's individual interactions to
its macroscopic phenomena. Such objects need not already exist as named tables
or group IDs: they may be constructed from actual logged positions, identities,
interactions, attributes or time records when those fields support the definition.
Optional forms include bounded groups, connected components, interaction
communities, spatial regions or collective episodes. These are possibilities,
not prescribed objects; choose only forms justified by this scenario and schema.

Assign scale by the phenomenon's organizational support and observation unit,
not by a table name, the words local/global, or the mere use of an average.
Micro variables describe individuals, their actions or elementary interactions;
meso variables describe intermediate groups, structures, regions or collective
processes; macro variables describe system-level collective states or outcomes.
For every node, briefly justify its scale in description. Focal-agent neighborhood
statistics are allowed when justified, but do not simply relabel them as meso.

For each proposed meso variable, specify in mathematical_definition how its
analysis object is constructed from declared fields, its members or boundary,
and how the measurement is computed on that object. Use an observation_unit
that identifies the actual object. For changing groups or episodes, define
within-step identifiers; define cross-time matching only if the measurement
requires it, and do not assume persistent group IDs that are absent from logs.
Do not omit a defensible intermediate object solely because its construction
requires grouping or a graph algorithm. Do not invent groups when unsupported.

Never pad counts by copied variables, coefficient changes, repeated statistics
or equivalent definitions. Do not invent fields or unrecorded latent states.
Every mathematical definition must be computable from declared log fields.
Define indexing, grouping, windows, denominators, units, missing/empty-group
handling and any numerical constants unambiguously. Respect the schema's
sampling and before/after-update meaning. Keep runs separate when applicable.
If a tunable constant is needed, state its config key and explicit default in
the mathematical definition; do not require unprovided model parameters.
Treat JSON-string fields as opaque unless their nested schema is explicitly
provided. Do not infer undocumented nested keys from scenario text.
Return the nodes JSON only; do not output a separate object inventory, code or edges.
"""

CODE = """Stage 3: implement ONLY the requested node's exact mathematical definition.
Return only {"node_id": "...", "required_data": {...}, "python_code": "..."}.
Preserve node_id, formula and required_data. Do not substitute approximations,
placeholders or new variables. Supply one standalone Python function with the
exact signature def compute_indicator(data, config): and optional imports.
data is a dict mapping declared tables to pandas DataFrames; config is a dict.
Only use pandas, numpy and Python standard library modules. No files, network,
simulation, external tools, dynamic execution, or other node functions.
Every input access MUST immediately select literal declared columns, e.g.
data["<actual_table>"][["<actual_column>", ...]].copy(). Do not iterate over data,
use data.get, indirect table access, attribute column access or dynamic input
column lists. The placeholders here are syntax examples, not available fields.
Use local copies for transformations. Return a pandas DataFrame with an explicit
time column, observation-unit/group/run keys as applicable, and a numeric 'value'
column. Respect observation_unit, time_coordinate, run boundaries and missing
data handling. Config keys/defaults must be those already defined in the formula.
No invocation or print statements. Code will be parsed, never run by this program.
"""

EDGES = """Generate ONLY {direction} candidate dynamic relations among existing nodes.
Allowed scale pairs: {pairs}.
Use the scenario and mathematical definitions to explain a plausible dynamic
mechanism from source to target. Algebraic identity or sharing a data column is
not by itself a dynamic mechanism. Return only {{"edges": [...]}}; each entry
has source, target and semantic_rationale. Endpoints must be distinct existing
node IDs. Do not add or revise nodes. Do not include significance, tests, lag,
weights or claims of proven causality. Edge IDs, direction and the fixed type
semantic_candidate are assigned locally. Use an empty array if no relation is
defensible. Do not force connectivity. Feedback loops, opposite directed edges
and isolated nodes are allowed. Do not repeat existing endpoint pairs.
"""


def generate_graph(scenario_path, schema_path, config_path, output_dir, profile=None):
    output_dir = Path(output_dir)
    graph_path = output_dir / "causal_graph.json"
    # Each new run folder starts with its own empty graph, even before API setup.
    save_graph(graph_path, empty_graph())
    (output_dir / "indicator_code").mkdir(parents=True, exist_ok=True)
    logs = output_dir / "llm_logs"
    logs.mkdir(parents=True, exist_ok=True)
    scenario = Path(scenario_path).read_text(encoding="utf-8-sig").strip()
    if not scenario:
        raise ValueError("Scenario file is empty")
    schema = read_json(schema_path)
    tables = schema_tables(schema)
    config = load_config(Path(config_path), profile)

    print("Stage 1/6: macro phenomena", flush=True)
    graph = read_json(graph_path)
    graph["phenomena"] = ask(config, PHENOMENA,
                             {"scenario": scenario, "current_graph": graph},
                             validate_phenomena, logs, "01_phenomena")
    save_graph(graph_path, graph)

    print("Stage 2/6: cross-scale variables", flush=True)
    graph = read_json(graph_path)
    graph["nodes"] = ask(config, NODES,
                         {"scenario": scenario, "log_schema": schema, "current_graph": graph},
                         lambda value: validate_nodes(value, graph, tables), logs, "02_nodes")
    save_graph(graph_path, graph)

    print("Stage 3/6: indicator Python (syntax and field checks only)", flush=True)
    graph = read_json(graph_path)
    identifiers = [node["node_id"] for node in graph["nodes"]]
    for index, identifier in enumerate(identifiers, 1):
        graph = read_json(graph_path)
        node = next(n for n in graph["nodes"] if n["node_id"] == identifier)
        code = ask(config, CODE, {"node": node, "log_schema": schema, "current_graph": graph},
                   lambda value: validate_code(value, node, tables), logs, f"03_code_{index:04d}_{identifier}")
        node["python_code"] = code
        save_graph(graph_path, graph)
        (output_dir / "indicator_code" / f"{index:04d}_{identifier}.py").write_text(code + "\n", encoding="utf-8")

    for stage, direction, pairs in (
            (4, "upward", "micro -> meso, micro -> macro, meso -> macro"),
            (5, "downward", "macro -> meso, macro -> micro, meso -> micro"),
            (6, "same_scale", "micro -> micro, meso -> meso, macro -> macro")):
        print(f"Stage {stage}/6: {direction} semantic candidates", flush=True)
        graph = read_json(graph_path)
        edges = ask(config, EDGES.format(direction=direction, pairs=pairs),
                    {"scenario": scenario, "current_graph": graph},
                    lambda value: validate_edges(value, graph, direction), logs, f"0{stage}_{direction}")
        graph["edges"].extend(edges)
        save_graph(graph_path, graph)
    print(f"Saved {len(graph['nodes'])} nodes and {len(graph['edges'])} candidate edges: {graph_path}")
    return graph_path


def run(scenario_path, schema_path, config_path, output_dir, profile=None):
    """Keep every invocation in a new directory under the selected output root."""
    root = Path(output_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    while True:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        directory = root / f"run_{stamp}"
        try:
            directory.mkdir(exist_ok=False)
            break
        except FileExistsError:
            continue
    print(f"Run output: {directory}", flush=True)
    try:
        return generate_graph(scenario_path, schema_path, config_path, directory, profile)
    except (OSError, ValueError, RuntimeError) as exc:
        raise RuntimeError(f"{exc}\nLast saved graph: {directory / 'causal_graph.json'}") from None


def main():
    base = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, required=True, help="Natural-language scenario file")
    parser.add_argument("--log-schema", type=Path, required=True, help="Available log field definitions JSON")
    parser.add_argument("--config", type=Path, default=base / "config.yaml")
    parser.add_argument("--profile", help="Optional profile in an existing causal_graph LLM YAML")
    parser.add_argument("--output-dir", type=Path, default=base / "outputs",
                        help="Output root; each invocation creates a new run_<UTC timestamp> subfolder")
    args = parser.parse_args()
    try:
        run(args.scenario, args.log_schema, args.config, args.output_dir, args.profile)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
