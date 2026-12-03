"""Langkah 5 - Generasi laporan hasil analisis (slide 12)."""
import json


def generate_report(results, title="STATIC CODE ANALYSIS", as_json=False, only_problems=False):
    if as_json:
        return json.dumps(results, indent=2, ensure_ascii=False)
    total = len(results)
    count = {s: sum(1 for r in results if r["status"] == s) for s in ("PASS", "FAIL", "ERROR")}
    lines = [title, ""]
    for r in results:
        if only_problems and r["status"] == "PASS":
            continue
        where = f"  (baris {r['line']})" if r.get("line") else ""
        lines.append(f"[{r['status']:<5}] {r['rule']}{where}")
        if r["detail"]:
            lines.append(f"         -> {r['detail']}")
    lines += ["", f"Passed: {count['PASS']}/{total}",
              f"Final result: {count['PASS']}/{total} rules passed "
              f"(FAIL: {count['FAIL']}, ERROR: {count['ERROR']})"]
    return "\n".join(lines)
