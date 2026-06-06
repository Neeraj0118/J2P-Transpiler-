import re
from typing import List, Dict, Set, Any, Optional, Tuple


def _indent_width(line: str) -> int:
    m = re.match(r"^(\s*)", line)
    return len(m.group(1).expandtabs(4)) if m else 0


def _dedent_line(line: str, levels: int = 1) -> str:
    s = line
    for _ in range(levels):
        if s.startswith("    "):
            s = s[4:]
        elif s.startswith("\t"):
            s = s[1:]
        else:
            break
    return s


def _leading_whitespace_to_spaces(line: str) -> str:
    m = re.match(r"^([\t ]*)", line)
    if not m:
        return line
    ws = m.group(1)
    rest = line[len(ws) :]
    out = []
    for ch in ws:
        if ch == "\t":
            out.append("    ")
        else:
            out.append(ch)
    return "".join(out) + rest


JAVA_TYPE_DEFAULTS: Dict[str, str] = {
    "int": "0",
    "short": "0",
    "long": "0",
    "float": "0.0",
    "double": "0.0",
    "char": "''",
    "boolean": "False",
    "String": "''",
}

JAVA_TYPE_CASTS: Dict[str, str] = {
    "int": "int",
    "short": "int",
    "long": "int",
    "float": "float",
    "double": "float",
    "char": "str",
    "boolean": "bool",
    "String": "str",
}

JAVA_TYPES: Set[str] = set(JAVA_TYPE_DEFAULTS.keys())

_LAST_TYPE_MAP: Dict[str, str] = {}


def _strip_trailing_java_semicolon(line: str) -> str:
    t = line.rstrip("\n\r")
    if not t.endswith(";"):
        return line
    in_single = in_double = False
    i = 0
    while i < len(t) - 1:
        c = t[i]
        if not in_single and not in_double:
            if c == "'" and (i == 0 or t[i - 1] != "\\"):
                in_single = True
            elif c == '"' and (i == 0 or t[i - 1] != "\\"):
                in_double = True
        elif in_single and c == "'" and t[i - 1] != "\\":
            in_single = False
        elif in_double and c == '"' and t[i - 1] != "\\":
            in_double = False
        i += 1
    if in_single or in_double:
        return line
    nl = line[len(t) :]
    return t[:-1] + nl


