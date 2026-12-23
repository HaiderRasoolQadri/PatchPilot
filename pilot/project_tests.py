"""Link local functions and run a bounded subset of existing Python tests.
No project module is imported, compiled or evaluated as Python bytecode.
"""
import ast
import copy
from pathlib import PurePosixPath
import unittest

from . import lab
from .runtime import Interpreter


def check(condition, message):
    if not condition:
        raise ValueError(message)


def test_file(path):
    p = PurePosixPath(path)
    return p.stem.startswith("test_") or p.stem.endswith("_test") or p.stem in ("test", "tests")


def module_name(path):
    return ".".join(PurePosixPath(path).with_suffix("").parts).removesuffix(".__init__")


def imports(node, path):
    if isinstance(node, ast.Import):
        for item in node.names:
            check(item.asname or "." not in item.name, "Give nested module imports a simple alias.")
            yield item.asname or item.name, item.name
    else:
        base = node.module or ""
        if node.level:
            parts = path.split("/")[:-1]
            check(node.level <= len(parts), "Relative import outside the project.")
            base = ".".join(parts[:len(parts)-node.level+1] + ([base] if base else []))
        for item in node.names:
            check(item.name != "*", "Star imports are unsupported.")
            yield item.asname or item.name, base + "." + item.name


class Link(ast.NodeTransformer):
    """Resolve calls against the project's explicit namespace, without dynamic lookup."""

    def __init__(self, scope, functions, constants):
        self.constants = constants
        self.scope = scope
        self.functions = functions
        self.links = {}

    def visit_Name(self, node):
        target = self.scope.get(node.id)
        if target in self.constants and isinstance(node.ctx, ast.Load):
            return ast.copy_location(ast.Constant(self.constants[target]), node)
        return node

    def visit_Attribute(self, node):
        if isinstance(node.value, ast.Name):
            owner = self.scope.get(node.value.id)
            key = f"{owner}.{node.attr}"
            if owner and key in self.constants:
                return ast.copy_location(ast.Constant(self.constants[key]), node)
        return self.generic_visit(node)

    def visit_Call(self, node):
        func = node.func
        target = None
        if isinstance(func, ast.Name):
            target = self.scope.get(func.id)
        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            owner = self.scope.get(func.value.id)
            if owner and owner not in self.constants:
                target = owner + "." + func.attr
        if target:
            check(target in self.functions, f"Unresolved Python function {target}.")
            name = "pp_link_" + str(len(self.links))
            self.links[name] = target
            node.func = ast.Name(id=name, ctx=ast.Load())
        return self.generic_visit(node)


def prepare(node, scope, functions, constants):
    for item in ast.walk(node):
        if isinstance(item, (ast.Name, ast.arg)):
            name = item.id if isinstance(item, ast.Name) else item.arg
            check(not name.startswith("pp_link_"), "Reserved linker variable.")
            if isinstance(item, ast.arg) or isinstance(item.ctx, ast.Store):
                check(name not in scope, "A local name shadows an imported function or module.")
    link = Link(scope, functions, constants)
    linked = link.visit(copy.deepcopy(node))
    fn = lab.validate(ast.unparse(ast.fix_missing_locations(linked)), linked=link.links)
    return fn, link.links


class Frame(Interpreter):
    def __init__(self, program, args, session):
        fn, self.links = program
        self.session = session
        super().__init__(fn, args)

    def tick(self, cost=1):
        self.session["steps"] -= cost
        check(self.session["steps"] >= 0, "Project test step limit exceeded.")

    def loop(self):
        self.session["loops"] -= 1
        check(self.session["loops"] >= 0, "Project test loop limit exceeded.")

    def call(self, node):
        if isinstance(node.func, ast.Name) and node.func.id in self.links:
            target = self.links[node.func.id]
            args = [self.visit(arg) for arg in node.args]
            session = self.session
            check(target not in session["stack"] and len(session["stack"]) < 12,
                  "Recursion or excessive call depth.")
            check(session["calls"] < 1024, "Too many calls.")
            session["calls"] += 1
            if target not in session["trace"]:
                session["trace"].append(target)
            session["stack"].append(target)
            try:
                return Frame(session["functions"][target], args, session).run()
            finally:
                session["stack"].pop()
        return super().call(node)


