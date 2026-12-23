"""Validate a restricted Python function and JSON examples without executing any source."""
import ast
import json
import math
import operator as op
import re
import unicodedata

MAX_SOURCE = 8000
MAX_NODES = 800
MAX_TESTS = 24
MAX_ITEMS = 256
MAX_TEXT = 4096
MAX_REQUEST = 128 * 1024

BINARY = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.FloorDiv: op.floordiv,
          ast.Div: op.truediv, ast.Mod: op.mod}
COMPARE = {ast.Eq: op.eq, ast.NotEq: op.ne, ast.Lt: op.lt, ast.LtE: op.le,
           ast.Gt: op.gt, ast.GtE: op.ge, ast.In: lambda x, y: x in y,
           ast.NotIn: lambda x, y: x not in y, ast.Is: op.is_, ast.IsNot: op.is_not}
UNARY = {ast.USub: op.neg, ast.UAdd: op.pos, ast.Not: op.not_}
FUNCTIONS = {f.__name__: f for f in (abs, len, min, max, round, sum, str, int, float, bool,
                                      list, dict, sorted, all, any, range, enumerate, zip)}
# Only these unbound methods can be called, and only on their exact value types.
METHODS = {
    str: {f.__name__: f for f in (str.lower, str.upper, str.casefold, str.title, str.capitalize,
          str.strip, str.lstrip, str.rstrip, str.split, str.rsplit, str.splitlines, str.join,
          str.replace, str.startswith, str.endswith, str.find, str.count, str.isdigit,
          str.isalpha, str.isalnum, str.isspace, str.removeprefix, str.removesuffix)},
    dict: {f.__name__: f for f in (dict.get, dict.items, dict.keys, dict.values, dict.copy)},
    list: {f.__name__: f for f in (list.append, list.count, list.index, list.copy)},
}
METHOD_NAMES = set().union(*METHODS.values())
ALLOWED = (ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.If, ast.IfExp,
           ast.Expr, ast.Assign, ast.AugAssign, ast.Name, ast.Load, ast.Store, ast.Constant,
           ast.Call, ast.Attribute, ast.Subscript, ast.Slice, ast.List, ast.Dict, ast.Tuple,
           ast.BinOp, ast.UnaryOp, ast.Compare, ast.BoolOp, ast.And, ast.Or, ast.JoinedStr,
           ast.FormattedValue, ast.ListComp, ast.DictComp, ast.comprehension, ast.For, ast.While, ast.Break, ast.Continue, ast.Pass,
           *BINARY, *COMPARE, *UNARY)


def number(x):
    if type(x) not in (int, float, bool) or abs(x) > 10**12 or not math.isfinite(x):
        raise ValueError("Use finite numbers up to 10^12 or booleans.")
    return x


def bounded(value, *, protected=None):
    """Bound expanded trees, counting repeated references. This rejects cycles as well."""
    count = chars = 0

    def walk(x, depth):
        nonlocal count, chars
        count += 1
        if depth > 8 or count > 2048:
            raise ValueError("Values may contain up to 2,048 elements and 8 levels of nesting.")
        if x is None:
            return
        if type(x) is str:
            chars += len(x)
            if len(x) > MAX_TEXT or chars > 32768:
                raise ValueError("Text exceeds 4,096 characters or the total text budget.")
            x.encode("utf-8")
        elif type(x) in (list, dict):
            if len(x) > MAX_ITEMS:
                raise ValueError("Use at most 256 entries per list or dictionary.")
            if protected is not None:
                protected.add(id(x))
            if type(x) is dict:
                for key, item in x.items():
                    if type(key) is not str:
                        raise ValueError("Use string keys in dictionaries.")
                    walk(key, depth + 1)
                    walk(item, depth + 1)
            else:
                for item in x:
                    walk(item, depth + 1)
        else:
            number(x)

    walk(value, 0)
    return value


def same_value(actual, expected):
    """Compare JSON trees strictly. A nested True must never be accepted as 1."""
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(map(same_value, actual, expected))
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(same_value(actual[k], v) for k, v in expected.items())
    return actual == expected


