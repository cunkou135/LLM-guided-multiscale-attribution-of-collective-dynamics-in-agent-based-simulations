"""Stage 1: generate or import a multiscale semantic candidate graph."""
import ast
import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path

from observation_contract import VERSION, SCHEMA, validate_contract
from stage1_graph_generation import graph as legacy
from stage1_graph_generation.llm import ask, load_config

from .common import edge_record, read_json, read_yaml, root_path, save_json, stage_cli, variant_dir
from .indicator_policy import METHODS, prepare, prompt_allowed_imports_text
from .indicators import COVASIM_METRICS, DEFINITIONS, FISH_METRICS, LAYERS, specification

LAYER_STATE = ["step", "agent_id", "quarantined"]
LEGACY_CLOCK_COLUMNS = {"source_step", "next_step"}
MAPPING_GUIDANCE = (
    "The raw observation unit and the per-run, per-step analysis series are separate. "
    "For agent, event and derived_group observations, declare the raw entity keys. "
    "When the observed entity set varies, use mapping.kind=entity_aggregate with a justified "
    "aggregation (mean, median or sum) and explicitly choose aggregation_missing=observed or propagate. "
    "For observed, reduce the available entities; for propagate, keep incomplete values missing. "
    "Use entity_select only with a fixed entity_id and entity_vector only with a nonempty, ordered "
    "list of stable entity_ids known before the run. Do not use identity or feature_vector for entities. "
    "For system observations, use entity_keys=[] and identity for one selected feature or "
    "feature_vector for multiple selected features, with aggregation and aggregation_missing both null. "
    "The analysis_definition must describe the resulting analysis series, including the reduction when used. "
    "Keep the raw mathematical measurement at its original scale. "
    "output_dimension counts raw output_features. analysis_dimension counts mapping.features, "
    "multiplied by the fixed number of entity_ids for entity_vector only."
)

