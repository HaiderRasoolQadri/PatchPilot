"""Generate bounded source edits, preserving original formatting and comments."""
import ast
import io
import tokenize
from dataclasses import dataclass
from itertools import combinations

from .lab import validate_replacement


@dataclass(frozen=True)
class Edit:
    label: str
    source: str


REPLACEMENTS = {
    "+": ["-"], "-": ["+"], "*": ["//"], "//": ["*"], "/": ["//"],
    ">": [">=", "<", "<="], "<": ["<=", ">", ">="],
    ">=": [">", "<=", "<"], "<=": ["<", ">=", ">"],
    "==": ["!="], "!=": ["=="], "or": ["and"], "and": ["or"],
    "+=": ["-="], "-=": ["+="],
    "upper": ["lower"], "lower": ["upper"], "lstrip": ["strip"], "rstrip": ["strip"],
    "startswith": ["endswith"], "endswith": ["startswith"],
    "min": ["max"], "max": ["min"], "%": ["//"],
}


def proposals(source, *, validator=validate_replacement):
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    body = {line for node in tree.body if isinstance(node, ast.FunctionDef)
            for stmt in node.body for line in range(stmt.lineno, stmt.end_lineno + 1)}
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    sites = []
    methods = {"upper", "lower", "lstrip", "rstrip", "startswith", "endswith"}
    for i, token in enumerate(tokens):
        row, start = token.start
        if row not in body or token.type not in (tokenize.OP, tokenize.NAME):
            continue
        if token.string in methods and (tokens[i - 1].string != "." or tokens[i + 1].string != "("):
            continue
        if token.string in ("min", "max") and tokens[i + 1].string != "(":
            continue
        for new in REPLACEMENTS.get(token.string, []):
            sites.append((row, start, token.string, new))
    # Direct equality inversions frequently decide which records a loop keeps.
    sites.sort(key=lambda s: 0 if s[2] in ("==", "!=") else 1)
    # Pair changes across separate lines after testing simple fixes first.
    groups = [(site,) for site in sites[:12]]
    for a, b in combinations(sites[:12], 2):
        if a[0] != b[0] and len(groups) < 12:
            groups.append((a, b))
    options = []
    for group in groups:
        revised = lines.copy()
        labels = []
        for row, start, old, new in group:
            line = lines[row - 1]
            revised[row - 1] = line[:start] + new + line[start + len(old):]
            labels.append(f"L{row}:{start + 1}  {old} → {new}")
        candidate = "".join(revised)
        try:
            validator(source, candidate)
        except (SyntaxError, ValueError):
            continue
        options.append(Edit(" · ".join(labels), candidate))
    return options