def _annotation(node):
    if isinstance(node, ast.Name) and node.id in {"int", "float", "str", "bool", "list", "dict"}:
        return
    if isinstance(node, ast.Constant) and node.value is None:
        return
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        _annotation(node.left)
        _annotation(node.right)
        return
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
        args = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        if len(args) == {"list": 1, "dict": 2}.get(node.value.id):
            for arg in args:
                _annotation(arg)
            return
    raise ValueError("Only built-in value types, list, dict and unions are supported in annotations.")


def validate(source, *, linked=()):
    if not isinstance(source, str) or not 1 <= len(source) <= MAX_SOURCE:
        raise ValueError("Enter one Python function, up to 8,000 characters including the final newline.")
    if any((ord(c) < 32 and c not in "\n\t") or 0xD800 <= ord(c) <= 0xDFFF
           or c in "\u0085\u2028\u2029" or unicodedata.category(c) == "Cf" for c in source):
        raise ValueError("Use ordinary Python text without hidden formatting or unusual line breaks.")
    if re.search(r"(?im)^\s*#.*coding[:=]", source):
        raise ValueError("Remove source encoding directives.")
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise ValueError(f"Check Python syntax near line {getattr(exc, 'lineno', 1)}.") from exc
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        raise ValueError("Provide exactly one function. Remove imports and top-level statements.")
    fn = tree.body[0]
    a = fn.args
    params = {arg.arg for arg in a.args}
    if (not 1 <= len(a.args) <= 8 or len(params) != len(a.args) or a.defaults or a.posonlyargs
            or a.kwonlyargs or a.vararg or a.kwarg or fn.decorator_list or getattr(fn, "type_params", None)
            or any(s in FUNCTIONS or s.startswith("__") for s in params | {fn.name})):
        raise ValueError("Use 1–8 distinct positional parameters without defaults or reserved names.")
    nodes = list(ast.walk(fn))
    if len(nodes) > MAX_NODES:
        raise ValueError("Simplify the function to at most 800 syntax nodes.")
    if not any(isinstance(n, ast.Return) for n in nodes):
        raise ValueError("The function must return a value.")
    annotations = set()
    for hint in [arg.annotation for arg in a.args] + [fn.returns]:
        if hint is not None:
            _annotation(hint)
            annotations.update(ast.walk(hint))

    names = set(params)
    unpack = set()
    for node in nodes:
        if isinstance(node, (ast.ListComp, ast.DictComp)) and len(node.generators) != 1:
            raise ValueError("Use one for clause per comprehension.")
        if isinstance(node, ast.comprehension) and node.is_async:
            raise ValueError("Asynchronous iteration is unsupported.")
        if isinstance(node, (ast.For, ast.comprehension)):
            targets = [node.target]
            if isinstance(node.target, ast.Tuple):
                unpack.add(node.target)
                targets = node.target.elts
            if any(not isinstance(t, ast.Name) for t in targets):
                raise ValueError("Loop variables must be plain names.")
            names.update(t.id for t in targets)
        if isinstance(node, (ast.Assign, ast.AugAssign)):
            if isinstance(node, ast.Assign) and len(node.targets) != 1:
                raise ValueError("Assign to one variable at a time.")
            t = node.targets[0] if isinstance(node, ast.Assign) else node.target
            if isinstance(t, ast.Name):
                if isinstance(node, ast.Assign):
                    names.add(t.id)
            elif (not isinstance(t, ast.Subscript) or not isinstance(t.value, ast.Name)
                  or t.value.id in params or isinstance(t.slice, ast.Slice)):
                raise ValueError("Only local lists or dictionaries may be updated.")
    if any(s in FUNCTIONS or s in linked or s.startswith("__") for s in names):
        raise ValueError("Choose a local name that does not shadow a built-in.")
    calls = {n.func for n in nodes if isinstance(n, ast.Call)}
    doc = fn.body[0] if ast.get_docstring(fn, clean=False) is not None else None

    def inspect(node, depth=0, loops=0):
        if depth > 64:
            raise ValueError("Reduce nesting in the function.")
        if node in annotations and isinstance(node, (ast.Name, ast.Subscript, ast.Constant, ast.BinOp, ast.Tuple)):
            return
        if not isinstance(node, ALLOWED) or (isinstance(node, ast.FunctionDef) and node is not fn):
            raise ValueError(f"Line {getattr(node, 'lineno', 1)} uses unsupported {type(node).__name__}.")
        if isinstance(node, (ast.For, ast.While, ast.comprehension)):
            loops += 1
            if getattr(node, 'orelse', None) or loops > 4:
                raise ValueError("Use up to four nested loops without a loop else block.")
        if isinstance(node, (ast.Break, ast.Continue)) and not loops:
            raise ValueError("Use break and continue only inside loops.")
        if isinstance(node, ast.Expr) and node is not doc and not (
                isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute)
                and node.value.func.attr == "append"):
            raise ValueError("Only append is supported as a standalone call.")
        if isinstance(node, ast.Constant) and (not doc or node is not doc.value):
            bounded(node.value)
        if isinstance(node, ast.Name) and node.id not in names and node not in calls:
            raise ValueError(f"Unknown name on line {node.lineno}.")
        if isinstance(node, ast.Tuple) and node not in unpack:
            raise ValueError("Use a list for values. Tuple unpacking is supported in for loops.")
        if isinstance(node, ast.Dict) and None in node.keys:
            raise ValueError("Dictionary unpacking is unsupported.")
        if isinstance(node, ast.Attribute) and (node not in calls or node.attr not in METHOD_NAMES):
            raise ValueError("Only supported text, list and dictionary methods can be called.")
        if isinstance(node, ast.Call):
            if (isinstance(node.func, ast.Attribute) and node.func.attr == "append"
                    and isinstance(node.func.value, ast.Name) and node.func.value.id in params):
                raise ValueError("Do not modify input lists. Append to a new local list.")
            if node.keywords or not (isinstance(node.func, ast.Name) and (node.func.id in FUNCTIONS or node.func.id in linked)
                                     or isinstance(node.func, ast.Attribute)):
                raise ValueError("Choose a supported built-in or method with positional arguments.")
        if isinstance(node, ast.FormattedValue) and (node.format_spec or node.conversion != -1):
            raise ValueError("Use simple f-string expressions without formatting directives.")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult) and (
                isinstance(node.left, ast.List) or isinstance(node.right, ast.List)):
            raise ValueError("List repetition is not supported.")
        if isinstance(node, ast.Compare):
            left = node.left
            for op_, rhs in zip(node.ops, node.comparators):
                if isinstance(op_, (ast.Is, ast.IsNot)) and not any(
                        isinstance(x, ast.Constant) and (x.value is None or type(x.value) is bool)
                        for x in (left, rhs)):
                    raise ValueError("Use == to compare values. Reserve is for None or booleans.")
                left = rhs
        for child in ast.iter_child_nodes(node):
            inspect(child, depth + 1, loops)

    inspect(fn)
    return fn


