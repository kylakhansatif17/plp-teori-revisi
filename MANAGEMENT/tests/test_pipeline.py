"""Langkah 7 - Pengujian pipeline (slide 16-17): per komponen dulu, lalu end-to-end.
Jalankan dari folder MANAGEMENT:  python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dsl.interpreter import evaluate_all, execute_rules  # noqa: E402
from dsl.parser import DSLSyntaxError, parse_dsl  # noqa: E402
from main import analyze  # noqa: E402
from treesitter.extractor import extract_info  # noqa: E402
from treesitter.parser import parse_source  # noqa: E402

AREA_OK = b"def calculate_area(length: float, width: float) -> float:\n    result = length * width\n    return result\n"
RULES = """
CHECK FUNCTION calculate_area
    PARAM length TYPE float
    PARAM width TYPE float
    VARIABLE result TYPE float
    RETURN TYPE float
    REQUIRE NUMERIC OPERANDS
END
"""


def info_of(src: bytes):
    return extract_info(parse_source(src), src)


def statuses(src: bytes, rules=RULES):
    return {r["rule"]: r["status"] for r in analyze(src, rules)[2]}


class TestTreeSitterAndExtractor(unittest.TestCase):    # Tree-sitter: CST terbentuk; Extractor: informasi sesuai
    def test_cst_built(self):
        self.assertEqual(parse_source(AREA_OK).root_node.type, "module")

    def test_extraction(self):
        f = info_of(AREA_OK)["functions"]["calculate_area"]
        self.assertEqual(f["params"], {"length": "float", "width": "float"})
        self.assertEqual(f["return_annotation"], "float")
        self.assertEqual([b["op"] for b in f["binops"]], ["*"])
        self.assertEqual(f["returns"][0]["type"], "float")

    def test_int_float_inference(self):
        src = b"def f(a: int, b: float):\n    x = a * 2\n    y = a / 2\n    z = a + b\n    return x\n"
        v = info_of(src)["functions"]["f"]["variables"]
        self.assertEqual([v[k][0]["type"] for k in "xyz"], ["int", "float", "float"])

    def test_self_attribute_and_call_return(self):
        src = (b"class A:\n    def __init__(self):\n        self.t = 0.0\n"
               b"    def g(self) -> float:\n        return self.t\n"
               b"def h(a: A):\n    v = a.g()\n    w = a.t\n")
        v = info_of(src)["functions"]["h"]["variables"]
        self.assertEqual((v["v"][0]["type"], v["w"][0]["type"]), ("float", "float"))

    def test_loop_variable_from_generic(self):
        src = b"def f(xs: list[tuple[int, float]]):\n    t = 0.0\n    for a, b in xs:\n        t += a * b\n"
        self.assertEqual(info_of(src)["functions"]["f"]["binops"][0]["left"], "int")

    def test_call_sites(self):
        calls = info_of(b'def f(x: float):\n    return x\nr = f("1")\ns = f(2)\n')["calls"]
        self.assertEqual([c["args"] for c in calls if c["name"] == "f"], [["str"], ["int"]])


class TestLarkParser(unittest.TestCase):                # Lark Parser: parse tree / syntax error
    def test_valid(self):
        self.assertEqual(parse_dsl(RULES).data, "start")

    def test_invalid_numtype(self):                     # 'str' bukan NUMTYPE
        with self.assertRaises(DSLSyntaxError):
            parse_dsl("CHECK FUNCTION f PARAM x TYPE str END")

    def test_requirement_required(self):                # func_requirement+ : minimal satu aturan
        with self.assertRaises(DSLSyntaxError):
            parse_dsl("CHECK FUNCTION f END")

    def test_error_location(self):
        with self.assertRaises(DSLSyntaxError) as cm:
            parse_dsl("CHECK FUNCTION f\n  PARAM x TYPE\nEND")
        self.assertEqual(cm.exception.line, 3)


class TestInterpreter(unittest.TestCase):               # instruksi DSL -> objek aturan
    def test_rule_objects(self):
        rules = execute_rules(parse_dsl("CHECK FUNCTION f PARAM x TYPE int END\nCHECK CALL f ARG 2 TYPE float END"))
        self.assertEqual(rules, [
            {"type": "function", "name": "f"},
            {"type": "param", "name": "x", "numtype": "int", "function": "f"},
            {"type": "arg", "index": 2, "numtype": "float", "call": "f"}])


class TestEvaluatorFourVariations(unittest.TestCase):   # 4 variasi dari slide 17
    def test_program_benar(self):
        self.assertEqual(set(statuses(AREA_OK).values()), {"PASS"})
        self.assertEqual(analyze(AREA_OK, RULES)[0], 0)

    def test_operator_salah(self):                      # operand str pada operator aritmetika
        src = b'def calculate_area(length: float, width: float) -> float:\n    result = length * "2"\n    return result\n'
        s = statuses(src)
        self.assertEqual(s["calculate_area: REQUIRE NUMERIC OPERANDS"], "FAIL")
        self.assertEqual(s["calculate_area: RETURN TYPE float"], "FAIL")   # result bertipe str
        self.assertEqual(analyze(src, RULES)[0], 1)

    def test_return_hilang(self):
        src = b"def calculate_area(length: float, width: float) -> float:\n    result = length * width\n"
        self.assertEqual(statuses(src)["calculate_area: RETURN TYPE float"], "FAIL")

    def test_parameter_salah(self):
        src = AREA_OK.replace(b"width: float", b"width: int")
        s = statuses(src)
        self.assertEqual(s["calculate_area: PARAM width TYPE float"], "FAIL")
        self.assertEqual(s["calculate_area: PARAM length TYPE float"], "PASS")

    def test_widening_and_narrowing(self):
        ok = b"def f(a: int) -> float:\n    return a\nx = f(1)\n"
        self.assertEqual(set(statuses(ok, "CHECK FUNCTION f RETURN TYPE float END CHECK CALL f ARG 1 TYPE float END").values()), {"PASS"})
        bad = b"def f(a: float) -> int:\n    return a\n"
        self.assertEqual(statuses(bad, "CHECK FUNCTION f RETURN TYPE int END")["f: RETURN TYPE int"], "FAIL")

    def test_error_status_when_unknown(self):           # tipe tak bisa disimpulkan -> ERROR, bukan PASS
        src = b"def f(o):\n    x = o.size\n    return x\n"
        self.assertEqual(statuses(src, "CHECK FUNCTION f VARIABLE x TYPE float END")["f: VARIABLE x TYPE float"], "ERROR")

    def test_missing_and_ambiguous_function(self):
        self.assertEqual(statuses(AREA_OK, "CHECK FUNCTION nope RETURN TYPE int END")["FUNCTION nope"], "ERROR")   # keputusan kelompok
        src = b"class A:\n    def m(self):\n        return 1\nclass B:\n    def m(self):\n        return 2\n"
        self.assertEqual(statuses(src, "CHECK FUNCTION m RETURN TYPE int END")["FUNCTION m"], "ERROR")
        self.assertEqual(statuses(src, "CHECK FUNCTION A.m RETURN TYPE int END")["FUNCTION A.m"], "PASS")


class TestCallSites(unittest.TestCase):                 # CHECK CALL: per pemanggilan + cocok class penerima
    SRC = (b"class A:\n    def m(self, x: float) -> float:\n        return x\n"
           b"class B:\n    def m(self, x: float) -> float:\n        return x\n"
           b"a = A()\nb = B()\na.m(1)\nb.m(\"2\")\n")

    def test_one_row_per_call_site(self):
        res = analyze(self.SRC, "CHECK CALL m ARG 1 TYPE float END")[2]
        self.assertEqual([(r["line"], r["status"]) for r in res], [(9, "PASS"), (10, "FAIL")])

    def test_qualified_target_matches_receiver_class(self):
        res = analyze(self.SRC, "CHECK CALL A.m ARG 1 TYPE float END")[2]
        self.assertEqual([r["status"] for r in res], ["PASS"])          # b.m("2") tidak ikut dihitung
        res = analyze(self.SRC, "CHECK CALL B.m ARG 1 TYPE float END")[2]
        self.assertEqual([r["status"] for r in res], ["FAIL"])

    def test_no_matching_call_is_error(self):
        res = analyze(self.SRC, "CHECK CALL C.m ARG 1 TYPE float END")[2]
        self.assertEqual(res[0]["status"], "ERROR")


class TestEndToEnd(unittest.TestCase):                  # semua modul -> laporan konsisten (Order System No.3)
    def run_order(self, path):
        return analyze((ROOT / path).read_bytes(), (ROOT / "rules" / "numeric.dsl").read_text())

    def test_original_code_matches_no3(self):
        code, report, results = self.run_order("simple_order_management.py")
        by = {(r["rule"], r["line"]): r["status"] for r in results}
        self.assertEqual(code, 1)
        self.assertEqual(by[("CALL Order.calculate_tax: ARG 1 TYPE float", 48)], "FAIL")      # No.3 #3, baris 48
        self.assertEqual(by[("calculate_bulk_price: REQUIRE NUMERIC OPERANDS", None)], "FAIL")  # No.3 #5
        self.assertEqual(by[("calculate_bulk_price: RETURN TYPE float", None)], "FAIL")         # No.3 #6
        self.assertEqual(by[("calculate_bulk_price: VARIABLE total TYPE float", None)], "ERROR")  # terkait #4
        self.assertEqual(sum(s == "FAIL" for s in by.values()), 3)
        self.assertIn("Passed: 34/38", report)
        self.assertIn("baris 76", report)

    def test_variable_int_to_float_allowed(self):       # keputusan kelompok: total = 0 untuk float -> PASS
        src = b"def f(a: float) -> float:\n    total = 0\n    total = total + a\n    return total\n"
        self.assertEqual(statuses(src, "CHECK FUNCTION f VARIABLE total TYPE float END")["f: VARIABLE total TYPE float"], "PASS")

    def test_fixed_code_all_pass(self):
        code, report, _ = self.run_order("samples/simple_order_management_fixed.py")
        self.assertEqual(code, 0)
        self.assertIn("Passed: 38/38", report)

    def test_sample_dsl_files(self):
        src = (ROOT / "simple_order_management.py").read_bytes()
        code, report, res = analyze(src, (ROOT / "samples" / "bad.dsl").read_text())
        self.assertEqual(code, 2)
        self.assertIn("baris 2", report)
        code, _, res = analyze(src, (ROOT / "samples" / "error.dsl").read_text())
        self.assertEqual((code, {r["status"] for r in res}), (2, {"ERROR"}))

    def test_tree_option(self):
        out = analyze(AREA_OK, RULES, show_tree=True)[1]
        self.assertTrue(out.startswith("start\n"))

    def test_syntax_error_inputs(self):
        self.assertEqual(analyze(b"def f(:\n", RULES)[0], 2)
        self.assertEqual(analyze(AREA_OK, "CHECK FUNCTION")[0], 2)


if __name__ == "__main__":
    unittest.main()
