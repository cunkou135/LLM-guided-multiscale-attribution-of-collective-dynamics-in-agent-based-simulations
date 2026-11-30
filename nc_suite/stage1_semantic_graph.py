"""Stage 1: generate or import a multiscale semantic candidate graph."""
import ast
import re
from copy import deepcopy

from observation_contract import VERSION, SCHEMA, validate_contract
from stage1_graph_generation import graph as legacy
from stage1_graph_generation.llm import ask, load_config

from .common import edge_record, read_json, read_yaml, root_path, save_json, stage_cli, variant_dir
from .indicator_policy import METHODS, prepare
from .indicators import COVASIM_METRICS, DEFINITIONS, FISH_METRICS, LAYERS, specification

LAYER_STATE = ["step", "agent_id", "quarantined"]
LEGACY_CLOCK_COLUMNS = {"source_step", "next_step"}

def prompts():
    # Read the earlier workflow's literal prompts without running its standalone CLI.
    path = root_path("stage1_graph_generation/main.py")
    tree = ast.parse(path.read_text(encoding="utf-8"))
    wanted = {"PHENOMENA", "NODES", "CODE", "EDGES"}
    return {
        item.targets[0].id: ast.literal_eval(item.value)
        for item in tree.body if isinstance(item, ast.Assign) and len(item.targets) == 1
        and isinstance(item.targets[0], ast.Name) and item.targets[0].id in wanted
    }


def contract(unit, keys=(), *, inferred=False, window=0):
    aggregation = bool(keys)
    return validate_contract({
        "version": VERSION, "observation_unit": unit, "entity_keys": list(keys),
        "time_coordinate": "step", "sampling_interval_steps": 1, "temporal_window_steps": window,
        "output_features": ["value"], "output_dimension": 1, "analysis_dimension": 1,
        "missing_policy": "Keep missing observations explicit; use observed entities for a mean.",
        "analysis_definition": "Mean of observed entity measurements per step." if aggregation else
        "Measured quantity at each recorded step.",
        "mechanism_scale_rationale": "Imported observation unit and recorded entity keys."
        if inferred else "Defined from the organizational unit measured by the indicator.",
        "mapping": {"kind": "entity_aggregate" if aggregation else "identity",
                    "aggregation": "mean" if aggregation else None,
                    "aggregation_missing": "observed" if aggregation else None,
                    "features": ["value"], "entity_ids": [], "entity_id": None},
    })


def fixed_node(metric, phenomenon_id):
    table, fields = specification(metric)
    if metric.startswith(("fish_", "tested_", "quarantined_")):
        scale, unit, keys = "micro", "agent", ["agent_id"]
    elif metric.startswith("component_"):
        scale, unit, keys = "meso", "derived_group", ["group_id"]
    elif metric.startswith("layer_"):
        scale, unit, keys = "meso", "derived_group", ["group_id"]
    else:
        scale, unit, keys = "macro", "system", []
    required = {table: fields}
    state_code, state_argument = "", ""
    if metric.startswith("layer_"):
        required["agent_states"] = LAYER_STATE
        state_code = f'    states = data["agent_states"][{LAYER_STATE!r}].copy()\n'
        state_argument = ", states"
    code = (
        'from nc_suite.indicators import measure\n\n'
        'def compute_indicator(data, config):\n'
        f'    frame = data[{table!r}][{fields!r}].copy()\n'
        f'{state_code}    return measure({metric!r}, frame, config{state_argument})\n'
    )
    return {"node_id": metric, "name": metric.replace("_", " "), "scale": scale,
            "phenomenon_id": phenomenon_id, "description": DEFINITIONS[metric],
            "mathematical_definition": DEFINITIONS[metric], "required_data": required,
            "observation_unit": unit, "time_coordinate": "step", "python_code": code,
            "analysis_contract": contract(unit, keys), "implementation_status": "available"}