def validate_replacement(source, candidate):
    base, proposed = validate(source), validate(candidate)
    def signature(fn):
        return (fn.name, ast.dump(fn.args), ast.dump(fn.returns) if fn.returns else None)
    if signature(base) != signature(proposed):
        raise ValueError("Keep the original function name and parameters, including annotations.")
    if ast.dump(base) == ast.dump(proposed):
        raise ValueError("The function is unchanged. Provide a correction to its logic.")
    return base


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Keep each dictionary key unique in JSON.")
    return result


def exercise(source, checks, holdout):
    fn = validate(source)
    seen = set()

    def parse(rows, name):
        if isinstance(rows, str):
            rows = json.loads(rows, object_pairs_hook=unique_object)
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_TESTS:
            raise ValueError(f"Provide 1–24 {name} tests as [[arguments, expected], ...].")
        result = []
        for i, row in enumerate(rows, 1):
            if (not isinstance(row, list) or len(row) != 2 or not isinstance(row[0], list)
                    or len(row[0]) != len(fn.args.args)):
                raise ValueError(f"{name.capitalize()} row {i} needs [[{len(fn.args.args)} argument(s)], expected].")
            args, expected = row
            bounded(args)
            bounded(expected)
            key = json.dumps(args, sort_keys=True, allow_nan=False)
            if key in seen:
                raise ValueError("Each input must be unique across visible and holdout tests.")
            seen.add(key)
            result.append((tuple(args), expected))
        return result

    return fn.name, parse(checks, "visible"), parse(holdout, "holdout")


def evaluate(fn, args):
    from .runtime import Interpreter
    return Interpreter(fn, args).run()
