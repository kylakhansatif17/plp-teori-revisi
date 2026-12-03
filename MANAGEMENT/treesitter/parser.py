"""Langkah 1 - Mem-parsing source code Python dengan Tree-sitter -> CST (slide 5)."""
from tree_sitter import Language, Parser
import tree_sitter_python as tspython


def parse_source(source: bytes):
    language = Language(tspython.language())
    parser = Parser(language)
    return parser.parse(source)
