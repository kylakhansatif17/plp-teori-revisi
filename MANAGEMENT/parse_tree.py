"""No.1 - Parse tree source code Python dengan Tree-sitter.
Pakai:  python parse_tree.py [file.py]      (default: simple_order_management.py)
"""
import sys
from pathlib import Path

from treesitter.parser import parse_source

path = sys.argv[1] if len(sys.argv) > 1 else "simple_order_management.py"
tree = parse_source(Path(path).read_bytes())
print(tree.root_node)