def prompts():
    # Read the earlier workflow's literal prompts without running its standalone CLI.
    path = root_path("stage1_graph_generation/main.py")
    tree = ast.parse(path.read_text(encoding="utf-8"))
    wanted = {"PHENOMENA", "NODES", "CODE", "EDGES"}
    result = {
        item.targets[0].id: ast.literal_eval(item.value)
        for item in tree.body if isinstance(item, ast.Assign) and len(item.targets) == 1
        and isinstance(item.targets[0], ast.Name) and item.targets[0].id in wanted
    }
    result["CODE"] = result["CODE"].replace(
        "Only use pandas, numpy and Python standard library modules.",
        "Use only these allowed imports: " + prompt_allowed_imports_text() + ".",
    )
    result["NODES"] += (
        "\nAim for around eight meaningfully distinct variables per scale when justified. "
        "This is guidance only. Skip redundant, rescaled or trivial variables. "
        "Across generation repeats, explore distinct defensible operationalizations."
    )
    return result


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
    layers = {"contact_layers": [metric.split("_")[1]]} if metric.startswith("layer_") else {}
    return {"node_id": metric, "name": metric.replace("_", " "), "scale": scale, **layers,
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
        if model == "fish" and node_id != metric and (metric, node_id) != (
                "global_polarization", "A02_global_heading_polarization"):
            raise ValueError(f"{metric}: a proxy cannot replace the fixed outcome definition")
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


def node_draft(payload, graph, tables, model):
    nodes = legacy.validate_nodes(payload, graph, tables)
    anchors = set(graph["macro_node_map"].values())
    for original, node in zip(payload["nodes"], nodes, strict=True):
        if node["node_id"] in anchors:
            raise ValueError("Fixed macro anchors already exist; omit them from the response")
        node["analysis_contract"] = original.get("analysis_contract")
        if model == "covasim":
            layers = original.get("contact_layers", [])
            if not isinstance(layers, list) or any(layer not in LAYERS for layer in layers):
                raise ValueError("contact_layers must contain only h, s, w or c")
            node["contact_layers"] = list(dict.fromkeys(layers))
    return nodes


def resolve_node_contracts(nodes, llm, logs, contract_context):
    invalid = {}
    for node in nodes:
        try:
            validate_contract(node["analysis_contract"])
        except ValueError as error:
            invalid[node["node_id"]] = {"node": node, "validation_error": str(error)}
    if not invalid:
        return nodes

    def validate_repairs(payload):
        repairs = {}
        for item in legacy.response_items(payload, "contracts"):
            identifier = legacy.text_field(item, "node_id")
            if identifier not in invalid or identifier in repairs:
                raise ValueError(f"Unexpected or duplicate repair node_id: {identifier}")
            try:
                repairs[identifier] = validate_contract(item.get("analysis_contract"))
            except ValueError as error:
                raise ValueError(f"{identifier}: {error}") from error
        if set(repairs) != set(invalid):
            raise ValueError(f"Missing contract repairs for {', '.join(sorted(set(invalid) - set(repairs)))}")
        return repairs

    print(f"  Repairing {len(invalid)} of {len(nodes)} node contracts", flush=True)
    repairs = ask(
        llm, "Return only {\"contracts\": [{\"node_id\": \"...\", \"analysis_contract\": {...}}]}. "
        "Supply exactly one fixed contract for each requested node_id. Preserve raw measurements, "
        "units, entity keys, output features and timing where already defined. "
        "Choose each analysis mapping according to the node's mechanism and explain it. " + MAPPING_GUIDANCE,
        {**contract_context, "nodes_to_repair": list(invalid.values())},
        validate_repairs, logs, "02_node_contracts",
    )
    return [dict(node, analysis_contract=repairs.get(node["node_id"], node["analysis_contract"])) for node in nodes]


def generate(model, item, llm, output, repeat=0, checkpoint=None):
    rules = prompts()
    context = {"scenario": root_path(item["scenario_path"]).read_text(encoding="utf-8-sig"),
               "generation_repeat_index": repeat}
    schema = read_json(root_path(item["schema_path"]))
    tables = legacy.schema_tables(schema)
    logs = output / "llm_logs"
    state = read_json(checkpoint) if checkpoint and checkpoint.is_file() else {
        "graph": legacy.empty_graph(), "completed": [],
    }
    graph, completed = state["graph"], state["completed"]

    def finish(step):
        completed.append(step)
        if checkpoint:
            save_json(checkpoint, state)

    if "phenomena" not in completed:
        graph["phenomena"] = ask(llm, rules["PHENOMENA"], context, legacy.validate_phenomena, logs, "01_phenomena")
        append_targets(graph, model, item["macro_targets"], {})
        finish("phenomena")
    anchor_ids = set(graph["macro_node_map"].values())
    anchors = [node for node in graph["nodes"] if node["node_id"] in anchor_ids]

    if "nodes" not in completed:
        contract_context = {
            **context, "analysis_contract_schema": SCHEMA,
            "analysis_contract_examples": {
                "entity_aggregate": contract("agent", ["agent_id"]),
                "system_identity": contract("system"),
            },
        }
        if "node_draft" not in completed:
            state["node_draft"] = ask(
                llm, rules["NODES"] + "\nSupply an analysis_contract on every node using the supplied schema. "
                "Omit the fixed nodes and use only data available through the current step. "
                + MAPPING_GUIDANCE
                + (" Set contact_layers on each node to the contact layers actually used from the logs: "
                   "h, s, w or c. Use [] for metrics without specific layers." if model == "covasim" else ""),
                {**contract_context, "phenomena": graph["phenomena"], "fixed_nodes": anchors, "log_schema": schema},
                lambda payload: node_draft(payload, graph, tables, model), logs, "02_nodes",
            )
            finish("node_draft")
        graph["nodes"] += resolve_node_contracts(state["node_draft"], llm, logs, contract_context)
        finish("nodes")
    for node in graph["nodes"]:
        code_step = f"code:{node['node_id']}"
        if node["node_id"] in anchor_ids or code_step in completed:
            continue
        def validate_code(payload):
            code = legacy.validate_code(payload, node, tables)
            prepare(code, node, tables)
            return code

        try:
            node["python_code"] = ask(
                llm, rules["CODE"] + "\nReturn the entity keys and named numeric features from analysis_contract. "
                "Do not include run_id in outputs. The numeric AST allows literal projections, NumPy/pandas, "
                "numerical methods listed in the context, ordinary loops and local functions.",
                {"node": node, "log_schema": schema, "allowed_attributes": sorted(METHODS),
                 "allowed_imports": prompt_allowed_imports_text()},
                validate_code, logs, f"03_code_{node['node_id']}",
            )
            node["implementation_status"] = "available"
        except RuntimeError as error:
            node["implementation_status"] = "unavailable"
            node["failure_reason"] = str(error)
        finish(code_step)

    for phase, direction, pairs in (
        (4, "upward", "micro->meso, micro->macro, meso->macro"),
        (5, "downward", "macro->meso, macro->micro, meso->micro"),
        (6, "same_scale", "micro->micro, meso->meso, macro->macro"),
    ):
        if direction in completed:
            continue
        graph["edges"] += ask(
            llm, rules["EDGES"].format(direction=direction, pairs=pairs)
            + "\nInclude semantic_confidence on a 0–1 ordinal confidence scale.",
            {**context, "current_graph": compact(graph)},
            lambda payload: semantic_payload(payload, graph, direction), logs, f"0{phase}_{direction}",
        )
        finish(direction)
    return graph


def compact(graph):
    return {**graph, "nodes": [
        {key: value for key, value in node.items() if key != "python_code"} for node in graph["nodes"]
    ]}


def camp_b(graph, method, llm, scenario, output, default_lag, checkpoint=None):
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
            calls = read_json(checkpoint) if checkpoint and checkpoint.is_file() else {}
            for target in nodes:
                sources = [node for node in nodes if node["node_id"] != target["node_id"]]
                allowed = {(node["node_id"], target["node_id"]) for node in sources}
                identifier = target["node_id"]
                if identifier not in calls:
                    calls[identifier] = ask(llm, instruction + " Judge each source and target pair independently.",
                                 {"scenario": scenario, "target": target, "sources": sources},
                                 lambda payload: validate(payload, allowed), logs, f"{method}_{identifier}")
                    if checkpoint:
                        save_json(checkpoint, calls)
                edges.extend(calls[identifier])
        else:
            edges = ask(llm, instruction + " Reason through the possible multiscale paths before selecting edges.",
                        {"scenario": scenario, "nodes": nodes}, validate, logs, method)
    save_json(output / f"camp_b_{method}_graph.json", {"nodes": nodes, "edges": edges})


def profile_plan(experiment, model):
    if experiment.mode == "smoke":
        return [("mock", None)], 1
    if not experiment.llm_path.is_file() and experiment.config[model].get("reuse_stage1_graph"):
        return [("imported", None)], 1
    config = read_yaml(experiment.llm_path)
    names = list(dict.fromkeys(config.get("eval_profiles") or [config.get("active_profile", "imported")]))
    repeats = config.get("n_llm_repeats", 3)
    if type(repeats) is not int or repeats < 1:
        raise ValueError("n_llm_repeats must be a positive integer")
    return [(name, None if name in ("mock", "imported")
             or config.get("profiles", {}).get(name, {}).get("provider") == "mock"
             else load_config(experiment.llm_path, name)) for name in names], repeats


def cache_key(experiment, model):
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

    item = experiment.config[model]
    plan, repeats = profile_plan(experiment, model)
    legacy_path = item.get("reuse_stage1_graph")
    profile_ids = [(name, {key: cfg.get(key) for key in ("provider", "model", "temperature", "reasoning_effort")}
                    if cfg else None) for name, cfg in plan]
    inputs = [
        model, digest(root_path(item["scenario_path"])), digest(root_path(item["schema_path"])),
        [str(legacy_path), digest(root_path(legacy_path))] if legacy_path else None,
        item["macro_targets"], item.get("macro_node_map", {}), profile_ids, repeats,
        digest(Path(__file__)), digest(Path(__file__).with_name("indicator_policy.py")),
        prompts(), SCHEMA, item.get("complete_imported_target_edges", True),
        sorted(set(experiment.config["baselines"]) & {"llm_pairwise", "llm_cot"}),
    ]
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode("utf-8")).hexdigest()


