"""Langkah 4 - Interpreter + Rule Evaluation Engine (slide 10-11).

execute_rules : parse tree DSL -> daftar objek aturan (dict)
evaluate      : satu aturan + program_info -> (status, detail), status PASS / FAIL / ERROR
evaluate_all  : seluruh aturan -> daftar hasil untuk laporan

PASS  = aturan terpenuhi
FAIL  = aturan dilanggar
ERROR = aturan tidak dapat dievaluasi (fungsi/pemanggilan tidak ditemukan, nama ambigu,
        tipe tidak dapat disimpulkan secara statis)
"""
from lark import Transformer, v_args

NUMERIC = ("int", "float")


# ------------------------------------------------------------------ interpreter
@v_args(inline=True)
class RuleBuilder(Transformer):
    """Membaca node Lark dan membentuk objek aturan secara dinamis."""

    def param_rule(self, name, numtype):
        return {"type": "param", "name": str(name), "numtype": str(numtype)}

    def variable_rule(self, name, numtype):
        return {"type": "variable", "name": str(name), "numtype": str(numtype)}

    def return_rule(self, numtype):
        return {"type": "return", "numtype": str(numtype)}

    def operator_rule(self):
        return {"type": "operator"}

    def arg_rule(self, number, numtype):
        return {"type": "arg", "index": int(number), "numtype": str(numtype)}

    def func_requirement(self, rule):
        return rule

    def call_requirement(self, rule):
        return rule

    def function_check(self, name, *rules):
        name = str(name)
        return [{"type": "function", "name": name}] + [dict(r, function=name) for r in rules]

    def call_check(self, name, *rules):
        return [dict(r, call=str(name)) for r in rules]

    def check_statement(self, group):
        return group

    def start(self, *groups):
        return [rule for group in groups for rule in group]


def execute_rules(dsl_tree):
    return RuleBuilder().transform(dsl_tree)


# ------------------------------------------------------------------ evaluator
def compatible(expected, actual):
    """int -> float diperbolehkan (widening); float -> int tidak; str/lainnya tidak."""
    return expected == actual or (expected == "float" and actual == "int")


def classify(expected, actual):
    if actual == "unknown":
        return "ERROR"
    return "PASS" if compatible(expected, actual) else "FAIL"


def combine(items, pass_msg):
    """items: [(status, pesan)] -> (status gabungan, detail). FAIL > ERROR > PASS."""
    statuses = [s for s, _ in items]
    status = "FAIL" if "FAIL" in statuses else "ERROR" if "ERROR" in statuses else "PASS"
    msgs = [m for s, m in items if s == status] if status != "PASS" else []
    return status, "; ".join(msgs) if msgs else pass_msg


def find_function(info, name):
    funcs = info["functions"]
    if name in funcs:
        return funcs[name], None
    matches = [k for k in funcs if k.split(".")[-1] == name]
    if len(matches) == 1:
        return funcs[matches[0]], None
    if not matches:
        return None, "fungsi tidak ditemukan di source code"
    return None, f"nama ambigu ({', '.join(matches)}); tulis Kelas.metode"


