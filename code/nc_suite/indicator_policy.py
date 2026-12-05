"""Static rules for the numeric subset used by generated indicator functions."""
import ast
import builtins
import collections
import itertools
import math
from types import SimpleNamespace

import numpy as np
import pandas as pd

from stage1_graph_generation.graph import validate_code
from .indicators import (
    alarm_components, alarm_contact_degrees, connected_components_from_edges, fish_components,
    knn_indices, local_alignment_dispersion, measure, nearest_fish_distances,
    spatial_components_from_coords, spatial_pair_counts, spatial_spacing_cv,
)

NUMPY = frozenset("""
abs all any arange arctan2 array asarray clip column_stack concatenate cos diff empty
exp floor fill_diagonal flatnonzero float64 full hypot inf int64 isfinite isnan lexsort log log1p
max mean median min nan nanmean nanstd ones percentile pi quantile round sin sort
sqrt square std sum unique var where zeros
""".split())
PANDAS = frozenset("DataFrame Series Index NA concat isna notna to_numeric".split())
MATH = frozenset("sqrt log log2 log1p exp sin cos atan2 hypot pi isfinite isnan floor ceil fabs".split())
MODULES = {
    ("numpy", "np"): SimpleNamespace(**{name: getattr(np, name) for name in NUMPY}),
    ("pandas", "pd"): SimpleNamespace(**{name: getattr(pd, name) for name in PANDAS}),
    ("math", None): SimpleNamespace(**{name: getattr(math, name) for name in MATH}),
}
SYMBOLS = {
    "math": {name: getattr(math, name) for name in MATH},
    "collections": {name: getattr(collections, name) for name in ("deque", "defaultdict", "Counter")},
    "itertools": {name: getattr(itertools, name) for name in ("combinations", "permutations", "product")},
    "nc_suite.indicators": {value.__name__: value for value in
                            (measure, fish_components, connected_components_from_edges, knn_indices,
                             spatial_components_from_coords, nearest_fish_distances, alarm_contact_degrees,
                             alarm_components, spatial_spacing_cv, spatial_pair_counts, local_alignment_dispersion)},
}
METHODS = frozenset("""
abs add all any append arange arctan2 array asarray assign astype between clip column_stack
columns copy cos count cumcount cumsum diff drop drop_duplicates dropna empty eq exp
fill_diagonal fillna flatnonzero full ge get groupby gt head hypot idxmax idxmin iloc index
isin isna isnan items itertuples keys le lexsort loc log max mean median merge min nan
ne ngroup notna nunique pow quantile reindex rename reset_index round select_dtypes shape
shift sin size sort sort_index sort_values sqrt std sum tail to_frame to_list to_numpy
tolist unique update values var where zeros appendleft popleft pop extend extendleft
most_common elements lower
""".split()) | NUMPY | PANDAS | MATH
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
PROTECTED = {"data", "config", *(alias or module for module, alias in MODULES),
             *(name for symbols in SYMBOLS.values() for name in symbols)}


def prompt_allowed_imports_text():
    modules = [f"import {module}" + (f" as {alias}" if alias else "") for module, alias in MODULES]
    symbols = [f"from {module} import {', '.join(sorted(values))}" for module, values in SYMBOLS.items()]
    return "; ".join(modules + symbols)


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
        if isinstance(item, ast.Attribute) and item.attr == "lower":
            if not any(isinstance(call, ast.Call) and call.func is item and not call.args and not call.keywords
                       for call in ast.walk(tree)):
                raise ValueError("lower requires a direct call without arguments")
        if isinstance(item, ast.Attribute) and item.attr == "agg":
            direct = any(isinstance(call, ast.Call) and call.func is item for call in ast.walk(tree))
            if not direct:
                raise ValueError("agg cannot be stored or passed as a callable")
        if isinstance(item, ast.Call):
            if not isinstance(item.func, (ast.Name, ast.Attribute)):
                raise ValueError("Calls must use a declared function name or a numerical method")
            if isinstance(item.func, ast.Attribute) and item.func.attr == "agg":
                check_aggregation(item)
        if isinstance(item, ast.Import) and any((alias.name, alias.asname) not in MODULES for alias in item.names):
            raise ValueError("Imports must use the allowed module names and aliases")
        if isinstance(item, ast.ImportFrom):
            if item.level or any(a.asname or a.name not in SYMBOLS.get(item.module, {}) for a in item.names):
                raise ValueError("Unsupported import")
        if isinstance(item, (ast.Import, ast.ImportFrom)) and item not in tree.body:
            raise ValueError("Imports are only supported at module scope")
        if isinstance(item, ast.FunctionDef) and (item.decorator_list or item.name.startswith("__")):
            raise ValueError("Decorators and private Python names are unavailable")
    tree.body = [item for item in tree.body if not isinstance(item, (ast.Import, ast.ImportFrom))]
    class StringMethods(ast.NodeTransformer):
        def visit_Call(self, call):
            self.generic_visit(call)
            if isinstance(call.func, ast.Attribute) and call.func.attr == "lower":
                return ast.copy_location(ast.Call(func=ast.Name(id="__safe_lower", ctx=ast.Load()),
                                                  args=[call.func.value], keywords=[]), call)
            return call
    return compile(ast.fix_missing_locations(StringMethods().visit(tree)), "<indicator>", "exec")


def _numpy_reducer_import(name, globals=None, locals=None, fromlist=(), level=0):
    # ndarray.mean/std use CPython's implicit import hook in the caller's globals.
    if level == 0 and name in {"numpy.core._methods", "numpy._core._methods"}:
        return builtins.__import__(name, globals, locals, fromlist, level)
    raise ImportError("Unsupported runtime dependency")


def execute(code, node, data, config, tables):
    namespaces = {
        "__safe_lower": str.lower,
        "__builtins__": {**SAFE_BUILTINS, "__import__": _numpy_reducer_import},
        **{alias or module: value for (module, alias), value in MODULES.items()},
        **{name: value for symbols in SYMBOLS.values() for name, value in symbols.items()},
    }
    exec(prepare(code, node, tables), namespaces)
    return namespaces["compute_indicator"](data, config)