def complete_imported_targets(graph, item, llm, scenario, output):
    covered = {edge["target"] for edge in graph["edges"]}
    missing = set(graph["macro_node_map"].values()) - covered
    if missing and llm and item.get("complete_imported_target_edges", True):
        for direction, pairs in (("upward", "micro->macro, meso->macro"), ("same_scale", "macro->macro")):
            def validate(payload):
                if any(edge.get("target") not in missing for edge in legacy.response_items(payload, "edges")):
                    raise ValueError("Only the listed fixed outcomes may receive new candidate edges")
                return semantic_payload(payload, graph, direction)
            edges = ask(llm, prompts()["EDGES"].format(direction=direction, pairs=pairs),
                        {"scenario": scenario, "current_graph": compact(graph), "allowed_targets": sorted(missing)},
                        validate, output / "llm_logs", f"import_targets_{direction}")
            graph["edges"].extend(edges)
    added = {edge["target"] for edge in graph["edges"]} - covered
    for node in graph["nodes"]:
        if node["node_id"] in missing:
            node["candidate_coverage"] = (
                "llm_completed" if node["node_id"] in added else "missing_offline_import" if llm is None
                else "llm_no_supported_proposal" if item.get("complete_imported_target_edges", True)
                else "missing_completion_disabled"
            )