def append_targets(graph, model, target_names, bindings):
    names = {node["node_id"]: node for node in graph["nodes"]}
    known = FISH_METRICS if model == "fish" else COVASIM_METRICS
    if set(target_names) - set(known):
        raise ValueError(f"{model}: unknown fixed macro target")
    if model == "fish" and "A02_global_heading_polarization" in names:
        bindings.setdefault("global_polarization", "A02_global_heading_polarization")
    if not graph["phenomena"]:
        graph["phenomena"].append({"phenomenon_id": "fixed_outcomes", "name": "Fixed macro outcomes",
                                   "description": "Predeclared system outcomes for forecasting."})
    for metric in target_names:
        if metric not in bindings and metric not in names:
            graph["nodes"].append(fixed_node(metric, graph["phenomena"][0]["phenomenon_id"]))
        node_id = bindings.setdefault(metric, metric)
        if node_id in names and names[node_id]["scale"] != "macro":
            raise ValueError(f"{metric}: a fixed outcome cannot use a non-macro node")
        if node_id != metric and node_id not in names:
            raise ValueError(f"{metric}: a macro node binding must reference an existing macro node")
    graph["macro_node_map"] = bindings


def mock_graph(model, targets):
    graph = legacy.empty_graph()
    phenomenon = {"phenomenon_id": "collective_outcome", "name": "Collective dynamics",
                  "description": "Macroscopic evolution measured from the native trajectories."}
    graph["phenomena"] = [phenomenon]
    if model == "fish":
        metrics = ["fish_speed", "fish_turn", "component_cohesion", "component_size"]
        pairs = [
            ("fish_speed", "component_size"), ("fish_turn", "component_cohesion"),
            ("component_cohesion", "global_polarization"), ("component_size", "cluster_count"),
            ("component_cohesion", "startled_fraction"), ("fish_speed", "startled_fraction"),
            ("global_polarization", "fish_turn"), ("component_size", "component_cohesion"),
            ("startled_fraction", "fish_speed"),
        ]
    else:
        metrics = ["tested_status", "quarantined_status", *(f"layer_{layer}_contacts" for layer in LAYERS)]
        pairs = [
            ("tested_status", "quarantined_status"), ("quarantined_status", "layer_c_contacts"),
            ("active_infectious_load", "tested_status"), ("daily_new_infections", "active_infectious_load"),
            ("layer_c_contacts", "daily_new_infections"), ("layer_w_contacts", "daily_new_infections"),
            ("layer_h_contacts", "active_infectious_load"), ("layer_s_contacts", "active_infectious_load"),
        ]
    graph["nodes"] = [fixed_node(name, phenomenon["phenomenon_id"]) for name in metrics]
    append_targets(graph, model, targets, {})
    scales = {node["node_id"]: node["scale"] for node in graph["nodes"]}
    graph["edges"] = [edge_record(a, b, scales, semantic_rationale="Predeclared offline smoke candidate.")
                      for a, b in pairs if a in scales and b in scales]
    return graph


def import_graph(path, model, item):
    graph = read_json(path)
    for node in graph["nodes"]:
        if not node.get("analysis_contract"):
            code = node.get("python_code", "")
            # Legacy sources declare their returned columns in the function itself.
            output = []
            try:
                candidates = [[child.value for child in value.elts] for value in ast.walk(ast.parse(code))
                              if isinstance(value, (ast.List, ast.Tuple))
                              and all(isinstance(child, ast.Constant) and isinstance(child.value, str)
                                      for child in value.elts)]
                output = next((columns for columns in candidates if {"run_id", "step", "value"} <= set(columns)),
                              next((columns for columns in candidates if {"step", "value"} <= set(columns)), []))
            except SyntaxError:
                pass
            clocks = set(output) & LEGACY_CLOCK_COLUMNS
            if clocks:
                node["legacy_reference_columns"] = sorted(clocks)
            if "next_step" in clocks:
                node["analysis_step_column"] = "next_step"
            if not output and model == "fish" and node["node_id"] in {
                "A09_new_fright_incidence_autocorrelation", "A10_global_polarization_sd",
            }:
                node["retrospective_only"] = True
            keys = [field for field in output if field not in {"run_id", "step", "value", *clocks}]
            unit = {"micro": "agent", "meso": "derived_group"}.get(node["scale"], "event") if keys else "system"
            node["analysis_contract"] = contract(unit, keys, inferred=True, window=int(bool(clocks)))
            node["analysis_contract_origin"] = "legacy_return_columns"
        else:
            validate_contract(node["analysis_contract"])
    graph["imported_from"] = str(path)
    append_targets(graph, model, item["macro_targets"], dict(item.get("macro_node_map", {})))
    return graph


