"""Langkah 6 - main.py: pipeline orchestrator (slide 15).

Pakai:  python main.py [source.py] [rules.dsl] [--tree] [--only-problems] [--json]
Default: simple_order_management.py  +  rules/numeric.dsl
Exit code: 0 = semua PASS, 1 = ada FAIL, 2 = ada ERROR / input tidak valid.
"""
import argparse
import sys
from pathlib import Path

from dsl.interpreter import evaluate_all, execute_rules
from dsl.parser import DSLSyntaxError, parse_dsl
from reports.result import generate_report
from treesitter.extractor import extract_info
from treesitter.parser import parse_source


def read_source(path):
    return Path(path).read_bytes()


def read_rules(path):
    return Path(path).read_text(encoding="utf-8")


def analyze(source: bytes, dsl_code: str, title="STATIC CODE ANALYSIS", as_json=False, only_problems=False,
            show_tree=False):
    """Seluruh pipeline. Return (exit_code, teks laporan, hasil)."""
    # 1. Parse Python  2. Extract information
    cst = parse_source(source)
    if cst.root_node.has_error:
        results = [{"rule": "parsing source Python", "status": "ERROR",
                    "detail": "source memiliki syntax error (CST berisi node ERROR)"}]
        return 2, generate_report(results, title, as_json), results
    program_info = extract_info(cst, source)
    # 3. Read and parse DSL
    try:
        dsl_tree = parse_dsl(dsl_code)
    except DSLSyntaxError as e:
        results = [{"rule": "parsing file DSL", "status": "ERROR",
                    "detail": f"{e.message} (baris {e.line}, kolom {e.column})"}]
        return 2, generate_report(results, title, as_json), results
    tree_text = (dsl_tree.pretty() + "\n") if show_tree and not as_json else ""
    # 4. Interpret and evaluate
    rules = execute_rules(dsl_tree)
    results = evaluate_all(rules, program_info)
    # 5. Generate report
    code = 1 if any(r["status"] == "FAIL" for r in results) else \
        2 if any(r["status"] == "ERROR" for r in results) else 0
    return code, tree_text + generate_report(results, title, as_json, only_problems), results


def main():
    ap = argparse.ArgumentParser(description="DSL-based numeric type analyzer (Tree-sitter + Lark)")
    ap.add_argument("source", nargs="?", default="simple_order_management.py")
    ap.add_argument("rules", nargs="?", default="rules/numeric.dsl")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--tree", action="store_true", help="cetak parse tree DSL (tahap 3)")
    ap.add_argument("--only-problems", action="store_true", help="sembunyikan aturan PASS")
    a = ap.parse_args()
    title = f"STATIC CODE ANALYSIS\nSource: {a.source}   Rules: {a.rules}"
    code, report, _ = analyze(read_source(a.source), read_rules(a.rules), title, a.json, a.only_problems, a.tree)
    print(report)
    sys.exit(code)


if __name__ == "__main__":
    main()
