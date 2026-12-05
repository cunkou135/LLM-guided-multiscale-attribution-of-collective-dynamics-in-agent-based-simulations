"""One candidate graph, small stage validators, and non-executing code checks."""
import ast
import json
import re
from pathlib import Path


SCALES = {"micro": 0, "meso": 1, "macro": 2}
NODE_FIELDS = (
    "node_id", "name", "scale", "phenomenon_id", "description",
    "mathematical_definition", "required_data", "observation_unit", "time_coordinate",
)


def empty_graph():
    return {"schema_version": "1.0", "phenomena": [], "nodes": [], "edges": []}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save_graph(path, graph):
    """Replace the sole formal JSON only after its complete write succeeds."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(graph, ensure_ascii=False, indent=2,
                                    allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def text_field(item, key):
    value = item.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a nonempty string")
    return value


def schema_tables(schema):
    """Accept {tables: {name: {fields: ...}}} or a native field_catalog.json."""
    if not isinstance(schema, dict):
        raise ValueError("Log schema must be an object")
    tables = schema.get("tables", schema)
    if not isinstance(tables, dict) or not tables:
        raise ValueError("Log schema must contain available tables")
    result = {}
    for name, table in tables.items():
        if not isinstance(name, str) or not name or not isinstance(table, dict):
            raise ValueError("Each table must have a name and an object definition")
        fields = table.get("fields", table)
        if not isinstance(fields, dict) or not fields:
            raise ValueError(f"{name}: missing field definitions")
        for field, definition in fields.items():
            if not isinstance(field, str) or not field or not isinstance(definition, dict):
                raise ValueError(f"{name}.{field}: supply type and description, not just a dtype")
            text_field(definition, "type")
            text_field(definition, "description")
        result[name] = fields
    return result


def validate_required(required, tables):
    if not isinstance(required, dict) or not required:
        raise ValueError("required_data must map available tables to nonempty column lists")
    for table, fields in required.items():
        if table not in tables:
            raise ValueError(f"Unknown input table: {table}")
        if (not isinstance(fields, list) or not fields
                or any(not isinstance(f, str) for f in fields)):
            raise ValueError(f"{table}: columns must be a nonempty list of strings")
        if len(fields) != len(set(fields)) or set(fields) - set(tables[table]):
            raise ValueError(f"{table}: duplicate or unknown columns in {fields}")


def response_items(payload, key):
    if not isinstance(payload, dict) or set(payload) != {key}:
        raise ValueError(f"Return only an object with key {key!r}")
    items = payload[key]
    if not isinstance(items, list) or any(not isinstance(x, dict) for x in items):
        raise ValueError(f"{key} must be an array of objects")
    return items


def validate_phenomena(payload):
    items = response_items(payload, "phenomena")
    result, identifiers = [], set()
    for item in items:
        clean = {key: text_field(item, key) for key in
                 ("phenomenon_id", "name", "description")}
        if clean["phenomenon_id"] in identifiers:
            raise ValueError("Duplicate phenomenon_id")
        identifiers.add(clean["phenomenon_id"])
        result.append(clean)
    return result


def validate_nodes(payload, graph, tables):
    result, identifiers, definitions = [], set(), set()
    phenomena = {p["phenomenon_id"] for p in graph["phenomena"]}
    for item in response_items(payload, "nodes"):
        clean = {key: text_field(item, key) for key in NODE_FIELDS if key != "required_data"}
        identifier = clean["node_id"]
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", identifier) or identifier in identifiers:
            raise ValueError("node_id must be unique and use ASCII letters, digits, '_' or '-'")
        if clean["scale"] not in SCALES:
            raise ValueError("scale must be micro, meso or macro")
        if clean["phenomenon_id"] not in phenomena:
            raise ValueError(f"{identifier}: unknown phenomenon_id")
        required = item.get("required_data")
        validate_required(required, tables)
        clean["required_data"] = required
        definition = re.sub(r"\s+", "", clean["mathematical_definition"]).casefold()
        if definition in definitions:
            raise ValueError("Repeated mathematical definition; do not pad node counts")
        definitions.add(definition)
        identifiers.add(identifier)
        result.append(clean)
    return result


def validate_code(payload, node, tables):
    if not isinstance(payload, dict) or set(payload) != {"node_id", "python_code", "required_data"}:
        raise ValueError("Return node_id, python_code and required_data only")
    if payload["node_id"] != node["node_id"]:
        raise ValueError("Code response must refer to the requested node")
    validate_required(payload["required_data"], tables)
    expected = {table: set(fields) for table, fields in node["required_data"].items()}
    if {table: set(fields) for table, fields in payload["required_data"].items()} != expected:
        raise ValueError("Code generation must preserve the node's required_data and formula")
    code = text_field(payload, "python_code")
    tree = ast.parse(code)  # Parse only: never compile, import or execute generated code.
    functions = [x for x in tree.body if isinstance(x, ast.FunctionDef)]
    if len(functions) != 1 or functions[0].name != "compute_indicator":
        raise ValueError("Supply exactly one function: def compute_indicator(data, config)")
    function = functions[0]
    args = function.args
    if ([x.arg for x in args.args] != ["data", "config"] or args.posonlyargs
            or args.vararg or args.kwarg or args.kwonlyargs or args.defaults
            or function.decorator_list):
        raise ValueError("Function signature must be compute_indicator(data, config)")
    if any(not isinstance(x, (ast.Import, ast.ImportFrom, ast.FunctionDef)) for x in tree.body):
        raise ValueError("At module level, supply imports and the function only")
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    accessed = set()
    for value in ast.walk(tree):
        if not isinstance(value, ast.Name) or value.id != "data":
            continue
        table_access = parents.get(value)
        if (not isinstance(table_access, ast.Subscript) or table_access.value is not value
                or not isinstance(table_access.slice, ast.Constant)
                or not isinstance(table_access.slice.value, str)):
            raise ValueError('Access inputs only with data["table"][["column", ...]]')
        table = table_access.slice.value
        projection = parents.get(table_access)
        if not isinstance(projection, ast.Subscript) or projection.value is not table_access:
            raise ValueError("Immediately select literal input columns from every input table")
        selection = projection.slice
        if isinstance(selection, ast.Constant) and isinstance(selection.value, str):
            columns = [selection.value]
        elif isinstance(selection, (ast.List, ast.Tuple)) and all(
                isinstance(x, ast.Constant) and isinstance(x.value, str) for x in selection.elts):
            columns = [x.value for x in selection.elts]
        else:
            raise ValueError("Input column selection must use literal strings")
        if table not in expected or not columns or set(columns) - expected[table]:
            raise ValueError(f"Undeclared table/column reference: {table}, {columns}")
        accessed.add(table)
    if accessed != set(expected):
        raise ValueError("The function must use the tables declared in required_data")
    return code


def validate_edges(payload, graph, direction):
    nodes = {n["node_id"]: n for n in graph["nodes"]}
    result, seen = [], {(e["source"], e["target"]) for e in graph["edges"]}
    for item in response_items(payload, "edges"):
        source, target = text_field(item, "source"), text_field(item, "target")
        rationale = text_field(item, "semantic_rationale")
        if source not in nodes or target not in nodes or source == target:
            raise ValueError("Edge endpoints must be distinct existing nodes")
        difference = SCALES[nodes[target]["scale"]] - SCALES[nodes[source]["scale"]]
        actual = "upward" if difference > 0 else "downward" if difference < 0 else "same_scale"
        if actual != direction:
            raise ValueError(f"{source} -> {target}: expected {direction}, found {actual}")
        if (source, target) in seen:
            continue
        seen.add((source, target))
        result.append({"edge_id": f"E{len(graph['edges']) + len(result) + 1}",
                       "source": source, "target": target, "scale_direction": direction,
                       "semantic_rationale": rationale, "relation_type": "semantic_candidate"})
    return result