def assertions(method, is_case):
    """Translate only test statements whose complete semantics are understood."""
    args = method.args
    check(not (method.decorator_list or args.vararg or args.kwarg or args.defaults or
               args.posonlyargs or args.kwonlyargs or getattr(method, "type_params", None))
          and [a.arg for a in args.args] == (["self"] if is_case else []),
          "Test decorators, setup and fixtures are unsupported.")
    body, comparisons = [], []
    for i, stmt in enumerate(method.body):
        if i == 0 and isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
            continue
        if isinstance(stmt, ast.Assign) and not comparisons:
            body.append(stmt)
            continue
        if isinstance(stmt, ast.Assert) and stmt.msg is None:
            expr = stmt.test
            if isinstance(expr, ast.Compare) and len(expr.ops) == 1 and isinstance(expr.ops[0], ast.Eq):
                comparisons.append(("equal", expr.left, expr.comparators[0]))
            else:
                comparisons.append(("truth", expr, ast.Constant(True)))
            continue
        if is_case and isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            call = stmt.value
            attr = call.func
            check(isinstance(attr, ast.Attribute) and isinstance(attr.value, ast.Name)
                  and attr.value.id == "self" and not call.keywords, "Use a simple self.assert… check.")
            if attr.attr == "assertEqual" and len(call.args) == 2:
                comparisons.append(("equal", *call.args))
                continue
            if attr.attr in ("assertTrue", "assertFalse", "assertIsNone") and len(call.args) == 1:
                comparisons.append(("equal" if attr.attr == "assertIsNone" else "truth", call.args[0],
                                    ast.Constant(None if attr.attr == "assertIsNone" else attr.attr == "assertTrue")))
                continue
        raise ValueError(f"Unsupported test statement on line {stmt.lineno}. Use simple assertions.")
    check(1 <= len(comparisons) <= 10, "Use 1–10 assertions per test.")
    fn = ast.parse("def pp_test_frame(pp_unused): return 0").body[0]
    fn.body = body + [ast.Return(ast.List([ast.List([x, y], ast.Load()) for _, x, y in comparisons], ast.Load()))]
    return fn, [kind for kind, _, _ in comparisons]


def short(value):
    text = repr(value)
    return text if len(text) <= 500 else text[:497] + "..."