def semantic_payload(payload, graph, direction):
    edges = legacy.validate_edges(payload, graph, direction)
    source = {(edge["source"], edge["target"]): edge for edge in payload["edges"]}
    for edge in edges:
        confidence = source[edge["source"], edge["target"]].get("semantic_confidence")
        if confidence is not None:
            if type(confidence) not in (int, float) or not 0 <= confidence <= 1:
                raise ValueError("semantic_confidence must be numeric within [0, 1]")
            edge["semantic_confidence"] = confidence
    return edges


def generate(model, item, llm, output):
    rules = prompts()
    context = {"scenario": root_path(item["scenario_path"]).read_text(encoding="utf-8-sig")}
    schema = read_json(root_path(item["schema_path"]))
    tables = legacy.schema_tables(schema)
    logs = output / "llm_logs"
    graph = legacy.empty_graph()
    graph["phenomena"] = ask(llm, rules["PHENOMENA"], context, legacy.validate_phenomena, logs, "01_phenomena")
    append_targets(graph, model, item["macro_targets"], {})
    anchors = list(graph["nodes"])

    def validate_nodes(payload):
        nodes = legacy.validate_nodes(payload, graph, tables)
        for original, node in zip(payload["nodes"], nodes, strict=True):
            if node["node_id"] in graph["macro_node_map"].values():
                raise ValueError("Fixed macro anchors already exist; omit them from the response")
            node["analysis_contract"] = validate_contract(original.get("analysis_contract"))
        return nodes

    graph["nodes"] += ask(
        llm, rules["NODES"] + "\nSupply an analysis_contract on every node using the supplied schema. "
        "Do not redefine or return the fixed nodes. Data must be available through the present time step only.",
        {**context, "phenomena": graph["phenomena"], "fixed_nodes": anchors,
         "log_schema": schema, "analysis_contract_schema": SCHEMA},
        validate_nodes, logs, "02_nodes",
    )
    for node in graph["nodes"][len(anchors):]:
        def validate_code(payload):
            code = legacy.validate_code(payload, node, tables)
            prepare(code, node, tables)
            return code

        try:
            node["python_code"] = ask(
                llm, rules["CODE"] + "\nReturn the entity keys and named numeric features from analysis_contract. "
                "Do not include run_id in outputs. The numeric AST allows literal projections, NumPy/pandas, "
                "numerical methods listed in the context, ordinary loops and local functions.",
                {"node": node, "log_schema": schema, "allowed_attributes": sorted(METHODS)},
                validate_code, logs, f"03_code_{node['node_id']}",
            )
            node["implementation_status"] = "available"
        except RuntimeError as error:
            node["implementation_status"] = "unavailable"
            node["failure_reason"] = str(error)

    for phase, direction, pairs in (
        (4, "upward", "micro->meso, micro->macro, meso->macro"),
        (5, "downward", "macro->meso, macro->micro, meso->micro"),
        (6, "same_scale", "micro->micro, meso->meso, macro->macro"),
    ):
        graph["edges"] += ask(
            llm, rules["EDGES"].format(direction=direction, pairs=pairs)
            + "\nInclude semantic_confidence on a 0–1 ordinal confidence scale.",
            {**context, "current_graph": compact(graph)},
            lambda payload: semantic_payload(payload, graph, direction), logs, f"0{phase}_{direction}",
        )
    return graph


def compact(graph):
    return {**graph, "nodes": [
        {key: value for key, value in node.items() if key != "python_code"} for node in graph["nodes"]
    ]}


