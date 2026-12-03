"""Langkah 3 - Parsing DSL dengan Lark (LALR) -> parse tree (slide 9)."""
from pathlib import Path

from lark import Lark
from lark.exceptions import UnexpectedInput

GRAMMAR_FILE = Path(__file__).with_name("grammar.lark")


class DSLSyntaxError(Exception):
    """Syntax error pada file .dsl, dengan lokasi baris/kolom -> status ERROR di laporan."""

    def __init__(self, message, line=None, column=None):
        super().__init__(message)
        self.message, self.line, self.column = message, line, column


def parse_dsl(dsl_code):
    parser = Lark.open(str(GRAMMAR_FILE), parser="lalr")
    try:
        return parser.parse(dsl_code)
    except UnexpectedInput as e:
        found = getattr(getattr(e, "token", None), "value", None)
        options = getattr(e, "accepts", None) or getattr(e, "expected", None) or getattr(e, "allowed", None)
        msg = "Syntax error DSL"
        if found:
            msg += f": token '{found}' tidak diharapkan"
        if options:
            msg += " (diharapkan: " + ", ".join(sorted(options)) + ")"
        raise DSLSyntaxError(msg, e.line, e.column) from e
