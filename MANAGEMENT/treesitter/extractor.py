"""Langkah 2 - Traversal CST dan ekstraksi informasi (slide 5).

Dari CST Tree-sitter dibentuk `program_info`:
  functions : tiap fungsi/metode -> parameter (+anotasi), variabel lokal (+tipe tiap assignment),
              tipe tiap return, anotasi return, dan semua operator aritmetika (+tipe operand)
  calls     : tiap pemanggilan -> nama, baris, tipe tiap argumen
Tipe disimpulkan secara statis dari literal, anotasi, assignment, atribut self.x, dan
anotasi return fungsi. Yang tidak bisa disimpulkan bertipe "unknown" (-> status ERROR).
"""

NUMERIC = ("int", "float")
ARITH_OPS = {"+", "-", "*", "/", "//", "%", "**"}
BUILTIN_RET = {"int": "int", "float": "float", "str": "str", "len": "int"}
NO_OP_STATEMENTS = {"pass_statement", "break_statement", "continue_statement", "comment",
                    "import_statement", "import_from_statement", "global_statement",
                    "nonlocal_statement"}
COMPOUND = {"if_statement", "elif_clause", "else_clause", "while_statement", "try_statement",
            "except_clause", "finally_clause", "with_statement", "with_clause", "with_item",
            "block"}


def _generic_arg(type_text, names):
    """'list[tuple[Product, int]]' -> 'tuple[Product, int]' (None kalau bukan generic yang dicari)."""
    if not type_text:
        return None
    for n in names:
        if type_text.startswith(n + "[") and type_text.endswith("]"):
            return type_text[len(n) + 1:-1].strip()
    return None


def _split_args(text):
    """Pisahkan argumen generic pada koma tingkat teratas."""
    parts, depth, cur = [], 0, ""
    for ch in text:
        depth += (ch == "[") - (ch == "]")
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def arith_result(op, left, right):
    """Aturan tipe operator aritmetika."""
    if "str" in (left, right):
        return "str"                       # recovery: operasi dengan str dianggap str
    if left in NUMERIC and right in NUMERIC:
        return "float" if (op == "/" or "float" in (left, right)) else "int"
    return "unknown"


