"""Build the self-contained Stage 1 graph inspector."""
import json
from pathlib import Path
import webbrowser

from stage1_graph_generation.graph import schema_tables

from .common import cli_parser, from_args, read_json, root_path, variant_dir
from .indicator_policy import prepare


def collect(experiment):
    grouped = {}
    for model in experiment.models:
        index = read_json(experiment.directory(model) / "stage1_index.json")
        tables = schema_tables(read_json(root_path(experiment.config[model]["schema_path"])))
        grouped[model] = []
        for entry in index["graphs"]:
            graph = read_json(variant_dir(experiment, model, entry["index"]) / "stage1_semantic_graph.json")
            for node in graph["nodes"]:
                code = node.get("python_code")
                valid = False
                if code:
                    try:
                        prepare(code, node, tables)
                        valid = True
                    except (ValueError, TypeError, SyntaxError):
                        pass
                node["code_valid"] = valid
                node.setdefault("implementation_status", "available" if code else "unavailable")
            grouped[model].append({**entry, "nodes": graph["nodes"], "edges": graph["edges"],
                                   "phenomena": graph["phenomena"]})
    return grouped


def run(experiment):
    grouped = collect(experiment)
    destination = experiment.output / "stage1_viewer.html"
    destination.parent.mkdir(parents=True, exist_ok=True)
    template = Path(__file__).with_name("stage1_viewer_template.html").read_text(encoding="utf-8")
    payload = json.dumps(grouped, ensure_ascii=True).replace("<", "\\u003c")
    destination.write_text(template.replace("<!-- GRAPH_DATA -->", payload, 1), encoding="utf-8")
    for model, graphs in grouped.items():
        for graph in graphs:
            counts = {scale: sum(n["scale"] == scale for n in graph["nodes"]) for scale in ("micro", "meso", "macro")}
            up = sum(e["scale_direction"] in ("bottom_up", "upward") for e in graph["edges"])
            down = sum(e["scale_direction"] in ("top_down", "downward") for e in graph["edges"])
            print(f"{model} #{graph['index']}  phenomena={len(graph['phenomena'])}  {counts}  "
                  f"valid_code={sum(n['code_valid'] for n in graph['nodes'])}  "
                  f"up={up} down={down} intra={len(graph['edges']) - up - down}", flush=True)
    print(destination.resolve(), flush=True)
    return destination


if __name__ == "__main__":
    parser = cli_parser(__doc__)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    path = run(from_args(args))
    if args.open:
        webbrowser.open(path.resolve().as_uri())
