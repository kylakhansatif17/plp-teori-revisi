# MANAGEMENT — Latihan Semantic Analysis (No.1, No.3, No.4)

Satu folder untuk semua jawaban. Jalankan semua perintah dari dalam folder ini.

| Jawaban | Perintah |
|---|---|
| No.1 Parse tree Tree-sitter | `python parse_tree.py` |
| No.3 Code analyzer | `python -m pyflakes simple_order_management.py` dan `python -m mypy simple_order_management.py --check-untyped-defs` |
| No.4 DSL EBNF + Lark | `python main.py` |

Instalasi: `pip install -r requirements.txt` (tambahkan `pyflakes mypy` untuk No.3).

## No.4 — DSL pemeriksa tipe numerik (int / float)

Pipeline mengikuti PPT "Persiapan Pipeline Interpreter Lark":

```
Jalur A: simple_order_management.py → Tree-sitter (CST) → Extractor (program_info) ─┐
                                                                                     ├→ Evaluator → Report
Jalur B: rules/numeric.dsl → EBNF + Lark (parse tree) → Interpreter (rule objects) ─┘
```

```
MANAGEMENT/
├── main.py                       # integrasi pipeline
├── parse_tree.py                 # No.1
├── simple_order_management.py    # source yang dianalisis (Order System, berisi error)
├── requirements.txt
├── treesitter/  parser.py, extractor.py     # CST -> program_info
├── dsl/         grammar.lark, parser.py, interpreter.py   # grammar, parse, interpreter + evaluator
├── rules/       numeric.dsl                 # 35 aturan untuk Order System
├── reports/     result.py
├── samples/     simple_order_management_fixed.py   # versi perbaikan (Lampiran 9)
│                bad.dsl (syntax error DSL), error.dsl (fungsi tidak ada)
└── tests/       test_pipeline.py            # 27 test
```

Perintah:

```
python main.py                                  # source + rules bawaan
python main.py <file.py> <aturan.dsl>           # file lain
python main.py --tree                           # cetak juga parse tree DSL (tahap 3)
python main.py --only-problems                  # hanya FAIL dan ERROR
python main.py samples/simple_order_management_fixed.py     # versi perbaikan: 38/38 PASS
python -m unittest discover -s tests -v
```
Exit code: 0 semua PASS, 1 ada FAIL, 2 ada ERROR atau input tidak valid.

### Grammar EBNF

```ebnf
program          = check_statement , { check_statement } ;
check_statement  = function_check | call_check ;

function_check   = "CHECK" , "FUNCTION" , NAME , func_requirement , { func_requirement } , "END" ;
call_check       = "CHECK" , "CALL" , NAME , call_requirement , { call_requirement } , "END" ;

func_requirement = param_rule | variable_rule | return_rule | operator_rule ;
call_requirement = arg_rule ;

param_rule       = "PARAM" , NAME , "TYPE" , NUMTYPE ;
variable_rule    = "VARIABLE" , NAME , "TYPE" , NUMTYPE ;
return_rule      = "RETURN" , "TYPE" , NUMTYPE ;
operator_rule    = "REQUIRE" , "NUMERIC" , "OPERANDS" ;
arg_rule         = "ARG" , NUMBER , "TYPE" , NUMTYPE ;

NUMTYPE = "int" | "float" ;
NAME    = letter , { letter | digit | "_" } , [ "." , letter , { letter | digit | "_" } ] ;
NUMBER  = digit , { digit } ;
```

### Arti aturan dan keputusan kelompok

| Aturan | PASS bila |
|---|---|
| `CHECK FUNCTION f` | fungsi/metode `f` ada. Tidak ada atau ambigu → **ERROR** |
| `PARAM p TYPE t` | anotasi parameter `p` sama persis dengan `t` |
| `VARIABLE v TYPE t` | semua assignment ke `v` kompatibel dengan `t` |
| `RETURN TYPE t` | anotasi `->` (bila ada) sama dengan `t`, dan semua `return` kompatibel |
| `REQUIRE NUMERIC OPERANDS` | operand semua operator `+ - * / // % **` bertipe int/float |
| `CHECK CALL f` + `ARG n TYPE t` | argumen ke-n **di setiap pemanggilan** kompatibel. Satu baris hasil per pemanggilan |

- **int → float boleh** (widening), berlaku sama untuk variabel, argumen, dan return. float → int dan str ↔ numerik tidak.
- **`Kelas.metode` pada `CHECK CALL`** hanya mencocokkan pemanggilan yang penerimanya bertipe `Kelas` (`order.add_item(...)` → `Order.add_item`). Tanpa `Kelas.`, semua pemanggilan bernama itu dicek.
- Status **ERROR** berarti aturan tidak dapat dievaluasi (fungsi tidak ada, tipe tidak dapat disimpulkan statis, DSL tidak valid). Bukan PASS dan bukan FAIL.
- Nomor baris mengacu pada `simple_order_management.py`.

### Hasil

| Source | Hasil |
|---|---|
| `simple_order_management.py` | 34/38 PASS — 3 FAIL, 1 ERROR |
| `samples/simple_order_management_fixed.py` | 38/38 PASS |

Perbandingan dengan Latihan 3:

| # | Temuan No.3 | Hasil DSL |
|---|---|---|
| 1 | `order.id` tidak ada | tidak terdeteksi (butuh attribute resolution) |
| 2 | `order_status` tak terdeklarasi | tidak terdeteksi (masalah scope, bukan tipe) |
| 3 | `calculate_tax("0.11")` | **FAIL** `CALL Order.calculate_tax: ARG 1` — baris 48 |
| 4 | `product.quantity` tidak ada | tidak terdeteksi langsung; **ERROR** `VARIABLE total` (`products: list` tanpa tipe elemen) |
| 5 | `"Total: " + total` | **FAIL** `REQUIRE NUMERIC OPERANDS` — baris 76 |
| 6 | `return` str, deklarasi float | **FAIL** `RETURN TYPE float` — baris 76 |