class Extractor:
    def __init__(self, source: bytes):
        self.source = source
        self.func_returns = {}     # nama (tanpa class) -> {anotasi return}
        self.classes = set()
        self.class_attrs = {}      # class -> {atribut: tipe}
        self.recording = False
        self.cur = None
        self.info = {"functions": {}, "calls": []}

    # ---------- util ----------
    def text(self, node):
        # pembacaan rentang byte dari source (slide 5)
        return self.source[node.start_byte:node.end_byte].decode("utf-8")

    @staticmethod
    def line(node):
        return node.start_point[0] + 1

    # ---------- pass 1: definisi ----------
    def iter_defs(self, node, cls=None):
        for child in node.named_children:
            if child.type == "class_definition":
                name = self.text(child.child_by_field_name("name"))
                self.classes.add(name)
                yield from self.iter_defs(child.child_by_field_name("body"), name)
            elif child.type == "function_definition":
                yield child, cls
                yield from self.iter_defs(child.child_by_field_name("body"), None)
            else:
                yield from self.iter_defs(child, cls)

    def parse_params(self, fd, cls):
        params, env = {}, {}
        for p in fd.child_by_field_name("parameters").named_children:
            if p.type == "identifier":
                name, ann = self.text(p), None
            elif p.type == "typed_parameter":
                name = self.text(p.named_children[0])
                ann = self.text(p.child_by_field_name("type"))
            elif p.type == "default_parameter":
                name, ann = self.text(p.child_by_field_name("name")), None
            elif p.type == "typed_default_parameter":
                name = self.text(p.child_by_field_name("name"))
                ann = self.text(p.child_by_field_name("type"))
            else:
                continue                   # *args / **kwargs
            params[name] = ann
            env[name] = ann or "unknown"
        if cls and params:
            first = next(iter(params))
            if first in ("self", "cls") and params[first] is None:
                env[first] = cls           # self bertipe class pemiliknya
        return params, env

    # ---------- inferensi tipe ekspresi ----------
    def infer_children(self, node):
        for c in node.named_children:
            self.infer(c)

    def infer(self, node):
        t = node.type
        if t == "integer":
            return "int"
        if t == "float":
            return "float"
        if t in ("string", "concatenated_string"):
            for c in node.named_children:
                if c.type == "interpolation":
                    self.infer_children(c)
            return "str"
        if t in ("true", "false"):
            return "bool"
        if t == "none":
            return "None"
        if t == "identifier":
            return self.cur["env"].get(self.text(node), "unknown")
        if t == "parenthesized_expression":
            return self.infer(node.named_children[0])
        if t == "unary_operator":
            at = self.infer(node.child_by_field_name("argument"))
            op = self.text(node.child_by_field_name("operator"))
            return at if at in NUMERIC and op in ("+", "-") else "unknown"
        if t == "binary_operator":
            lt = self.infer(node.child_by_field_name("left"))
            rt = self.infer(node.child_by_field_name("right"))
            op = self.text(node.child_by_field_name("operator"))
            if op not in ARITH_OPS:
                return "unknown"
            self.record_binop(op, lt, rt, node)
            return arith_result(op, lt, rt)
        if t == "attribute":
            ot = self.infer(node.child_by_field_name("object"))
            attr = self.text(node.child_by_field_name("attribute"))
            return self.class_attrs.get(ot, {}).get(attr, "unknown")
        if t == "call":
            return self.infer_call(node)
        if t in ("comparison_operator", "boolean_operator", "not_operator"):
            self.infer_children(node)
            return "bool"
        if t in ("list", "dictionary", "tuple", "set"):
            self.infer_children(node)
            return {"dictionary": "dict"}.get(t, t)
        self.infer_children(node)
        return "unknown"

    def record_binop(self, op, lt, rt, node):
        if self.recording:
            self.cur["binops"].append({"op": op, "left": lt, "right": rt, "line": self.line(node)})

    def infer_call(self, node):
        fn = node.child_by_field_name("function")
        args_node = node.child_by_field_name("arguments")
        name, recv = None, None
        if fn.type == "attribute":
            recv = self.infer(fn.child_by_field_name("object"))   # tipe penerima: order.add_item -> "Order"
            name = self.text(fn.child_by_field_name("attribute"))
        elif fn.type == "identifier":
            name = self.text(fn)
        else:
            self.infer(fn)
        arg_types, arg_texts = [], []
        if args_node is not None and args_node.type == "argument_list":
            for a in args_node.named_children:
                if a.type == "comment":
                    continue
                v = a.child_by_field_name("value") if a.type == "keyword_argument" else a
                arg_types.append(self.infer(v))
                arg_texts.append(self.text(v))
        if name and self.recording:
            self.info["calls"].append({"name": name, "recv": recv, "line": self.line(node),
                                       "args": arg_types, "arg_texts": arg_texts})
        if name in self.classes:
            return name                                    # konstruktor -> objek class
        if name in BUILTIN_RET and fn.type == "identifier":
            return BUILTIN_RET[name]
        anns = self.func_returns.get(name)
        if anns and len(anns) == 1:
            return next(iter(anns)) or "unknown"
        return "unknown"

    # ---------- traversal statement ----------
    def bind(self, name, type_, node):
        self.cur["env"][name] = type_
        self.cur["vars"].setdefault(name, []).append({"type": type_, "line": self.line(node)})

    def bind_unknown(self, node):
        if node.type == "identifier":
            self.cur["env"][self.text(node)] = "unknown"
        else:
            for c in node.named_children:
                self.bind_unknown(c)

    def bind_loop_target(self, target, iter_type):
        """for x in <list[T]> -> x bertipe T; for a, b in <list[tuple[A, B]]> -> a:A, b:B."""
        elem = _generic_arg(iter_type, ("list", "List"))
        names = [target] if target.type == "identifier" else \
            [c for c in target.named_children if c.type == "identifier"]
        if elem and target.type == "identifier":
            self.cur["env"][self.text(target)] = elem
            return
        parts = _split_args(_generic_arg(elem, ("tuple", "Tuple")) or "") if elem else []
        if parts and len(parts) == len(names) == len(target.named_children):
            for n, p in zip(names, parts):
                self.cur["env"][self.text(n)] = p
            return
        self.bind_unknown(target)

    def set_attr(self, cls, attr, type_):
        attrs = self.class_attrs.setdefault(cls, {})
        if attr not in attrs or (attrs[attr] == "unknown" and type_ != "unknown"):
            attrs[attr] = type_

    def is_self_attr(self, node):
        return (node.type == "attribute" and self.cur["cls"]
                and node.child_by_field_name("object").type == "identifier"
                and self.text(node.child_by_field_name("object")) in ("self", "cls"))

    def on_assign(self, node):
        left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
        rt = self.infer(right) if right is not None else "unknown"
        if left.type == "identifier":
            ann = node.child_by_field_name("type")
            self.bind(self.text(left), rt, node)
            if ann is not None:
                self.cur["env"][self.text(left)] = self.text(ann)
        elif self.is_self_attr(left):
            self.set_attr(self.cur["cls"], self.text(left.child_by_field_name("attribute")), rt)
        else:
            self.bind_unknown(left)

    def on_aug(self, node):
        left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
        op = self.text(node.child_by_field_name("operator"))[:-1]
        rt = self.infer(right)
        lt = self.infer(left)
        result = "unknown"
        if op in ARITH_OPS:
            self.record_binop(op, lt, rt, node)
            result = arith_result(op, lt, rt)
        if left.type == "identifier":
            self.bind(self.text(left), result, node)

    def visit(self, node):
        t = node.type
        if t in ("function_definition", "class_definition", "decorated_definition") \
                or t in NO_OP_STATEMENTS:
            return
        if t == "expression_statement" or t in COMPOUND:
            for c in node.named_children:
                self.visit(c)
        elif t == "assignment":
            self.on_assign(node)
        elif t == "augmented_assignment":
            self.on_aug(node)
        elif t == "return_statement":
            exprs = [c for c in node.named_children if c.type != "comment"]
            rt = self.infer(exprs[0]) if exprs else "None"
            self.cur["returns"].append({"type": rt, "line": self.line(node)})
        elif t == "for_statement":
            self.bind_loop_target(node.child_by_field_name("left"),
                                  self.infer(node.child_by_field_name("right")))
            self.visit(node.child_by_field_name("body"))
            alt = node.child_by_field_name("alternative")
            if alt is not None:
                self.visit(alt)
        else:
            self.infer(node)

    # ---------- orkestrasi ----------
    def analyze_function(self, fd, cls, record):
        params, env = self.parse_params(fd, cls)
        self.cur = {"cls": cls, "env": env, "vars": {}, "returns": [], "binops": []}
        self.recording = record
        self.visit(fd.child_by_field_name("body"))
        if record:
            name = self.text(fd.child_by_field_name("name"))
            ret = fd.child_by_field_name("return_type")
            self.info["functions"][f"{cls}.{name}" if cls else name] = {
                "name": name, "class": cls, "line": self.line(fd), "params": params,
                "return_annotation": self.text(ret) if ret is not None else None,
                "variables": self.cur["vars"], "returns": self.cur["returns"],
                "binops": self.cur["binops"],
            }

    def run(self, root):
        defs = list(self.iter_defs(root))
        for fd, cls in defs:                               # anotasi return semua fungsi
            ret = fd.child_by_field_name("return_type")
            self.func_returns.setdefault(self.text(fd.child_by_field_name("name")), set()) \
                .add(self.text(ret) if ret is not None else None)
        for fd, cls in defs:                               # pass 1: atribut self.x per class
            self.analyze_function(fd, cls, record=False)
        for fd, cls in defs:                               # pass 2: rekam informasi
            self.analyze_function(fd, cls, record=True)
        self.cur = {"cls": None, "env": {}, "vars": {}, "returns": [], "binops": []}
        self.recording = True
        for child in root.named_children:                  # kode level modul (mis. main())
            self.visit(child)
        self.info["classes"] = sorted(self.classes)
        return self.info


def extract_info(cst, source):
    return Extractor(source).run(cst.root_node)