def run(experiment):
    for model in experiment.models:
        item = experiment.config[model]
        plan, repeats = profile_plan(experiment, model)
        key = cache_key(experiment, model)
        index_file = experiment.directory(model) / "stage1_index.json"
        if index_file.is_file():
            cached = read_json(index_file)
            methods = sorted(set(experiment.config["baselines"]) & {"llm_pairwise", "llm_cot"})
            if cached.get("cache_key") == key and all(
                all((variant_dir(experiment, model, entry["index"]) / name).is_file()
                    for name in ["stage1_semantic_graph.json", *(f"camp_b_{method}_graph.json" for method in methods)])
                for entry in cached["graphs"]
            ):
                print(f"{model}: reusing {len(cached['graphs'])} frozen Stage 1 graphs", flush=True)
                continue
        entries = []
        for name, llm in plan:
            for repeat in range(repeats):
                index = len(entries)
                output = variant_dir(experiment, model, index)
                checkpoint = output / "semantic_checkpoints" / key
                scenario = root_path(item["scenario_path"]).read_text(encoding="utf-8-sig")
                final_checkpoint = checkpoint / "candidate.json"
                print(f"{model}: Stage 1 profile {name}, repeat {repeat + 1}/{repeats}", flush=True)
                if final_checkpoint.is_file():
                    graph = read_json(final_checkpoint)
                elif item.get("reuse_stage1_graph"):
                    graph = import_graph(root_path(item["reuse_stage1_graph"]), model, item)
                    complete_imported_targets(graph, item, llm, scenario, output)
                elif llm is None:
                    graph = mock_graph(model, item["macro_targets"])
                else:
                    graph = generate(model, item, llm, output, repeat, checkpoint / "generation.json")
                graph["profile"] = name
                graph["repeat_idx"] = repeat
                save_json(final_checkpoint, graph)
                save_json(output / "stage1_semantic_graph.json", graph)
                for node in graph["nodes"]:
                    identifier = node["node_id"]
                    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", identifier):
                        raise ValueError(f"Invalid indicator identifier: {identifier}")
                    if node.get("python_code"):
                        destination = output / "indicator_code" / f"{identifier}.py"
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        destination.write_text(node["python_code"], encoding="utf-8")
                for method in ("llm_pairwise", "llm_cot"):
                    if method in experiment.config["baselines"]:
                        frozen = checkpoint / f"{method}.json"
                        published = output / f"camp_b_{method}_graph.json"
                        if not frozen.is_file():
                            camp_b(graph, method, llm, scenario, output, 1, checkpoint / f"{method}_calls.json")
                            save_json(frozen, read_json(published))
                        else:
                            save_json(published, read_json(frozen))
                entries.append({"index": index, "profile": name, "repeat_idx": repeat})
        save_json(index_file, {"graphs": entries, "cache_key": key})


if __name__ == "__main__":
    stage_cli(run, __doc__)