class ProjectSuite:
    def __init__(self, sources):
        self.nodes, self.scopes, self.programs, self.tests = {}, {}, {}, {}
        self.sources, self.files, self.holdout = sources, [], set()
        self.dependencies = {}
        self.import_graph = {}
        self.constants = {}
        raw_tests = []
        modules = {module_name(p) for p in sources}
        check(len(modules) == len(sources), "Project contains ambiguous module names.")
        for path, source in sources.items():
            try:
                tree = ast.parse(source)
                check(len(list(ast.walk(tree))) <= 2500, "Module has more than 2,500 syntax nodes.")
                testing = test_file(path)
                info = dict(path=path, role="Tests" if testing else "Source", functions=0, imports=[])
                info["symbols"] = [f"{node.name} · L{node.lineno}" for node in ast.walk(tree)
                                   if isinstance(node, (ast.FunctionDef, ast.ClassDef))][:24]
                self.files.append(info)
                scope = self.scopes[path] = {}
                for i, stmt in enumerate(tree.body):
                    if i == 0 and isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                        continue
                    if (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1
                            and isinstance(stmt.targets[0], ast.Name) and stmt.targets[0].id.isupper()):
                        name = stmt.targets[0].id
                        check(name not in scope, "Duplicate module constant.")
                        value = ast.literal_eval(stmt.value)
                        check(type(value) in (str, int, float, bool, type(None)), "Use scalar module constants.")
                        key = module_name(path) + "." + name
                        scope[name] = key
                        self.constants[key] = lab.bounded(value)
                    elif isinstance(stmt, (ast.Import, ast.ImportFrom)):
                        for name, target in imports(stmt, path):
                            check(name not in scope and name not in lab.FUNCTIONS, "Duplicate or reserved import.")
                            scope[name] = target
                            info["imports"].append(target)
                    elif testing and isinstance(stmt, ast.ClassDef):
                        check(len(stmt.bases) == 1 and not stmt.decorator_list and not stmt.keywords
                              and not getattr(stmt, "type_params", None), "Only simple unittest.TestCase classes are supported.")
                        base = stmt.bases[0]
                        valid = (isinstance(base, ast.Attribute) and isinstance(base.value, ast.Name)
                                 and scope.get(base.value.id) == "unittest" and base.attr == "TestCase")
                        check(valid or (isinstance(base, ast.Name) and scope.get(base.id) == "unittest.TestCase"),
                              "Use a unittest.TestCase class.")
                        check(stmt.name not in scope, "Duplicate test class.")
                        scope[stmt.name] = "unittest.TestCase"
                        for k, method in enumerate(stmt.body):
                            if k == 0 and isinstance(method, ast.Expr) and isinstance(method.value, ast.Constant) and isinstance(method.value.value, str):
                                continue
                            check(isinstance(method, ast.FunctionDef) and method.name.startswith("test"),
                                  "Only test methods are supported, without fixtures or setup.")
                            raw_tests.append((path, stmt.name, method))
                            info["functions"] += 1
                    elif isinstance(stmt, ast.FunctionDef):
                        if testing:
                            check(stmt.name.startswith("test_"), "Only test_ functions are supported in test modules.")
                            raw_tests.append((path, "", stmt))
                        else:
                            check(stmt.name not in scope, "Duplicate name.")
                            fullname = module_name(path) + "." + stmt.name
                            scope[stmt.name] = fullname
                            self.nodes[fullname] = (path, stmt)
                        info["functions"] += 1
                    elif (testing and isinstance(stmt, ast.If) and ast.unparse(stmt.test) == "__name__ == '__main__'"
                          and not stmt.orelse and len(stmt.body) == 1 and ast.unparse(stmt.body[0]) == "unittest.main()"):
                        continue
                    else:
                        raise ValueError(f"Unsupported {type(stmt).__name__} on line {stmt.lineno}.")
            except (SyntaxError, ValueError, RecursionError) as exc:
                raise ValueError(f"{path} · {exc}") from None
        check(len(self.nodes) <= 120 and len(raw_tests) <= 80, "Use up to 120 functions and 80 tests.")
        for info in self.files:
            path = info["path"]
            edges = self.import_graph[module_name(path)] = set()
            for name in info["imports"]:
                if test_file(path) and name in ("unittest", "unittest.TestCase"):
                    continue
                check(name in self.nodes or name in modules or name in self.constants, f"{path} · Missing or unsupported import {name}.")
                owner = name if name in modules else name.rsplit(".", 1)[0]
                check(owner != module_name(path), f"{path} · Self imports are unsupported.")
                edges.add(owner)
        done = set()

        def visit(module, active):
            if module in done:
                return
            check(module not in active, f"Import cycle involving {module}.")
            for target in self.import_graph.get(module, ()):
                visit(target, active | {module})
            done.add(module)

        for name in self.import_graph:
            visit(name, set())
        for key, (path, node) in self.nodes.items():
            try:
                self.programs[key] = prepare(node, self.scopes[path], self.nodes, self.constants)
            except ValueError as exc:
                raise ValueError(f"{path} · {node.name} · {exc}") from None
            self.dependencies[key] = list(dict.fromkeys(self.programs[key][1].values()))
        for path, cls, method in raw_tests:
            key = path + "::" + (cls+"." if cls else "") + method.name
            check(key not in self.tests, f"Duplicate test {key}.")
            try:
                fn, kinds = assertions(method, bool(cls))
                code = prepare(fn, self.scopes[path], self.nodes, self.constants)
                check(code[1], "Each test must exercise a project function.")
                self.tests[key] = (code, kinds)
            except ValueError as exc:
                raise ValueError(f"{key} · {exc}") from None
            if PurePosixPath(path).stem.startswith("test_holdout"):
                self.holdout.add(key)

    def run(self, keys):
        rows = []
        for key in keys:
            program, kinds = self.tests[key]
            session = dict(steps=50000, loops=2048, stack=[], calls=0, functions=self.programs, trace=[])
            row = dict(call=key, ok=False, trace=session["trace"], expected="Passing assertion", actual="")

            def execute():
                pairs = Frame(program, (0,), session).run()
                check(session["trace"], "Test did not reach project code.")
                for kind, (actual, expected) in zip(kinds, pairs, strict=True):
                    if kind == "truth":
                        actual = bool(actual)
                    row.update(expected=short(expected), actual=short(actual))
                    if not lab.same_value(actual, expected):
                        raise AssertionError("Different result or type.")
                row["ok"] = True

            result = unittest.FunctionTestCase(execute).run()
            if result.errors or not row["actual"]:
                row["actual"] = (result.errors or result.failures)[0][1].strip().splitlines()[-1][:300]
            rows.append(row)
        return rows