def _is_number_literal(s: str) -> bool:
    return bool(re.match(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$", s.strip()))


def _is_boolean_literal(s: str) -> bool:
    return s.strip() in ("true", "false", "True", "False")


def _is_null_literal(s: str) -> bool:
    return s.strip() in ("null", "None")


def _normalize_java_literals(expr: str) -> str:
    expr = re.sub(r"\btrue\b", "True", expr)
    expr = re.sub(r"\bfalse\b", "False", expr)
    expr = re.sub(r"\bnull\b", "None", expr)
    return expr


def _strip_java_numeric_suffix(expr: str) -> str:
    t = expr.strip()
    # Strip Java numeric suffixes like 5.5f, 10D, 123L
    m = re.match(
        r"^([+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?)([fFdDlL])$",
        t,
    )
    if m:
        return m.group(1)
    return expr


def _split_top_level_commas(expr: str) -> List[str]:
    parts: List[str] = []
    buf: List[str] = []
    depth = 0
    in_str: Optional[str] = None
    i = 0
    while i < len(expr):
        c = expr[i]
        if in_str:
            buf.append(c)
            if c == "\\" and i + 1 < len(expr):
                buf.append(expr[i + 1])
                i += 2
                continue
            if c == in_str:
                in_str = None
            i += 1
            continue
        if c in "\"'":
            in_str = c
            buf.append(c)
            i += 1
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth = max(0, depth - 1)
        if c == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
            i += 1
            continue
        buf.append(c)
        i += 1
    if buf:
        parts.append("".join(buf).strip())
    return [p for p in parts if p]


def _split_java_line_comment(line: str) -> Tuple[str, str]:
    in_str: Optional[str] = None
    i = 0
    while i < len(line) - 1:
        c = line[i]
        if in_str:
            if c == "\\" and i + 1 < len(line):
                i += 2
                continue
            if c == in_str:
                in_str = None
            i += 1
            continue
        if c in "\"'":
            in_str = c
            i += 1
            continue
        if line[i : i + 2] == "//":
            return line[:i], line[i:]
        i += 1
    return line, ""


def _convert_java_array_initializer(expr: str, element_type: str) -> Optional[str]:
    t = expr.strip()
    if t.startswith("{") and t.endswith("}"):
        content = t[1:-1].strip()
        return f"[{content}]"
    if t.startswith("new ") and "[" in t and "]" in t:
        size_start = t.find("[") + 1
        size_end = t.find("]", size_start)
        if size_start > 0 and size_end > size_start:
            size = t[size_start:size_end].strip()
            default = JAVA_TYPE_DEFAULTS.get(element_type, "None")
            return f"[{default}] * {size}"
    if t.startswith("new "):
        # Fallback: strip "new Type(...)" for common String cases
        m = re.match(r"new\s+String\s*\((.*)\)\s*$", t)
        if m:
            return f"str({m.group(1).strip()})"
    return None


def _convert_java_scalar_initializer(expr: str, java_type: str) -> str:
    t = expr.strip()
    t = _normalize_java_literals(t)
    t = _strip_java_numeric_suffix(t)
    if _is_number_literal(t) or _is_str_literal(t) or _is_boolean_literal(t) or _is_null_literal(t):
        return t
    cast = JAVA_TYPE_CASTS.get(java_type)
    if cast:
        return f"{cast}({t})"
    return t


def _convert_java_declaration_line(line: str) -> Optional[List[str]]:
    code, comment = _split_java_line_comment(line)
    if not code.strip():
        return None
    m = re.match(
        r"^(?P<indent>\s*)"
        r"(?P<prefix>(?:(?:public|private|protected|static|final|volatile|transient)\s+)*)"
        r"(?P<type>int|short|long|float|double|char|boolean|String)"
        r"\s*(?P<type_array>\[\s*\])?\s+"
        r"(?P<rest>.+?)\s*;\s*$",
        code,
    )
    if not m:
        return None
    rest = m.group("rest").strip()
    if "(" in rest and rest.endswith(")") and "=" not in rest:
        return None
    indent = m.group("indent")
    java_type = m.group("type")
    type_is_array = bool(m.group("type_array"))
    declarators = _split_top_level_commas(rest)
    if not declarators:
        return None
    out_lines: List[str] = []
    for decl in declarators:
        name_part, expr_part = (decl, None)
        if "=" in decl:
            name_part, expr_part = decl.split("=", 1)
            name_part = name_part.strip()
            expr_part = expr_part.strip()
        name_is_array = False
        name = name_part.strip()
        if name.endswith("]") and "[" in name:
            name = name[: name.find("[")].strip()
            name_is_array = True
        is_array = type_is_array or name_is_array
        _LAST_TYPE_MAP[name] = java_type
        if expr_part is None:
            if is_array:
                rhs = "[]"
            else:
                rhs = JAVA_TYPE_DEFAULTS.get(java_type, "None")
        else:
            if is_array:
                rhs = _convert_java_array_initializer(expr_part, java_type)
                if rhs is None:
                    rhs = _normalize_java_literals(expr_part)
            else:
                rhs = _convert_java_scalar_initializer(expr_part, java_type)
        out_lines.append(f"{indent}{name} = {rhs}")
    if out_lines and comment:
        out_lines[-1] = out_lines[-1] + " " + comment.strip()
    return out_lines


def preprocess_java_source(source: str) -> str:
    """
    Convert Java-typed declarations into Python-friendly assignments with
    inferred casts/defaults while preserving overall structure.
    """
    global _LAST_TYPE_MAP
    _LAST_TYPE_MAP = {}
    lines = source.splitlines()
    out: List[str] = []
    in_block_comment = False
    for line in lines:
        raw = line
        if in_block_comment:
            out.append(raw)
            if "*/" in raw:
                in_block_comment = False
            continue
        if "/*" in raw:
            if "*/" not in raw:
                in_block_comment = True
            out.append(raw)
            continue
        converted = _convert_java_declaration_line(raw)
        if converted is None:
            out.append(raw)
        else:
            for c in converted:
                out.append(c + ";")
    return "\n".join(out)


def _is_int_literal_token(tok: str) -> bool:
    return bool(re.match(r"^[+-]?\d+$", tok))


def _operand_is_int(tok: str) -> bool:
    if _is_int_literal_token(tok):
        return True
    return _LAST_TYPE_MAP.get(tok) in ("int", "short", "long")


def _java_int_division_to_floor(source: str) -> str:
    out: List[str] = []
    i = 0
    n = len(source)
    in_str: Optional[str] = None
    while i < n:
        c = source[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(source[i + 1])
                i += 2
                continue
            if c == in_str:
                in_str = None
            i += 1
            continue
        if c in "\"'":
            in_str = c
            out.append(c)
            i += 1
            continue
        if c == "/" and i + 1 < n and source[i + 1] == "/":
            out.append("//")
            i += 2
            continue
        if c == "/":
            # Find left operand
            li = len(out) - 1
            while li >= 0 and out[li].isspace():
                li -= 1
            left_end = li
            while li >= 0 and (out[li].isalnum() or out[li] == "_" or out[li] in "+-"):
                li -= 1
            left = "".join(out[li + 1 : left_end + 1]).strip()
            # Find right operand
            ri = i + 1
            while ri < n and source[ri].isspace():
                ri += 1
            right_start = ri
            while ri < n and (source[ri].isalnum() or source[ri] == "_" or source[ri] in "+-"):
                ri += 1
            right = source[right_start:ri].strip()
            if left and right and _operand_is_int(left) and _operand_is_int(right):
                out.append("//")
            else:
                out.append("/")
            i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _replace_java_literals_outside_strings(source: str) -> str:
    out: List[str] = []
    i = 0
    n = len(source)
    in_str: Optional[str] = None
    buf: List[str] = []
    while i < n:
        c = source[i]
        if in_str:
            buf.append(c)
            if c == "\\" and i + 1 < n:
                buf.append(source[i + 1])
                i += 2
                continue
            if c == in_str:
                in_str = None
            i += 1
            continue
        if c in "\"'":
            in_str = c
            buf.append(c)
            i += 1
            continue
        if c.isalnum() or c == "_":
            start = i
            while i < n and (source[i].isalnum() or source[i] == "_"):
                i += 1
            token = source[start:i]
            if token == "true":
                buf.append("True")
            elif token == "false":
                buf.append("False")
            elif token == "null":
                buf.append("None")
            else:
                buf.append(token)
            continue
        if c.isdigit() or (c in "+-" and i + 1 < n and source[i + 1].isdigit()):
            start = i
            i += 1
            while i < n and (source[i].isdigit() or source[i] in ".eE+-"):
                i += 1
            if i < n and source[i] in "fFdDlL":
                num = source[start:i]
                buf.append(num)
                i += 1
                continue
            buf.append(source[start:i])
            continue
        buf.append(c)
        i += 1
    out.append("".join(buf))
    return "".join(out)


def _java_array_length_to_len(source: str) -> str:
    out: List[str] = []
    i = 0
    n = len(source)
    in_str: Optional[str] = None
    while i < n:
        c = source[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(source[i + 1])
                i += 2
                continue
            if c == in_str:
                in_str = None
            i += 1
            continue
        if c in "\"'":
            in_str = c
            out.append(c)
            i += 1
            continue
        m = re.match(r"([A-Za-z_]\w*)\.length\b", source[i:])
        if m:
            name = m.group(1)
            out.append(f"len({name})")
            i += len(m.group(0))
            continue
        out.append(c)
        i += 1
    return "".join(out)


def validate_java_syntax(source: str) -> List[str]:
    errors: List[str] = []
    brace_stack: List[Tuple[str, int]] = []
    in_block_comment = False
    for line_no, line in enumerate(source.splitlines(), 1):
        raw = line
        if in_block_comment:
            if "*/" in raw:
                in_block_comment = False
            continue
        if "/*" in raw and "*/" not in raw:
            in_block_comment = True
        code, _comment = _split_java_line_comment(raw)
        stripped = code.strip()
        if not stripped:
            continue
        in_str: Optional[str] = None
        for ch in code:
            if in_str:
                if ch == "\\":
                    continue
                if ch == in_str:
                    in_str = None
                continue
            if ch in "\"'":
                in_str = ch
                continue
            if ch in "{[(":
                brace_stack.append((ch, line_no))
            elif ch in "}])":
                if not brace_stack:
                    errors.append(f"Line {line_no}: Unmatched closing '{ch}'.")
                    continue
                opening, open_line = brace_stack.pop()
                if (opening, ch) not in [("{", "}"), ("[", "]"), ("(", ")")]:
                    errors.append(
                        f"Line {line_no}: Mismatched '{opening}' (line {open_line}) and '{ch}'."
                    )
        if stripped.endswith(";") or stripped.endswith("{") or stripped.endswith("}"):
            continue
        if stripped.startswith(("@",)):
            continue
        if re.match(r"^(if|for|while|else|do|try|catch|finally|switch)\b", stripped):
            continue
        if re.match(r"^class\b", stripped):
            continue
        if re.match(r"^(public|private|protected)\s+class\b", stripped):
            continue
        if re.match(r"^(public|private|protected|static|final)\s+.*\)\s*\{?\s*$", stripped):
            continue
        if re.match(r"^[A-Za-z_]\w*\s*\(.*\)\s*\{?\s*$", stripped):
            continue
        errors.append(f"Line {line_no}: Possible missing semicolon.")
    while brace_stack:
        opening, open_line = brace_stack.pop()
        errors.append(f"Line {open_line}: Unmatched opening '{opening}'.")
    return errors


def _remove_class_wrappers(source: str) -> str:
    lines = source.split("\n")
    out: List[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^(\s*)class\s+[A-Za-z_]\w*\s*:\s*$", line)
        if m:
            class_indent = _indent_width(line)
            i += 1
            while i < len(lines):
                ln = lines[i]
                if not ln.strip():
                    out.append(ln)
                    i += 1
                    continue
                if _indent_width(ln) <= class_indent:
                    break
                out.append(_dedent_line(ln, 1))
                i += 1
            continue
        out.append(line)
        i += 1
    return "\n".join(out)


def _find_closing_paren(s: str, open_idx: int) -> int:
    depth = 0
    i = open_idx
    n = len(s)
    in_str: Optional[str] = None
    while i < n:
        c = s[i]
        if in_str:
            if c == "\\" and i + 1 < n:
                i += 2
                continue
            if c == in_str:
                in_str = None
            i += 1
            continue
        if c in "\"'":
            in_str = c
            i += 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _line_opens_block(line: str) -> bool:
    in_str: Optional[str] = None
    i = 0
    while i < len(line):
        c = line[i]
        if in_str:
            if c == "\\" and i + 1 < len(line):
                i += 2
                continue
            if c == in_str:
                in_str = None
            i += 1
            continue
        if c in "\"'":
            in_str = c
            i += 1
            continue
        i += 1
    stripped = line.rstrip()
    return stripped.endswith(":")


def _split_top_level_plus(expr: str) -> List[str]:
    parts: List[str] = []
    buf: List[str] = []
    depth = 0
    i = 0
    n = len(expr)
    in_str: Optional[str] = None
    while i < n:
        c = expr[i]
        if in_str:
            buf.append(c)
            if c == "\\" and i + 1 < n:
                buf.append(expr[i + 1])
                i += 2
                continue
            if c == in_str:
                in_str = None
            i += 1
            continue
        if c in "\"'":
            in_str = c
            buf.append(c)
            i += 1
            continue
        if c == "(":
            depth += 1
            buf.append(c)
        elif c == ")":
            depth -= 1
            buf.append(c)
        elif c == "+" and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(c)
        i += 1
    parts.append("".join(buf).strip())
    return [p for p in parts if p]


def _is_str_literal(s: str) -> bool:
    s = s.strip()
    if len(s) < 2:
        return False
    q = s[0]
    if q not in "\"'":
        return False
    return s[-1] == q


def _is_str_call(s: str) -> bool:
    t = s.strip()
    return t.startswith("str(") and t.endswith(")")


def _merge_java_string_concat(parts: List[str]) -> str:
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    acc = parts[0]
    for j in range(1, len(parts)):
        left = acc
        right = parts[j]
        if _is_str_literal(left) and not _is_str_literal(right) and not _is_str_call(right):
            acc = f"{left} + str({right})"
        elif (
            not _is_str_literal(left)
            and not _is_str_call(left)
            and _is_str_literal(right)
        ):
            acc = f"str({left}) + {right}"
        else:
            acc = f"{left} + {right}"
    return acc


def _fix_print_calls(source: str) -> str:
    out: List[str] = []
    i = 0
    token = "print("
    while i < len(source):
        idx = source.find(token, i)
        if idx == -1:
            out.append(source[i:])
            break
        if idx > 0 and (source[idx - 1].isalnum() or source[idx - 1] == "_"):
            out.append(source[i : idx + len(token)])
            i = idx + len(token)
            continue
        out.append(source[i:idx])
        open_paren = idx + len(token) - 1
        close_paren = _find_closing_paren(source, open_paren)
        if close_paren == -1:
            out.append(source[idx:])
            break
        inner = source[open_paren + 1 : close_paren]
        if "+" in inner:
            fixed_inner = _merge_java_string_concat(_split_top_level_plus(inner))
            out.append("print(" + fixed_inner + ")")
        else:
            out.append(source[idx : close_paren + 1])
        i = close_paren + 1
    return "".join(out)


def _fix_main_signature(source: str) -> str:
    def repl(m: re.Match) -> str:
        inner = m.group(1)
        if not inner.strip():
            return "def main():"
        if re.search(r"String\s*\[\]|String\s*\[\s*\]", inner):
            return "def main():"
        return m.group(0)

    return re.sub(
        r"def\s+main\s*\(([^)]*)\)\s*:",
        repl,
        source,
    )


def _fix_class_style_main_invocation(source: str) -> str:
    """Translator emits ClassName.main() after stripping class — call main() instead."""
    if not re.search(r"^def main\s*\(\)", source, re.MULTILINE):
        return source
    return re.sub(
        r"^\s*[A-Za-z_]\w*\.main\(\)\s*$",
        "main()",
        source,
        flags=re.MULTILINE,
    )


def _fix_java_comma_chained_declarations(line: str) -> str:
    """
    Java: double n1 = -4.5, n2 = 3.9, n3 = 2.5
    Python: n1, n2, n3 = -4.5, 3.9, 2.5
    """
    if "," not in line:
        return line
    t = line.strip()
    # Line must begin with simple assignment, then comma and another name= (not >= or ==).
    if not re.match(
        r"^[A-Za-z_]\w*\s*=\s*.+?,\s*[A-Za-z_]\w*\s*=",
        t,
    ):
        return line
    parts = re.split(r",\s*(?=[A-Za-z_]\w*\s*=)", t)
    if len(parts) < 2:
        return line
    names: List[str] = []
    values: List[str] = []
    for p in parts:
        m = re.match(r"^([A-Za-z_]\w*)\s*=\s*(.+)$", p.strip())
        if not m:
            return line
        names.append(m.group(1))
        values.append(m.group(2).strip())
    indent_m = re.match(r"^(\s*)", line)
    ind = indent_m.group(1) if indent_m else ""
    return f"{ind}{', '.join(names)} = {', '.join(values)}"


def _fix_else_if(source: str) -> str:
    return re.sub(r"\belse\s+if\b", "elif", source)


def _java_logical_ops_to_python(source: str) -> str:
    """Replace Java && and || with Python and / or (outside string literals)."""
    out: List[str] = []
    i = 0
    n = len(source)
    in_str: Optional[str] = None
    while i < n:
        c = source[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(source[i + 1])
                i += 2
                continue
            if c == in_str:
                in_str = None
            i += 1
            continue
        if c in "\"'":
            in_str = c
            out.append(c)
            i += 1
            continue
        if i + 1 < n and source[i : i + 2] == "&&":
            while out and out[-1] == " ":
                out.pop()
            out.append(" and ")
            i += 2
            while i < n and source[i] == " ":
                i += 1
            continue
        if i + 1 < n and source[i : i + 2] == "||":
            while out and out[-1] == " ":
                out.pop()
            out.append(" or ")
            i += 2
            while i < n and source[i] == " ":
                i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def postprocess_python_output(source: str) -> str:
    """
    Normalize translated Python: spaces-only indentation, strip Java semicolons,
    remove trivial class wrappers, fix str/int concatenation in print(), and
    sanitize main() signatures. Aims for executable output without changing
    non-output translation logic elsewhere.
    """
    if not source.strip():
        return source

    source = _remove_class_wrappers(source)
    lines = source.split("\n")
    fixed_lines = []
    for line in lines:
        line = _leading_whitespace_to_spaces(line)
        line = _strip_trailing_java_semicolon(line)
        line = _fix_java_comma_chained_declarations(line)
        fixed_lines.append(line)
    source = "\n".join(fixed_lines)

    source = _fix_else_if(source)
    source = _fix_try_catch_finally(source)
    source = _java_logical_ops_to_python(source)
    source = _replace_java_literals_outside_strings(source)
    source = _java_int_division_to_floor(source)
    source = _java_array_length_to_len(source)
    source = _fix_main_signature(source)
    source = _fix_print_calls(source)
    source = _fix_class_style_main_invocation(source)

    try:
        compile(source, "<translated>", "exec")
    except SyntaxError:
        pass

    return source


def assemble_python_with_indentation(tokens: List[str]) -> str:
    """
    Build Python source from translated tokens using brace-driven indentation.
    The translator emits ':' for '{' and '\t' tokens for '}'.
    """
    lines: List[List[str]] = []
    current: List[str] = []
    for tok in tokens:
        if tok == "\n":
            lines.append(current)
            current = []
        else:
            current.append(tok)
    if current:
        lines.append(current)

    out_lines: List[str] = []
    indent_level = 0
    for line_tokens in lines:
        if not line_tokens:
            out_lines.append("")
            continue
        close_count = line_tokens.count("\t")
        if close_count:
            indent_level = max(0, indent_level - close_count)
        filtered = [t for t in line_tokens if t != "\t"]
        line = "".join(filtered)
        if not line.strip():
            out_lines.append("")
            continue
        line = line.lstrip(" ")
        out_lines.append((" " * (indent_level * 4)) + line)
        if _line_opens_block(line):
            indent_level += 1
    return "\n".join(out_lines)


class CollectionTranslator:
    """Handles translation of Java collections to Python equivalents."""
    
    @staticmethod
    def translate_array_init(java_array: str) -> str:
        """Converts Java array initialization to Python list."""
        # Handle cases like: int[] arr = new int[10];
        # or String[] names = {"John", "Jane"};
        if "new" in java_array:
            # Handle array size initialization
            size_start = java_array.find("[") + 1
            size_end = java_array.find("]")
            if size_start > 0 and size_end > 0:
                size = java_array[size_start:size_end]
                return f"[None] * {size}"
        elif "{" in java_array:
            # Handle direct initialization
            content = java_array[java_array.find("{") + 1:java_array.find("}")]
            return f"[{content}]"
        return "[]"

    @staticmethod
    def translate_arraylist(java_list: str) -> str:
        """Converts Java ArrayList operations to Python list operations."""
        # Map common ArrayList methods to Python list methods
        java_to_python = {
            ".add(": ".append(",
            ".remove(": ".remove(",
            ".get(": "[",
            ".set(": "[",
            ".size()": "len(",
            ".clear()": ".clear()",
            ".isEmpty()": "not ",
        }
        
        result = java_list
        for java_op, python_op in java_to_python.items():
            result = result.replace(java_op, python_op)
            
        # Handle special case for .get() and .set()
        if "](" in result:  # From .get( or .set(
            result = result.replace("](", "] = ")
            
        return result

    @staticmethod
    def translate_hashmap(java_map: str) -> str:
        """Converts Java HashMap operations to Python dict operations."""
        # Map common HashMap methods to Python dict methods
        java_to_python = {
            ".put(": "[",
            ".get(": ".get(",
            ".remove(": ".pop(",
            ".containsKey(": " in ",
            ".size()": "len(",
            ".clear()": ".clear()",
            ".isEmpty()": "not ",
        }
        
        result = java_map
        for java_op, python_op in java_to_python.items():
            result = result.replace(java_op, python_op)
            
        # Handle special case for .put()
        if "](" in result:  # From .put(
            result = result.replace("](", "] = ")
            
        return result

class ExceptionHandler:
    """Handles translation of Java exception handling to Python."""
    
    # Mapping of common Java exceptions to Python exceptions
    EXCEPTION_MAP = {
        "Exception": "Exception",
        "RuntimeException": "RuntimeError",
        "IllegalArgumentException": "ValueError",
        "NullPointerException": "AttributeError",
        "IndexOutOfBoundsException": "IndexError",
        "IOException": "IOError",
        "FileNotFoundException": "FileNotFoundError",
        "ArithmeticException": "ArithmeticError",
        "NumberFormatException": "ValueError",
    }

    @staticmethod
    def translate_try_catch(java_code: str) -> str:
        """Converts Java try-catch blocks to Python try-except."""
        lines = java_code.split("\n")
        python_code = []
        in_try_block = False
        
        for line in lines:
            line = line.strip()
            
            if line.startswith("try {"):
                python_code.append("try:")
                in_try_block = True
            elif line.startswith("catch ("):
                # Extract exception type and variable
                catch_info = line[line.find("(")+1:line.find(")")]
                exception_type, var_name = catch_info.split()
                
                # Map Java exception to Python equivalent
                python_exception = ExceptionHandler.EXCEPTION_MAP.get(
                    exception_type, "Exception")
                
                python_code.append(f"except {python_exception} as {var_name}:")
            elif line.startswith("finally {"):
                python_code.append("finally:")
            elif line == "}":
                if in_try_block:
                    in_try_block = False
            else:
                # Add indentation for block contents
                if line:
                    python_code.append("    " + line)
        
        return "\n".join(python_code)

    @staticmethod
    def translate_throws(method_signature: str) -> str:
        """Handles Java throws declarations in method signatures."""
        # In Python, we don't need throws declarations
        # This method removes them from the signature
        if "throws" in method_signature:
            return method_signature[:method_signature.find("throws")].strip()
        return method_signature 


def _map_java_exception(java_type: str) -> str:
    t = java_type.strip()
    if "." in t:
        t = t.split(".")[-1]
    return ExceptionHandler.EXCEPTION_MAP.get(t, t or "Exception")


def _fix_try_catch_finally(source: str) -> str:
    lines = source.split("\n")
    out: List[str] = []
    catch_re = re.compile(r"^(?P<indent>\s*)catch\s*\((?P<inside>[^)]*)\)\s*:?\s*$")
    try_re = re.compile(r"^(?P<indent>\s*)try\s*:?\s*$")
    finally_re = re.compile(r"^(?P<indent>\s*)finally\s*:?\s*$")

    for line in lines:
        m_try = try_re.match(line)
        if m_try:
            out.append(f"{m_try.group('indent')}try:")
            continue
        m_finally = finally_re.match(line)
        if m_finally:
            out.append(f"{m_finally.group('indent')}finally:")
            continue
        m_catch = catch_re.match(line)
        if m_catch:
            indent = m_catch.group("indent")
            inside = m_catch.group("inside").strip()
            if not inside:
                out.append(f"{indent}except:")
                continue
            parts = [p.strip() for p in inside.split("|") if p.strip()]
            types: List[str] = []
            var_name: Optional[str] = None
            for idx, part in enumerate(parts):
                tokens = part.split()
                if len(tokens) >= 2:
                    if idx == len(parts) - 1:
                        var_name = tokens[-1]
                        type_part = " ".join(tokens[:-1])
                    else:
                        type_part = " ".join(tokens)
                else:
                    type_part = tokens[0]
                types.append(_map_java_exception(type_part))
            if len(types) == 1:
                exc_part = types[0]
            else:
                exc_part = "(" + ", ".join(types) + ")"
            if var_name:
                out.append(f"{indent}except {exc_part} as {var_name}:")
            else:
                out.append(f"{indent}except {exc_part}:")
            continue
        out.append(line)
    return "\n".join(out)