def camp_b(graph, method, llm, scenario, output, default_lag):
    nodes = compact(graph)["nodes"]
    scales = {node["node_id"]: node["scale"] for node in nodes}
    if llm is None:
        selected = graph["edges"][::2] if method == "llm_pairwise" else graph["edges"][1::2]
        edges = [{**edge, "lag": default_lag} for edge in selected]
    else:
        def validate(payload, allowed=None):
            edges, seen = [], set()
            for edge in legacy.response_items(payload, "edges"):
                a, b = edge["source"], edge["target"]
                if a == b or a not in scales or b not in scales or (a, b) in seen:
                    raise ValueError("Use unique, directed pairs from the provided nodes")
                if allowed is not None and (a, b) not in allowed:
                    raise ValueError("Return only the pair under consideration")
                lag = edge.get("lag", default_lag)
                if type(lag) is not int or not 1 <= lag <= 4:
                    raise ValueError("Lag must be an integer from 1 to 4")
                seen.add((a, b))
                edges.append(edge_record(a, b, scales, lag=lag,
                                         semantic_rationale=legacy.text_field(edge, "semantic_rationale")))
            return edges

        instruction = ('Return only {"edges": [...]} with source, target, lag (1 to 4), and '
                       'semantic_rationale. Omit edges without a defensible dynamic mechanism.')
        logs = output / "llm_logs"
        if method == "llm_pairwise":
            edges = []
            for target in nodes:
                sources = [node for node in nodes if node["node_id"] != target["node_id"]]
                allowed = {(node["node_id"], target["node_id"]) for node in sources}
                edges.extend(ask(llm, instruction + " Judge each source and target pair independently.",
                                 {"scenario": scenario, "target": target, "sources": sources},
                                 lambda payload: validate(payload, allowed), logs, f"{method}_{target['node_id']}"))
        else:
            edges = ask(llm, instruction + " Reason through the possible multiscale paths before selecting edges.",
                        {"scenario": scenario, "nodes": nodes}, validate, logs, method)
    save_json(output / f"camp_b_{method}_graph.json", {"nodes": nodes, "edges": edges})


def run(experiment):
    if experiment.mode == "smoke":
        profiles, profile_names, repeats = {}, ["mock"], 1
    else:
        needs_llm = any(not experiment.config[model].get("reuse_stage1_graph") for model in experiment.models)
        needs_llm |= bool(set(experiment.config["baselines"]) & {"llm_pairwise", "llm_cot"})
        config = read_yaml(experiment.llm_path) if needs_llm else {}
        profiles = config.get("profiles", {})
        profile_names = list(dict.fromkeys(config.get("eval_profiles") or [config.get("active_profile", "imported")]))
        repeats = int(config.get("n_llm_repeats", 1))
        if repeats < 1:
            raise ValueError("n_llm_repeats must be positive")
    for model in experiment.models:
        item = experiment.config[model]
        entries = []
        for name in profile_names:
            llm = None if name in ("mock", "imported") or profiles.get(name, {}).get("provider") == "mock" else (
                load_config(experiment.llm_path, name))
            for repeat in range(repeats):
                index = len(entries)
                output = variant_dir(experiment, model, index)
                if item.get("reuse_stage1_graph"):
                    graph = import_graph(root_path(item["reuse_stage1_graph"]), model, item)
                elif llm is None:
                    graph = mock_graph(model, item["macro_targets"])
                else:
                    graph = generate(model, item, llm, output)
                graph["profile"] = name
                graph["repeat_idx"] = repeat
                save_json(output / "stage1_semantic_graph.json", graph)
                for node in graph["nodes"]:
                    identifier = node["node_id"]
                    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", identifier):
                        raise ValueError(f"Invalid indicator identifier: {identifier}")
                    if node.get("python_code"):
                        destination = output / "indicator_code" / f"{identifier}.py"
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        destination.write_text(node["python_code"], encoding="utf-8")
                scenario = root_path(item["scenario_path"]).read_text(encoding="utf-8-sig")
                for method in ("llm_pairwise", "llm_cot"):
                    if method in experiment.config["baselines"]:
                        camp_b(graph, method, llm, scenario, output, experiment.config["forecast"]["semantic_lag"])
                entries.append({"index": index, "profile": name, "repeat_idx": repeat})
        save_json(experiment.directory(model) / "stage1_index.json", {"graphs": entries})


if __name__ == "__main__":
    stage_cli(run, __doc__)
