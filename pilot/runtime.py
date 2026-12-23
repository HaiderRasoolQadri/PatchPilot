"""Bounded interpreter over validated AST nodes. No user bytecode or dynamic lookup."""
import ast

from .lab import BINARY, COMPARE, UNARY, FUNCTIONS, METHODS, MAX_ITEMS, MAX_TEXT, bounded, number

MAX_STEPS = 50000
MAX_ITERATIONS = 2048
_BREAK, _CONTINUE = object(), object()


class _Returned(Exception):
    pass


class Interpreter:
    def __init__(self, fn, args):
        self.fn = fn
        self.env = dict(zip((a.arg for a in fn.args.args), args, strict=True))
        self.protected = set()
        for arg in args:
            bounded(arg, protected=self.protected)
        self.steps = MAX_STEPS
        self.iterations = MAX_ITERATIONS

    def tick(self, cost=1):
        self.steps -= cost
        if self.steps < 0:
            raise ValueError("Execution step limit exceeded.")

    def loop(self):
        self.iterations -= 1
        if self.iterations < 0:
            raise ValueError("Loop limit exceeded (2,048 iterations per input).")

    def run(self):
        try:
            self.block(self.fn.body)
        except _Returned as result:
            return bounded(result.args[0])
        raise ValueError("This input has no return value.")

    def writable(self, obj):
        if type(obj) not in (list, dict) or id(obj) in self.protected:
            raise ValueError("Inputs are read-only. Build a new list or dictionary.")
        return obj

    def binary(self, operation, left, right):
        if isinstance(operation, ast.Add) and type(left) in (str, list):
            return bounded(left + right)
        if isinstance(operation, ast.Mult) and (isinstance(left, str) or isinstance(right, str)):
            s, times = (left, right) if isinstance(left, str) else (right, left)
            if type(times) not in (int, bool) or len(s) * times > MAX_TEXT:
                raise ValueError("Text repetition is too large or invalid.")
            return s * times
        # In particular, never delegate string % formatting or collection multiplication.
        return number(BINARY[type(operation)](number(left), number(right)))

    def method(self, obj, name, args):
        fn = METHODS.get(type(obj), {}).get(name)
        if fn is None:
            raise ValueError("Method not available on this value type.")
        if name == "append":
            self.writable(obj)
            fn(obj, *args)
            bounded(obj)
            self.check_locals()
            return None
        if name == "join" and len(args) == 1:
            parts = args[0]
            if type(parts) not in (str, dict, list):
                raise TypeError("Join requires text or a collection of strings.")
            if sum(map(len, parts)) + max(0, len(parts)-1)*len(obj) > MAX_TEXT:
                raise ValueError("Joined text is too long.")
        if name == "replace" and len(args) in (2, 3):
            old, new = args[:2]
            count = args[2] if len(args) == 3 else -1
            hits = obj.count(old)
            if count >= 0:
                hits = min(count, hits)
            if len(obj) + hits * (len(new) - len(old)) > MAX_TEXT:
                raise ValueError("Replaced text is too long.")
        return bounded(fn(obj, *args))

    def iterable(self, node):
        """Keep ranges and views transient. Never expose iterators as JSON results."""
        if isinstance(node, ast.Call):
            call = node.func
            if isinstance(call, ast.Attribute) and call.attr in ("keys", "values", "items"):
                obj = self.visit(call.value)
                if type(obj) is not dict or node.args:
                    raise ValueError("Use a dictionary view with no arguments.")
                return METHODS[dict][call.attr](obj)
            if isinstance(call, ast.Name) and call.id in ("range", "zip", "enumerate"):
                if call.id == "range":
                    seq = range(*(self.visit(x) for x in node.args))
                    if len(seq) > MAX_ITERATIONS:
                        raise ValueError("Range exceeds 2,048 items.")
                    return seq
                if call.id == "zip":
                    return zip(*(self.iterable(x) for x in node.args))
                if len(node.args) not in (1, 2):
                    raise ValueError("Use enumerate(sequence[, start]).")
                return enumerate(self.iterable(node.args[0]), *(self.visit(x) for x in node.args[1:]))
        return self.visit(node)

    def call(self, node):
        call = node.func
        if isinstance(call, ast.Attribute):
            obj = self.visit(call.value)
            return self.method(obj, call.attr, [self.visit(x) for x in node.args])
        name = call.id
        if name in ("range", "zip", "enumerate"):
            raise ValueError("Use range, zip or enumerate in a loop.")
        if name in ("sum", "list", "dict", "sorted", "any", "all", "min", "max") and len(node.args) == 1:
            seq = self.iterable(node.args[0])
            if isinstance(seq, (enumerate, zip)):
                raise ValueError("Use enumerate and zip in a for loop.")
            if name in ("list", "sorted") and len(seq) > MAX_ITEMS:
                raise ValueError("List result exceeds 256 items.")
            if name == "dict" and not isinstance(seq, (list, dict)):
                raise ValueError("Use dict() or copy a dictionary.")
            return bounded(FUNCTIONS[name](seq))
        args = [self.visit(x) for x in node.args]
        if name == "sum" and len(args) > 1:
            number(args[1])
        if name == "round" and len(args) == 2 and abs(args[1]) > 12:
            raise ValueError("Rounding precision exceeds 12.")
        return bounded(FUNCTIONS[name](*args))

    def bind(self, target, item):
        if isinstance(target, ast.Tuple):
            for name, value in zip(target.elts, item, strict=True):
                self.env[name.id] = bounded(value)
        else:
            self.env[target.id] = bounded(item)

    def comprehension(self, node):
        clause = node.generators[0]
        seq = self.iterable(clause.iter)
        original = self.env
        self.env = original.copy()
        output = [] if isinstance(node, ast.ListComp) else {}
        try:
            for item in seq:
                self.loop()
                self.bind(clause.target, item)
                if all(self.visit(cond) for cond in clause.ifs):
                    if isinstance(output, list):
                        output.append(self.visit(node.elt))
                    else:
                        key = self.visit(node.key)
                        output[key] = self.visit(node.value)
                    bounded(output)
            return output
        finally:
            self.env = original

    def visit(self, n):
        self.tick()
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            if n.id not in self.env:
                raise ValueError(f"Local name {n.id} is not assigned on this path.")
            return self.env[n.id]
        if isinstance(n, (ast.ListComp, ast.DictComp)):
            return self.comprehension(n)
        if isinstance(n, ast.List):
            return bounded([self.visit(e) for e in n.elts])
        if isinstance(n, ast.Dict):
            return bounded({self.visit(k): self.visit(v) for k, v in zip(n.keys, n.values)})
        if isinstance(n, ast.BinOp):
            return self.binary(n.op, self.visit(n.left), self.visit(n.right))
        if isinstance(n, ast.UnaryOp):
            return number(UNARY[type(n.op)](self.visit(n.operand)))
        if isinstance(n, ast.IfExp):
            return self.visit(n.body if self.visit(n.test) else n.orelse)
        if isinstance(n, ast.Compare):
            left = self.visit(n.left)
            for op, rhs in zip(n.ops, n.comparators):
                right = self.visit(rhs)
                if not COMPARE[type(op)](left, right):
                    return False
                left = right
            return True
        if isinstance(n, ast.BoolOp):
            for part in n.values:
                value = self.visit(part)
                if bool(value) == isinstance(n.op, ast.Or):
                    break
            return value
        if isinstance(n, ast.Slice):
            return slice(*(self.visit(x) if x else None for x in (n.lower, n.upper, n.step)))
        if isinstance(n, ast.Subscript):
            return self.visit(n.value)[self.visit(n.slice)]
        if isinstance(n, ast.Call):
            return self.call(n)
        if isinstance(n, ast.JoinedStr):
            result = ""
            for part in n.values:
                value = self.visit(part.value) if isinstance(part, ast.FormattedValue) else self.visit(part)
                result = bounded(result + str(value))
            return result
        raise ValueError("Unsupported expression.")

    def assign(self, stmt):
        aug = isinstance(stmt, ast.AugAssign)
        target = stmt.target if aug else stmt.targets[0]
        if not aug:
            value = self.visit(stmt.value)
        if isinstance(target, ast.Name):
            container, key = self.env, target.id
        else:
            container = self.writable(self.visit(target.value))
            key = self.visit(target.slice)
            if type(container) is dict and type(key) is not str:
                raise TypeError("Dictionary keys must be strings.")
        if aug:
            old = container[key]
            if isinstance(old, list):
                raise ValueError("Use append for local list updates.")
            value = self.binary(stmt.op, old, self.visit(stmt.value))
        container[key] = bounded(value)
        if container is not self.env:
            bounded(container)
        self.check_locals()

    def check_locals(self):
        # Recheck ancestors too, since an update through an alias can grow another value.
        for value in self.env.values():
            if type(value) in (dict, list):
                bounded(value)

    def iterations_for(self, stmt):
        if isinstance(stmt, ast.While):
            while self.visit(stmt.test):
                self.loop()
                yield
        else:
            for item in self.iterable(stmt.iter):
                self.loop()
                self.bind(stmt.target, item)
                yield

    def block(self, stmts):
        for stmt in stmts:
            self.tick()
            if isinstance(stmt, (ast.Assign, ast.AugAssign)):
                self.assign(stmt)
            elif isinstance(stmt, ast.Return):
                raise _Returned(self.visit(stmt.value) if stmt.value else None)
            elif isinstance(stmt, ast.If):
                signal = self.block(stmt.body if self.visit(stmt.test) else stmt.orelse)
                if signal is not None:
                    return signal
            elif isinstance(stmt, (ast.For, ast.While)):
                for _ in self.iterations_for(stmt):
                    if self.block(stmt.body) is _BREAK:
                        break
            elif isinstance(stmt, ast.Break):
                return _BREAK
            elif isinstance(stmt, ast.Continue):
                return _CONTINUE
            elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                self.visit(stmt.value)
