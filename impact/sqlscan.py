"""(table, column) usages in SQL found in Python string literals, .sql and .sh files.

Columns are attributed through their qualifier (alias or table); an
unqualified column is attributed when the statement touches one table, or
when the schema says exactly one of its tables has that column. Anything
else is reported as ambiguous, never dropped.
"""
import ast
import re

import sqlglot
from sqlglot import exp

SQL_START = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE|WITH)\b", re.I)
STMT_RE = re.compile(r"\b(SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM|WITH)\b[^;]*;", re.I | re.S)
PLACEHOLDER = re.compile(r"%\(\w+\)s|%s|\$\d+|(?<![:\w]):[A-Za-z_]\w*")
SHELL_VAR = re.compile(r"\$\{?\w+\}?")


def _normalize(sql):
    return PLACEHOLDER.sub("NULL", sql).replace("%%", "%")


def statement_usages(sql, columns_by_table):
    """[(table, column, how)] for one SQL text; raises sqlglot errors."""
    out = []
    for tree in sqlglot.parse(_normalize(sql), read="postgres"):
        if tree is None:
            continue
        aliases = {}
        for t in tree.find_all(exp.Table):
            aliases[t.alias_or_name] = t.name
            aliases[t.name] = t.name
        tables = sorted(set(aliases.values()))
        for c in tree.find_all(exp.Column):
            q = c.table
            if q and q in aliases:
                out.append((aliases[q], c.name, "qualified"))
            elif len(tables) == 1:
                out.append((tables[0], c.name, "single-table"))
            else:
                owners = [t for t in tables if c.name in columns_by_table.get(t, ())]
                if len(owners) == 1:
                    out.append((owners[0], c.name, "schema-resolved"))
                else:
                    out.append(("|".join(owners or tables), c.name, "ambiguous"))
        if isinstance(tree, exp.Insert) and isinstance(tree.this, exp.Schema):
            table = tree.this.this.name
            for ident in tree.this.expressions:
                out.append((table, ident.name, "insert-list"))
    return out


def _py_literals(text):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            s = node.value
        elif isinstance(node, ast.JoinedStr):
            s = "".join(str(v.value) if isinstance(v, ast.Constant) else "x" for v in node.values)
        else:
            continue
        if SQL_START.match(s):
            yield node.lineno, s


def _text_statements(text, shell):
    if shell:
        text = text.replace('\\"', '"')
    for m in STMT_RE.finditer(text):
        sql = m.group(0)
        if shell:
            sql = SHELL_VAR.sub("x", sql)
        yield text.count("\n", 0, m.start()) + 1, sql


def scan(path, text, columns_by_table):
    """Yield (line, table, column, how). how='unparsed' carries the raw SQL text in `column`."""
    if path.endswith(".py"):
        statements = _py_literals(text)
    elif path.endswith(".sql"):
        statements = _text_statements(text, shell=False)
    elif path.endswith(".sh"):
        statements = _text_statements(text, shell=True)
    else:
        return
    for line, sql in statements:
        try:
            usages = statement_usages(sql, columns_by_table)
        except sqlglot.errors.SqlglotError:
            yield line, None, sql, "unparsed"
            continue
        for table, col, how in sorted(set(usages)):
            yield line + _offset(sql, col), table, col, how


def _offset(sql, col):
    """Lines between the start of the statement and the column's first mention."""
    m = re.search(r"\b" + re.escape(col) + r"\b", sql)
    return sql.count("\n", 0, m.start()) if m else 0
