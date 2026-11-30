"""Static rules for the numeric subset used by generated indicator functions."""
import ast
import builtins
from types import SimpleNamespace

import numpy as np
import pandas as pd

from stage1_graph_generation.graph import validate_code
from .indicators import measure

NUMPY = frozenset("""
abs all any arange arctan2 array asarray clip column_stack concatenate cos diff empty
exp fill_diagonal flatnonzero float64 full hypot inf int64 isfinite isnan lexsort log log1p
max mean median min nan nanmean nanstd ones percentile pi quantile round sin sort
sqrt square std sum unique var where zeros
""".split())
PANDAS = frozenset("DataFrame Series Index NA concat isna notna to_numeric".split())
METHODS = frozenset("""
abs add all any append arange arctan2 array asarray assign astype between clip column_stack
columns copy cos count cumcount cumsum diff drop drop_duplicates dropna empty eq exp
fill_diagonal fillna flatnonzero full ge get groupby gt head hypot idxmax idxmin iloc index
isin isna isnan items itertuples keys le lexsort loc log max mean median merge min nan
ne ngroup notna nunique pow quantile reindex rename reset_index round select_dtypes shape
shift sin size sort sort_index sort_values sqrt std sum tail to_frame to_list to_numpy
tolist unique update values var where zeros
""".split()) | NUMPY | PANDAS
SCALAR_REDUCERS = frozenset("sum min max mean median std var size count nunique".split())
SAFE_BUILTINS = {
    name: getattr(builtins, name) for name in (
        "abs", "all", "any", "bool", "dict", "enumerate", "float", "int", "isinstance",
        "len", "list", "max", "min", "range", "round", "set", "sorted", "str", "sum",
        "tuple", "zip", "KeyError", "TypeError", "ValueError", "ZeroDivisionError", "Exception",
    )
}
FORBIDDEN = (
    ast.AsyncFor, ast.AsyncFunctionDef, ast.AsyncWith, ast.Await, ast.ClassDef, ast.Delete,
    ast.Global, ast.Nonlocal, ast.With, ast.Yield, ast.YieldFrom,
)
PROTECTED = {"data", "config", "np", "pd", "measure"}


def check_aggregation(node):
    # Pandas can dispatch arbitrary method names from an aggregation string.
    if node.args or not node.keywords:
        raise ValueError("agg requires literal named (column, reducer) arguments")
    for keyword in node.keywords:
        value = keyword.value
        if (keyword.arg is None or not isinstance(value, ast.Tuple) or len(value.elts) != 2
                or not all(isinstance(item, ast.Constant) for item in value.elts)
                or value.elts[1].value not in SCALAR_REDUCERS):
            raise ValueError("agg only supports named literal scalar reductions")


def prepare(code, node, tables):
    validate_code({"node_id": node["node_id"], "required_data": node["required_data"],
                   "python_code": code}, node, tables)
    tree = ast.parse(code)
    if len(list(ast.walk(tree))) > 24000:
        raise ValueError("Indicator program is too large")
    for item in ast.walk(tree):
        if isinstance(item, FORBIDDEN):
            raise ValueError(f"Unsupported indicator syntax: {type(item).__name__}")
        if isinstance(item, ast.Name) and item.id.startswith("__"):
            raise ValueError("Private Python names are unavailable")
        if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store) and item.id in PROTECTED:
            raise ValueError(f"Protected indicator name: {item.id}")
        if isinstance(item, ast.Attribute) and item.attr not in METHODS | {"agg", "float64", "int64", "inf", "pi"}:
            raise ValueError(f"Unsupported numeric attribute: {item.attr}")
        if isinstance(item, ast.Attribute) and item.attr == "agg":
            direct = any(isinstance(call, ast.Call) and call.func is item for call in ast.walk(tree))
            if not direct:
                raise ValueError("agg cannot be stored or passed as a callable")
        if isinstance(item, ast.Call):
            if not isinstance(item.func, (ast.Name, ast.Attribute)):
                raise ValueError("Calls must use a declared function name or a numerical method")
            if isinstance(item.func, ast.Attribute) and item.func.attr == "agg":
                check_aggregation(item)
        if isinstance(item, ast.Import) and any((alias.name, alias.asname) not in {
            ("numpy", "np"), ("pandas", "pd"),
        } for alias in item.names):
            raise ValueError("Imports must be import numpy as np or import pandas as pd")
        if isinstance(item, ast.ImportFrom):
            if item.level or item.module != "nc_suite.indicators" or [(a.name, a.asname) for a in item.names] != [("measure", None)]:
                raise ValueError("Unsupported import")
        if isinstance(item, (ast.Import, ast.ImportFrom)) and item not in tree.body:
            raise ValueError("Imports are only supported at module scope")
        if isinstance(item, ast.FunctionDef) and (item.decorator_list or item.name.startswith("__")):
            raise ValueError("Decorators and private Python names are unavailable")
    tree.body = [item for item in tree.body if not isinstance(item, (ast.Import, ast.ImportFrom))]
    return compile(tree, "<indicator>", "exec")


def execute(code, node, data, config, tables):
    namespaces = {
        "__builtins__": SAFE_BUILTINS,
        "np": SimpleNamespace(**{name: getattr(np, name) for name in NUMPY}),
        "pd": SimpleNamespace(**{name: getattr(pd, name) for name in PANDAS}),
        "measure": measure,
    }
    exec(prepare(code, node, tables), namespaces)
    return namespaces["compute_indicator"](data, config)