def evaluate(rule, info):
    kind = rule["type"]
    if kind == "function":
        f, err = find_function(info, rule["name"])
        if f:
            return "PASS", f"ditemukan di baris {f['line']}"
        return "ERROR", err                # tidak ditemukan / ambigu: aturan tidak dapat dievaluasi
    if kind == "arg":
        sites = _eval_arg_sites(rule, info)
        return combine([(s, d) for s, d, _ in sites], sites[0][1] if len(sites) == 1 else f"{len(sites)} pemanggilan sesuai")
    if kind not in ("param", "variable", "return", "operator"):
        raise ValueError("Unknown rule")
    f, err = find_function(info, rule["function"])
    if f is None:
        return "ERROR", f"tidak dapat dievaluasi: {err}"
    want = rule.get("numtype")

    if kind == "param":
        if rule["name"] not in f["params"]:
            return "FAIL", f"parameter '{rule['name']}' tidak ada"
        ann = f["params"][rule["name"]]
        if ann is None:
            return "FAIL", "parameter tanpa anotasi tipe"
        return ("PASS" if ann == want else "FAIL"), f"anotasi {ann}" + ("" if ann == want else f", diharapkan {want}")

    if kind == "variable":
        entries = f["variables"].get(rule["name"])
        if not entries:
            return "FAIL", f"variabel lokal '{rule['name']}' tidak ditemukan"
        items = []
        for e in entries:
            s = classify(want, e["type"])
            msg = (f"baris {e['line']}: tipe {e['type']} tidak kompatibel dengan {want}" if s == "FAIL"
                   else f"baris {e['line']}: tipe tidak dapat disimpulkan secara statis")
            items.append((s, msg))
        return combine(items, "tipe: " + ", ".join(sorted({e["type"] for e in entries})))

    if kind == "return":
        items = []
        ann = f["return_annotation"]
        if ann is not None and ann != want:
            items.append(("FAIL", f"anotasi return {ann}, diharapkan {want}"))
        if not f["returns"]:
            items.append(("FAIL", "tidak ada return statement"))
        for r in f["returns"]:
            s = classify(want, r["type"])
            items.append((s, f"baris {r['line']}: return bertipe {r['type']}, diharapkan {want}" if s == "FAIL"
                          else f"baris {r['line']}: tipe return tidak dapat disimpulkan"))
        return combine(items, f"return bertipe {', '.join(sorted({r['type'] for r in f['returns']}))}")

    # kind == "operator": semua operand operator aritmetika harus numerik
    items = []
    for b in f["binops"]:
        bad = [t for t in (b["left"], b["right"]) if t not in NUMERIC and t != "unknown"]
        if bad:
            items.append(("FAIL", f"baris {b['line']}: operator '{b['op']}' pada ({b['left']}, {b['right']}) bukan numerik"))
        elif "unknown" in (b["left"], b["right"]):
            items.append(("ERROR", f"baris {b['line']}: operand operator '{b['op']}' tidak dapat disimpulkan "
                                   f"({b['left']}, {b['right']})"))
        else:
            items.append(("PASS", ""))
    return combine(items, f"{len(items)} operator aritmetika, semua operand numerik" if items
                   else "tidak ada operator aritmetika")


def _call_sites(rule, info):
    """'Product' -> semua pemanggilan bernama itu; 'Kelas.metode' -> hanya pemanggilan
    yang penerimanya bertipe Kelas (order.add_item -> recv 'Order')."""
    target = rule["call"]
    if "." in target:
        cls, name = target.split(".", 1)
        return [c for c in info["calls"] if c["name"] == name and c.get("recv") == cls]
    return [c for c in info["calls"] if c["name"] == target]


def _eval_arg_sites(rule, info):
    """Satu hasil per pemanggilan: [(status, detail, baris)]."""
    sites = _call_sites(rule, info)
    if not sites:
        name = rule["call"].split(".")[-1]
        others = [c for c in info["calls"] if c["name"] == name]
        hint = f" (ada {len(others)} pemanggilan {name}() dengan penerima bertipe lain/tidak diketahui)" if others else ""
        return [("ERROR", f"tidak ada pemanggilan {rule['call']}() di source{hint}", None)]
    out = []
    for c in sites:
        i = rule["index"]
        if i > len(c["args"]):
            out.append(("FAIL", f"argumen ke-{i} tidak ada", c["line"]))
            continue
        t, text = c["args"][i - 1], c["arg_texts"][i - 1]
        s = classify(rule["numtype"], t)
        if s == "FAIL":
            out.append((s, f"argumen {text} bertipe {t}, diharapkan {rule['numtype']}", c["line"]))
        elif s == "ERROR":
            out.append((s, f"tipe argumen {text} tidak dapat disimpulkan", c["line"]))
        else:
            note = " (int diterima sebagai float)" if t != rule["numtype"] else ""
            out.append((s, f"{text} bertipe {t}{note}", c["line"]))
    return out


def describe(rule):
    k = rule["type"]
    if k == "function":
        return f"FUNCTION {rule['name']}"
    if k == "param":
        return f"{rule['function']}: PARAM {rule['name']} TYPE {rule['numtype']}"
    if k == "variable":
        return f"{rule['function']}: VARIABLE {rule['name']} TYPE {rule['numtype']}"
    if k == "return":
        return f"{rule['function']}: RETURN TYPE {rule['numtype']}"
    if k == "operator":
        return f"{rule['function']}: REQUIRE NUMERIC OPERANDS"
    if k == "arg":
        return f"CALL {rule['call']}: ARG {rule['index']} TYPE {rule['numtype']}"
    return str(rule)


def evaluate_all(rules, info):
    results = []
    for rule in rules:
        try:
            if rule["type"] == "arg":                     # satu baris hasil per pemanggilan
                for status, detail, line in _eval_arg_sites(rule, info):
                    results.append({"rule": describe(rule), "status": status, "detail": detail, "line": line})
                continue
            status, detail = evaluate(rule, info)
        except ValueError as e:
            status, detail = "ERROR", str(e)
        results.append({"rule": describe(rule), "status": status, "detail": detail, "line": None})
    return results
