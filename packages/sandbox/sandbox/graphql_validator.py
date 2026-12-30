"""Pure-Python offline Shopify Admin GraphQL SDL & operation validator.

Zero network calls and zero third-party GraphQL dependencies (stdlib only).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_API_VERSION = "2026-10"
DEFAULT_SCHEMA_PATH = (
    Path(__file__).resolve().parents[3]
    / "schemas"
    / "shopify-graphql"
    / "shopify_admin_2026_10_slim.graphql"
)

FORBIDDEN_MUTATIONS: frozenset[str] = frozenset(
    {
        "productDelete",
        "productDeleteAsync",
        "productVariantsBulkDelete",
        "orderDelete",
        "orderCancel",
        "refundCreate",
        "publishablePublish",
        "publishablePublishToCurrentChannel",
        "themePublish",
        "themeDelete",
    }
)

_API_VERSION_RE = re.compile(r"API\s+Version:\s*([0-9]{4}-[0-9]{2}|unstable)", re.IGNORECASE)
_SINGLE_CHAR_PUNCT = frozenset("!$&():=@[]{|}")
_ESCAPE_CHARS = frozenset('"\\/bfnrt')
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")

# ---------------------------------------------------------------------------
# Public result models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GraphQLValidationIssue:
    """Structured validation issue emitted by the offline validator."""

    code: str
    message: str
    path: str | None = None
    line: int | None = None
    column: int | None = None


@dataclass
class GraphQLValidationResult:
    """Outcome of validating a GraphQL operation against the offline SDL schema."""

    valid: bool
    api_version: str
    operation_type: str | None
    root_fields: list[str] = field(default_factory=list)
    issues: list[GraphQLValidationIssue] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Lexer
# ---------------------------------------------------------------------------


class _GraphQLSyntaxError(Exception):
    def __init__(self, message: str, line: int | None = None, column: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.line = line
        self.column = column


@dataclass(frozen=True)
class _Token:
    kind: str
    value: str
    line: int
    column: int


def _tokenize(source: str) -> list[_Token]:
    tokens: list[_Token] = []
    n = len(source)
    i = 0
    line = 1
    col = 1

    while i < n:
        ch = source[i]

        # Whitespace, insignificant commas, and UTF-8 BOM.
        if ch in " \t\r\n,\ufeff":
            if ch == "\n":
                line += 1
                col = 1
            elif ch == "\r":
                if i + 1 < n and source[i + 1] == "\n":
                    i += 1
                line += 1
                col = 1
            else:
                col += 1
            i += 1
            continue

        # Line comment.
        if ch == "#":
            while i < n and source[i] not in "\r\n":
                i += 1
                col += 1
            continue

        start_line, start_col = line, col

        # Spread operator.
        if ch == ".":
            if source[i : i + 3] == "...":
                tokens.append(_Token("...", "...", start_line, start_col))
                i += 3
                col += 3
                continue
            raise _GraphQLSyntaxError("Unexpected '.' token; expected '...'.", start_line, start_col)

        # Single-character punctuators.
        if ch in _SINGLE_CHAR_PUNCT:
            tokens.append(_Token(ch, ch, start_line, start_col))
            i += 1
            col += 1
            continue

        # Block string or single-line string.
        if ch == '"':
            if source[i : i + 3] == '"""':
                tok, i, line, col = _read_block_string(source, i, line, col)
                tokens.append(tok)
                continue
            tok, i, line, col = _read_string(source, i, line, col)
            tokens.append(tok)
            continue

        # Name.
        if ch == "_" or ("A" <= ch <= "Z") or ("a" <= ch <= "z"):
            j = i + 1
            while j < n and (
                source[j] == "_"
                or ("A" <= source[j] <= "Z")
                or ("a" <= source[j] <= "z")
                or ("0" <= source[j] <= "9")
            ):
                j += 1
            val = source[i:j]
            tokens.append(_Token("NAME", val, start_line, start_col))
            col += j - i
            i = j
            continue

        # Int or Float.
        if ch == "-" or ("0" <= ch <= "9"):
            tok, i, col = _read_number(source, i, line, col)
            tokens.append(tok)
            continue

        raise _GraphQLSyntaxError(f"Unexpected character {ch!r}.", start_line, start_col)

    tokens.append(_Token("EOF", "", line, col))
    return tokens


def _read_block_string(source: str, i: int, line: int, col: int) -> tuple[_Token, int, int, int]:
    start_line, start_col = line, col
    n = len(source)
    i += 3
    col += 3
    chars: list[str] = []
    while i < n:
        if source[i : i + 4] == '\\"""':
            chars.append('"""')
            i += 4
            col += 4
            continue
        if source[i : i + 3] == '"""':
            return _Token("STRING", "".join(chars), start_line, start_col), i + 3, line, col + 3
        ch = source[i]
        chars.append(ch)
        if ch == "\n":
            line += 1
            col = 1
        elif ch == "\r":
            if i + 1 < n and source[i + 1] == "\n":
                i += 1
                chars.append("\n")
            line += 1
            col = 1
        else:
            col += 1
        i += 1
    raise _GraphQLSyntaxError("Unterminated block string.", start_line, start_col)


def _read_string(source: str, i: int, line: int, col: int) -> tuple[_Token, int, int, int]:
    start_line, start_col = line, col
    n = len(source)
    i += 1
    col += 1
    chars: list[str] = []
    while i < n:
        ch = source[i]
        if ch == '"':
            return _Token("STRING", "".join(chars), start_line, start_col), i + 1, line, col + 1
        if ch in "\r\n":
            raise _GraphQLSyntaxError("Unterminated string literal.", start_line, start_col)
        if ord(ch) < 0x20 and ch != "\t":
            raise _GraphQLSyntaxError(f"Invalid control character in string at column {col}.", line, col)
        if ch == "\\":
            i += 1
            col += 1
            if i >= n:
                raise _GraphQLSyntaxError("Unterminated escape sequence in string.", start_line, start_col)
            esc = source[i]
            if esc == "u":
                hex_part = source[i + 1 : i + 5]
                if len(hex_part) != 4 or not all(c in _HEX_DIGITS for c in hex_part):
                    raise _GraphQLSyntaxError("Invalid unicode escape sequence.", line, col)
                chars.append(chr(int(hex_part, 16)))
                i += 5
                col += 5
                continue
            if esc not in _ESCAPE_CHARS:
                raise _GraphQLSyntaxError(f"Invalid escape sequence '\\{esc}'.", line, col)
            chars.append(esc)
            i += 1
            col += 1
            continue
        chars.append(ch)
        i += 1
        col += 1
    raise _GraphQLSyntaxError("Unterminated string literal.", start_line, start_col)


def _read_number(source: str, i: int, line: int, col: int) -> tuple[_Token, int, int]:
    start = i
    start_col = col
    n = len(source)
    is_float = False

    if source[i] == "-":
        i += 1
        col += 1
        if i >= n or not ("0" <= source[i] <= "9"):
            raise _GraphQLSyntaxError("Invalid number token: expected digit after '-'.", line, start_col)

    if source[i] == "0":
        i += 1
        col += 1
        if i < n and "0" <= source[i] <= "9":
            raise _GraphQLSyntaxError("Invalid number token: leading zeros are not allowed.", line, start_col)
    else:
        while i < n and "0" <= source[i] <= "9":
            i += 1
            col += 1

    if i < n and source[i] == ".":
        is_float = True
        i += 1
        col += 1
        if i >= n or not ("0" <= source[i] <= "9"):
            raise _GraphQLSyntaxError("Invalid float token: expected digit after '.'.", line, start_col)
        while i < n and "0" <= source[i] <= "9":
            i += 1
            col += 1

    if i < n and source[i] in "eE":
        is_float = True
        i += 1
        col += 1
        if i < n and source[i] in "+-":
            i += 1
            col += 1
        if i >= n or not ("0" <= source[i] <= "9"):
            raise _GraphQLSyntaxError("Invalid float exponent.", line, start_col)
        while i < n and "0" <= source[i] <= "9":
            i += 1
            col += 1

    if i < n and (source[i] == "." or source[i] == "_" or source[i].isalpha()):
        raise _GraphQLSyntaxError(f"Invalid number followed by {source[i]!r}.", line, col)

    kind = "FLOAT" if is_float else "INT"
    return _Token(kind, source[start:i], line, start_col), i, col


# ---------------------------------------------------------------------------
# Recursive-descent parser base & shared GraphQL types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _TypeRef:
    name: str
    is_list: bool = False
    non_null: bool = False
    inner: _TypeRef | None = None

    @property
    def base_name(self) -> str:
        cur = self
        while cur.is_list and cur.inner is not None:
            cur = cur.inner
        return cur.name

    def __str__(self) -> str:
        base = f"[{self.inner}]" if self.is_list else self.name
        return f"{base}!" if self.non_null else base


class _Parser:
    def __init__(self, tokens: list[_Token]) -> None:
        self._tokens = tokens
        self._pos = 0

    def peek(self, offset: int = 0) -> _Token:
        idx = self._pos + offset
        if idx >= len(self._tokens):
            return self._tokens[-1]
        return self._tokens[idx]

    def advance(self) -> _Token:
        tok = self._tokens[self._pos]
        if self._pos < len(self._tokens) - 1:
            self._pos += 1
        return tok

    def match(self, kind: str, value: str | None = None) -> _Token | None:
        tok = self.peek()
        if tok.kind == kind and (value is None or tok.value == value):
            return self.advance()
        return None

    def expect(self, kind: str, value: str | None = None) -> _Token:
        tok = self.peek()
        if tok.kind == kind and (value is None or tok.value == value):
            return self.advance()
        expected = repr(value) if value is not None else kind
        found = "EOF" if tok.kind == "EOF" else repr(tok.value)
        raise _GraphQLSyntaxError(f"Expected {expected}, got {found}.", tok.line, tok.column)

    def parse_type_ref(self) -> _TypeRef:
        if self.match("["):
            inner = self.parse_type_ref()
            self.expect("]")
            non_null = self.match("!") is not None
            return _TypeRef(name="", is_list=True, non_null=non_null, inner=inner)
        name_tok = self.expect("NAME")
        non_null = self.match("!") is not None
        return _TypeRef(name=name_tok.value, is_list=False, non_null=non_null)

    def skip_value_collecting_vars(self, vars_out: list[tuple[str, _Token]] | None) -> None:
        tok = self.peek()
        if tok.kind == "$":
            self.advance()
            name_tok = self.expect("NAME")
            if vars_out is not None:
                vars_out.append((name_tok.value, name_tok))
            return
        if tok.kind in ("INT", "FLOAT", "STRING"):
            self.advance()
            return
        if tok.kind == "NAME" and tok.value in ("true", "false", "null"):
            self.advance()
            return
        if tok.kind == "NAME":
            # Enum literal.
            self.advance()
            return
        if tok.kind == "[":
            self.advance()
            while not self.match("]"):
                if self.peek().kind == "EOF":
                    t = self.peek()
                    raise _GraphQLSyntaxError("Unterminated list literal.", t.line, t.column)
                self.skip_value_collecting_vars(vars_out)
            return
        if tok.kind == "{":
            self.advance()
            while not self.match("}"):
                if self.peek().kind == "EOF":
                    t = self.peek()
                    raise _GraphQLSyntaxError("Unterminated input object literal.", t.line, t.column)
                self.expect("NAME")
                self.expect(":")
                self.skip_value_collecting_vars(vars_out)
            return
        raise _GraphQLSyntaxError(f"Expected value token, got {tok.value!r}.", tok.line, tok.column)

    def parse_arguments(self) -> list[_ArgNode]:
        if not self.match("("):
            return []
        args: list[_ArgNode] = []
        if self.peek().kind == ")":
            t = self.peek()
            raise _GraphQLSyntaxError("Empty argument list '()' is invalid.", t.line, t.column)
        while not self.match(")"):
            if self.peek().kind == "EOF":
                t = self.peek()
                raise _GraphQLSyntaxError("Unterminated argument list.", t.line, t.column)
            name_tok = self.expect("NAME")
            self.expect(":")
            var_refs: list[tuple[str, _Token]] = []
            self.skip_value_collecting_vars(var_refs)
            args.append(_ArgNode(name=name_tok.value, var_refs=var_refs, line=name_tok.line, column=name_tok.column))
        return args

    def parse_directives_vars(self) -> list[tuple[str, _Token]]:
        vars_out: list[tuple[str, _Token]] = []
        while self.match("@"):
            self.expect("NAME")
            for arg in self.parse_arguments():
                vars_out.extend(arg.var_refs)
        return vars_out


# ---------------------------------------------------------------------------
# SDL schema model & parser
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _ArgDef:
    name: str
    type_ref: _TypeRef
    has_default: bool


@dataclass(frozen=True)
class _FieldDef:
    name: str
    args: dict[str, _ArgDef]
    type_ref: _TypeRef


@dataclass
class _TypeDef:
    kind: str  # SCALAR | ENUM | OBJECT | INTERFACE | UNION | INPUT
    name: str
    fields: dict[str, _FieldDef] = field(default_factory=dict)
    interfaces: set[str] = field(default_factory=set)
    possible_types: set[str] = field(default_factory=set)


@dataclass
class _Schema:
    api_version: str
    query_type: str | None
    mutation_type: str | None
    subscription_type: str | None
    types: dict[str, _TypeDef] = field(default_factory=dict)

    def resolve_query_type(self) -> str | None:
        if self.query_type and self.query_type in self.types:
            return self.query_type
        for candidate in ("QueryRoot", "Query"):
            if candidate in self.types:
                return candidate
        return None

    def resolve_mutation_type(self) -> str | None:
        if self.mutation_type and self.mutation_type in self.types:
            return self.mutation_type
        if "Mutation" in self.types:
            return "Mutation"
        return None

    def is_composite(self, type_name: str) -> bool:
        tdef = self.types.get(type_name)
        return tdef is not None and tdef.kind in ("OBJECT", "INTERFACE", "UNION")

    def is_fragment_compatible(self, parent_name: str, cond_name: str) -> bool:
        if parent_name == cond_name:
            return True
        parent = self.types.get(parent_name)
        cond = self.types.get(cond_name)
        if parent is None or cond is None:
            return False
        if parent.kind == "UNION":
            return cond_name in parent.possible_types
        if cond.kind == "UNION":
            return parent_name in cond.possible_types
        if parent.kind == "INTERFACE":
            return cond_name in parent.possible_types or parent_name in cond.interfaces
        if cond.kind == "INTERFACE":
            return cond_name in parent.interfaces or parent_name in cond.possible_types
        return False


class _SDLParser(_Parser):
    def parse_schema(self, api_version: str) -> _Schema:
        schema = _Schema(
            api_version=api_version,
            query_type=None,
            mutation_type=None,
            subscription_type=None,
        )
        while self.peek().kind != "EOF":
            # Optional description string before type/schema definition.
            if self.peek().kind == "STRING":
                self.advance()
                continue
            kw_tok = self.expect("NAME")
            kw = kw_tok.value
            if kw == "extend":
                kw_tok = self.expect("NAME")
                kw = kw_tok.value
            if kw == "schema":
                self._parse_schema_def(schema)
            elif kw == "scalar":
                name = self.expect("NAME").value
                self.parse_directives_vars()
                schema.types[name] = _TypeDef(kind="SCALAR", name=name)
            elif kw == "enum":
                self._parse_enum_def(schema)
            elif kw == "type":
                self._parse_object_or_interface(schema, "OBJECT")
            elif kw == "interface":
                self._parse_object_or_interface(schema, "INTERFACE")
            elif kw == "union":
                self._parse_union_def(schema)
            elif kw == "input":
                self._parse_input_def(schema)
            elif kw == "directive":
                self._skip_directive_def()
            else:
                raise _GraphQLSyntaxError(
                    f"Unsupported SDL keyword {kw!r}.", kw_tok.line, kw_tok.column
                )

        # Populate interface possible_types from object declarations.
        for tdef in schema.types.values():
            if tdef.kind in ("OBJECT", "INTERFACE"):
                for iface_name in tdef.interfaces:
                    iface = schema.types.get(iface_name)
                    if iface is not None and iface.kind == "INTERFACE":
                        iface.possible_types.add(tdef.name)
        return schema

    def _parse_schema_def(self, schema: _Schema) -> None:
        self.parse_directives_vars()
        self.expect("{")
        while not self.match("}"):
            op = self.expect("NAME").value
            self.expect(":")
            type_name = self.expect("NAME").value
            if op == "query":
                schema.query_type = type_name
            elif op == "mutation":
                schema.mutation_type = type_name
            elif op == "subscription":
                schema.subscription_type = type_name
            else:
                raise _GraphQLSyntaxError(f"Unknown root operation {op!r} in schema block.")

    def _parse_enum_def(self, schema: _Schema) -> None:
        name = self.expect("NAME").value
        self.parse_directives_vars()
        tdef = schema.types.setdefault(name, _TypeDef(kind="ENUM", name=name))
        if self.match("{"):
            while not self.match("}"):
                if self.peek().kind == "STRING":
                    self.advance()
                    continue
                self.expect("NAME")
                self.parse_directives_vars()
        schema.types[name] = tdef

    def _parse_object_or_interface(self, schema: _Schema, kind: str) -> None:
        name = self.expect("NAME").value
        interfaces: set[str] = set()
        if self.match("NAME", "implements"):
            self.match("&")
            interfaces.add(self.expect("NAME").value)
            while self.match("&"):
                interfaces.add(self.expect("NAME").value)
        self.parse_directives_vars()
        tdef = schema.types.setdefault(name, _TypeDef(kind=kind, name=name))
        tdef.kind = kind
        tdef.interfaces.update(interfaces)
        if self.match("{"):
            while not self.match("}"):
                if self.peek().kind == "STRING":
                    self.advance()
                    continue
                field_name = self.expect("NAME").value
                args = self._parse_arg_defs()
                self.expect(":")
                type_ref = self.parse_type_ref()
                self.parse_directives_vars()
                tdef.fields[field_name] = _FieldDef(name=field_name, args=args, type_ref=type_ref)

    def _parse_arg_defs(self) -> dict[str, _ArgDef]:
        if not self.match("("):
            return {}
        args: dict[str, _ArgDef] = {}
        while not self.match(")"):
            if self.peek().kind == "STRING":
                self.advance()
                continue
            arg_name = self.expect("NAME").value
            self.expect(":")
            type_ref = self.parse_type_ref()
            has_default = False
            if self.match("="):
                has_default = True
                self.skip_value_collecting_vars(None)
            self.parse_directives_vars()
            args[arg_name] = _ArgDef(name=arg_name, type_ref=type_ref, has_default=has_default)
        return args

    def _parse_union_def(self, schema: _Schema) -> None:
        name = self.expect("NAME").value
        self.parse_directives_vars()
        tdef = schema.types.setdefault(name, _TypeDef(kind="UNION", name=name))
        if self.match("="):
            self.match("|")
            tdef.possible_types.add(self.expect("NAME").value)
            while self.match("|"):
                tdef.possible_types.add(self.expect("NAME").value)

    def _parse_input_def(self, schema: _Schema) -> None:
        name = self.expect("NAME").value
        self.parse_directives_vars()
        tdef = schema.types.setdefault(name, _TypeDef(kind="INPUT", name=name))
        if self.match("{"):
            while not self.match("}"):
                if self.peek().kind == "STRING":
                    self.advance()
                    continue
                field_name = self.expect("NAME").value
                self.expect(":")
                type_ref = self.parse_type_ref()
                has_default = False
                if self.match("="):
                    has_default = True
                    self.skip_value_collecting_vars(None)
                self.parse_directives_vars()
                tdef.fields[field_name] = _FieldDef(name=field_name, args={}, type_ref=type_ref)

    def _skip_directive_def(self) -> None:
        self.expect("@")
        self.expect("NAME")
        self._parse_arg_defs()
        self.match("NAME", "repeatable")
        self.expect("NAME", "on")
        self.match("|")
        self.expect("NAME")
        while self.match("|"):
            self.expect("NAME")


_SCHEMA_CACHE: dict[tuple[Path, int, int], _Schema] = {}


def _load_schema(schema_path: Path | None) -> _Schema:
    path = (schema_path or DEFAULT_SCHEMA_PATH).resolve()
    stat = path.stat()
    cache_key = (path, stat.st_mtime_ns, stat.st_size)
    cached = _SCHEMA_CACHE.get(cache_key)
    if cached is not None:
        return cached
    sdl_text = path.read_text(encoding="utf-8")
    match = _API_VERSION_RE.search(sdl_text)
    api_version = match.group(1) if match else DEFAULT_API_VERSION
    schema = _SDLParser(_tokenize(sdl_text)).parse_schema(api_version)
    _SCHEMA_CACHE[cache_key] = schema
    return schema


# ---------------------------------------------------------------------------
# Executable GraphQL document AST & parser
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _ArgNode:
    name: str
    var_refs: list[tuple[str, _Token]]
    line: int
    column: int


@dataclass(frozen=True)
class _VarDefNode:
    name: str
    type_ref: _TypeRef
    has_default: bool
    line: int
    column: int


@dataclass(frozen=True)
class _FieldNode:
    alias: str | None
    name: str
    arguments: list[_ArgNode]
    directive_vars: list[tuple[str, _Token]]
    selection_set: list[Any] | None
    line: int
    column: int


@dataclass(frozen=True)
class _InlineFragmentNode:
    type_condition: str | None
    directive_vars: list[tuple[str, _Token]]
    selection_set: list[Any]
    line: int
    column: int


@dataclass(frozen=True)
class _FragmentSpreadNode:
    name: str
    directive_vars: list[tuple[str, _Token]]
    line: int
    column: int


@dataclass(frozen=True)
class _OperationNode:
    operation: str
    name: str | None
    variable_defs: list[_VarDefNode]
    directive_vars: list[tuple[str, _Token]]
    selection_set: list[Any]
    line: int
    column: int


@dataclass(frozen=True)
class _FragmentDefNode:
    name: str
    type_condition: str
    selection_set: list[Any]
    line: int
    column: int


class _DocumentParser(_Parser):
    def parse_document(self) -> tuple[list[_OperationNode], dict[str, _FragmentDefNode]]:
        operations: list[_OperationNode] = []
        fragments: dict[str, _FragmentDefNode] = {}
        while self.peek().kind != "EOF":
            tok = self.peek()
            if tok.kind == "{":
                sel = self._parse_selection_set()
                operations.append(
                    _OperationNode(
                        operation="query",
                        name=None,
                        variable_defs=[],
                        directive_vars=[],
                        selection_set=sel,
                        line=tok.line,
                        column=tok.column,
                    )
                )
            elif tok.kind == "NAME" and tok.value in ("query", "mutation", "subscription"):
                operations.append(self._parse_operation())
            elif tok.kind == "NAME" and tok.value == "fragment":
                frag = self._parse_fragment_def()
                if frag.name in fragments:
                    raise _GraphQLSyntaxError(f"Duplicate fragment '{frag.name}'.", frag.line, frag.column)
                fragments[frag.name] = frag
            else:
                raise _GraphQLSyntaxError(
                    f"Unexpected token {tok.value!r} at document root.", tok.line, tok.column
                )
        if not operations and not fragments:
            raise _GraphQLSyntaxError("GraphQL document is empty.", 1, 1)
        return operations, fragments

    def _parse_operation(self) -> _OperationNode:
        op_tok = self.advance()
        op_name: str | None = None
        if self.peek().kind == "NAME":
            op_name = self.advance().value
        var_defs = self._parse_variable_defs()
        directive_vars = self.parse_directives_vars()
        sel = self._parse_selection_set()
        return _OperationNode(
            operation=op_tok.value,
            name=op_name,
            variable_defs=var_defs,
            directive_vars=directive_vars,
            selection_set=sel,
            line=op_tok.line,
            column=op_tok.column,
        )

    def _parse_variable_defs(self) -> list[_VarDefNode]:
        if not self.match("("):
            return []
        defs: list[_VarDefNode] = []
        if self.peek().kind == ")":
            t = self.peek()
            raise _GraphQLSyntaxError("Empty variable definition list '()' is invalid.", t.line, t.column)
        while not self.match(")"):
            if self.peek().kind == "EOF":
                t = self.peek()
                raise _GraphQLSyntaxError("Unterminated variable definition list.", t.line, t.column)
            self.expect("$")
            name_tok = self.expect("NAME")
            self.expect(":")
            type_ref = self.parse_type_ref()
            has_default = False
            if self.match("="):
                has_default = True
                self.skip_value_collecting_vars(None)
            self.parse_directives_vars()
            defs.append(
                _VarDefNode(
                    name=name_tok.value,
                    type_ref=type_ref,
                    has_default=has_default,
                    line=name_tok.line,
                    column=name_tok.column,
                )
            )
        return defs

    def _parse_fragment_def(self) -> _FragmentDefNode:
        frag_tok = self.expect("NAME", "fragment")
        name_tok = self.expect("NAME")
        if name_tok.value == "on":
            raise _GraphQLSyntaxError("Fragment name cannot be 'on'.", name_tok.line, name_tok.column)
        self.expect("NAME", "on")
        type_cond = self.expect("NAME").value
        self.parse_directives_vars()
        sel = self._parse_selection_set()
        return _FragmentDefNode(
            name=name_tok.value,
            type_condition=type_cond,
            selection_set=sel,
            line=frag_tok.line,
            column=frag_tok.column,
        )

    def _parse_selection_set(self) -> list[Any]:
        open_tok = self.expect("{")
        selections: list[Any] = []
        while not self.match("}"):
            if self.peek().kind == "EOF":
                t = self.peek()
                raise _GraphQLSyntaxError("Unterminated selection set; expected '}'.", t.line, t.column)
            if self.match("..."):
                selections.append(self._parse_fragment_selection())
            else:
                selections.append(self._parse_field())
        if not selections:
            raise _GraphQLSyntaxError("Selection set cannot be empty.", open_tok.line, open_tok.column)
        return selections

    def _parse_fragment_selection(self) -> _InlineFragmentNode | _FragmentSpreadNode:
        tok = self.peek()
        if tok.kind == "NAME" and tok.value == "on":
            self.advance()
            type_cond = self.expect("NAME").value
            dir_vars = self.parse_directives_vars()
            sel = self._parse_selection_set()
            return _InlineFragmentNode(type_cond, dir_vars, sel, tok.line, tok.column)
        if tok.kind in ("@", "{"):
            dir_vars = self.parse_directives_vars()
            sel = self._parse_selection_set()
            return _InlineFragmentNode(None, dir_vars, sel, tok.line, tok.column)
        name_tok = self.expect("NAME")
        dir_vars = self.parse_directives_vars()
        return _FragmentSpreadNode(name_tok.value, dir_vars, name_tok.line, name_tok.column)

    def _parse_field(self) -> _FieldNode:
        first_tok = self.expect("NAME")
        alias: str | None = None
        name_tok = first_tok
        if self.match(":"):
            alias = first_tok.value
            name_tok = self.expect("NAME")
        arguments = self.parse_arguments()
        dir_vars = self.parse_directives_vars()
        selection_set: list[Any] | None = None
        if self.peek().kind == "{":
            selection_set = self._parse_selection_set()
        return _FieldNode(
            alias=alias,
            name=name_tok.value,
            arguments=arguments,
            directive_vars=dir_vars,
            selection_set=selection_set,
            line=name_tok.line,
            column=name_tok.column,
        )


# ---------------------------------------------------------------------------
# Validation engine
# ---------------------------------------------------------------------------


def _check_variable_refs(
    var_refs: list[tuple[str, _Token]],
    declared_vars: set[str],
    path: str,
    issues: list[GraphQLValidationIssue],
) -> None:
    for var_name, tok in var_refs:
        if var_name not in declared_vars:
            issues.append(
                GraphQLValidationIssue(
                    code="UNDEFINED_VARIABLE",
                    message=f"Variable '${var_name}' is used but not declared in the operation.",
                    path=path,
                    line=tok.line,
                    column=tok.column,
                )
            )


def _validate_selection_set(
    selections: list[Any],
    parent_type_name: str,
    path: str,
    *,
    is_root: bool,
    operation_type: str,
    schema: _Schema,
    fragments: dict[str, _FragmentDefNode],
    declared_vars: set[str],
    visited_fragments: frozenset[str],
    root_fields: list[str],
    issues: list[GraphQLValidationIssue],
) -> None:
    parent_def = schema.types.get(parent_type_name)
    for node in selections:
        if isinstance(node, _FieldNode):
            actual_name = node.name
            field_path = f"{path}.{actual_name}" if path else actual_name

            if is_root:
                root_fields.append(actual_name)
                if operation_type == "mutation" and actual_name in FORBIDDEN_MUTATIONS:
                    alias_note = f" (aliased as '{node.alias}')" if node.alias else ""
                    issues.append(
                        GraphQLValidationIssue(
                            code="FORBIDDEN_MUTATION",
                            message=(
                                f"Mutation '{actual_name}'{alias_note} is permanently forbidden."
                            ),
                            path=field_path,
                            line=node.line,
                            column=node.column,
                        )
                    )
                    continue

            for arg in node.arguments:
                _check_variable_refs(arg.var_refs, declared_vars, f"{field_path}({arg.name})", issues)
            _check_variable_refs(node.directive_vars, declared_vars, field_path, issues)

            if actual_name == "__typename":
                if node.arguments:
                    for arg in node.arguments:
                        issues.append(
                            GraphQLValidationIssue(
                                code="UNKNOWN_ARGUMENT",
                                message=f"Unknown argument '{arg.name}' on meta-field '__typename'.",
                                path=field_path,
                                line=arg.line,
                                column=arg.column,
                            )
                        )
                if node.selection_set is not None:
                    issues.append(
                        GraphQLValidationIssue(
                            code="SYNTAX_ERROR",
                            message="Meta-field '__typename' must not have a selection set.",
                            path=field_path,
                            line=node.line,
                            column=node.column,
                        )
                    )
                continue

            if parent_def is None or parent_def.kind == "UNION" or actual_name not in parent_def.fields:
                issues.append(
                    GraphQLValidationIssue(
                        code="UNKNOWN_FIELD",
                        message=f"Field '{actual_name}' does not exist on type '{parent_type_name}'.",
                        path=field_path,
                        line=node.line,
                        column=node.column,
                    )
                )
                continue

            field_def = parent_def.fields[actual_name]
            provided_args: set[str] = set()
            for arg in node.arguments:
                provided_args.add(arg.name)
                if arg.name not in field_def.args:
                    issues.append(
                        GraphQLValidationIssue(
                            code="UNKNOWN_ARGUMENT",
                            message=(
                                f"Unknown argument '{arg.name}' on field "
                                f"'{parent_type_name}.{actual_name}'."
                            ),
                            path=f"{field_path}({arg.name})",
                            line=arg.line,
                            column=arg.column,
                        )
                    )
            for arg_name, arg_def in field_def.args.items():
                if arg_def.type_ref.non_null and not arg_def.has_default and arg_name not in provided_args:
                    issues.append(
                        GraphQLValidationIssue(
                            code="MISSING_REQUIRED_ARGUMENT",
                            message=(
                                f"Missing required argument '{arg_name}' ({arg_def.type_ref}) "
                                f"on field '{parent_type_name}.{actual_name}'."
                            ),
                            path=field_path,
                            line=node.line,
                            column=node.column,
                        )
                    )

            ret_base = field_def.type_ref.base_name
            if schema.is_composite(ret_base):
                if node.selection_set is None:
                    issues.append(
                        GraphQLValidationIssue(
                            code="SYNTAX_ERROR",
                            message=(
                                f"Field '{actual_name}' of type '{ret_base}' must have a selection set."
                            ),
                            path=field_path,
                            line=node.line,
                            column=node.column,
                        )
                    )
                else:
                    _validate_selection_set(
                        node.selection_set,
                        ret_base,
                        field_path,
                        is_root=False,
                        operation_type=operation_type,
                        schema=schema,
                        fragments=fragments,
                        declared_vars=declared_vars,
                        visited_fragments=visited_fragments,
                        root_fields=root_fields,
                        issues=issues,
                    )
            elif node.selection_set is not None:
                issues.append(
                    GraphQLValidationIssue(
                        code="SYNTAX_ERROR",
                        message=(
                            f"Field '{actual_name}' of scalar/enum type '{ret_base}' "
                            "must not have a selection set."
                        ),
                        path=field_path,
                        line=node.line,
                        column=node.column,
                    )
                )

        elif isinstance(node, _InlineFragmentNode):
            _check_variable_refs(node.directive_vars, declared_vars, path, issues)
            target_type = node.type_condition or parent_type_name
            if node.type_condition is not None:
                if not schema.is_composite(target_type):
                    issues.append(
                        GraphQLValidationIssue(
                            code="SYNTAX_ERROR",
                            message=f"Unknown composite fragment type condition '{target_type}'.",
                            path=path or None,
                            line=node.line,
                            column=node.column,
                        )
                    )
                    continue
                if not schema.is_fragment_compatible(parent_type_name, target_type):
                    issues.append(
                        GraphQLValidationIssue(
                            code="SYNTAX_ERROR",
                            message=(
                                f"Fragment type condition '{target_type}' is not compatible "
                                f"with parent type '{parent_type_name}'."
                            ),
                            path=path or None,
                            line=node.line,
                            column=node.column,
                        )
                    )
                    continue
            _validate_selection_set(
                node.selection_set,
                target_type,
                path,
                is_root=is_root,
                operation_type=operation_type,
                schema=schema,
                fragments=fragments,
                declared_vars=declared_vars,
                visited_fragments=visited_fragments,
                root_fields=root_fields,
                issues=issues,
            )

        elif isinstance(node, _FragmentSpreadNode):
            _check_variable_refs(node.directive_vars, declared_vars, path, issues)
            frag = fragments.get(node.name)
            if frag is None:
                issues.append(
                    GraphQLValidationIssue(
                        code="SYNTAX_ERROR",
                        message=f"Unknown fragment '{node.name}'.",
                        path=path or None,
                        line=node.line,
                        column=node.column,
                    )
                )
                continue
            if node.name in visited_fragments:
                issues.append(
                    GraphQLValidationIssue(
                        code="SYNTAX_ERROR",
                        message=f"Fragment cycle detected involving '{node.name}'.",
                        path=path or None,
                        line=node.line,
                        column=node.column,
                    )
                )
                continue
            if not schema.is_composite(frag.type_condition) or not schema.is_fragment_compatible(
                parent_type_name, frag.type_condition
            ):
                issues.append(
                    GraphQLValidationIssue(
                        code="SYNTAX_ERROR",
                        message=(
                            f"Fragment '{frag.name}' on '{frag.type_condition}' is not "
                            f"compatible with parent type '{parent_type_name}'."
                        ),
                        path=path or None,
                        line=node.line,
                        column=node.column,
                    )
                )
                continue
            _validate_selection_set(
                frag.selection_set,
                frag.type_condition,
                path,
                is_root=is_root,
                operation_type=operation_type,
                schema=schema,
                fragments=fragments,
                declared_vars=declared_vars,
                visited_fragments=visited_fragments | {node.name},
                root_fields=root_fields,
                issues=issues,
            )


def validate_graphql_operation(
    query: str,
    variables: dict[str, Any] | None = None,
    schema_path: Path | None = None,
) -> GraphQLValidationResult:
    """Validate a GraphQL query/mutation offline against the slim Admin SDL schema."""
    schema = _load_schema(schema_path)
    issues: list[GraphQLValidationIssue] = []
    root_fields: list[str] = []

    if not isinstance(query, str) or not query.strip():
        issues.append(
            GraphQLValidationIssue(
                code="SYNTAX_ERROR",
                message="GraphQL operation must be a non-empty string.",
            )
        )
        return GraphQLValidationResult(
            valid=False,
            api_version=schema.api_version,
            operation_type=None,
            root_fields=root_fields,
            issues=issues,
        )

    if variables is not None and not isinstance(variables, dict):
        issues.append(
            GraphQLValidationIssue(
                code="SYNTAX_ERROR",
                message="Variables payload must be a JSON object/dict when provided.",
            )
        )
        return GraphQLValidationResult(
            valid=False,
            api_version=schema.api_version,
            operation_type=None,
            root_fields=root_fields,
            issues=issues,
        )

    try:
        tokens = _tokenize(query)
        operations, fragments = _DocumentParser(tokens).parse_document()
    except _GraphQLSyntaxError as exc:
        issues.append(
            GraphQLValidationIssue(
                code="SYNTAX_ERROR",
                message=exc.message,
                line=exc.line,
                column=exc.column,
            )
        )
        return GraphQLValidationResult(
            valid=False,
            api_version=schema.api_version,
            operation_type=None,
            root_fields=root_fields,
            issues=issues,
        )

    if not operations:
        issues.append(
            GraphQLValidationIssue(
                code="SYNTAX_ERROR",
                message="GraphQL document must define at least one operation.",
            )
        )
        return GraphQLValidationResult(
            valid=False,
            api_version=schema.api_version,
            operation_type=None,
            root_fields=root_fields,
            issues=issues,
        )

    primary_op_type = operations[0].operation
    for op in operations:
        if op.operation == "subscription":
            issues.append(
                GraphQLValidationIssue(
                    code="UNSUPPORTED_OPERATION",
                    message="Subscription operations are not permitted in the offline sandbox.",
                    line=op.line,
                    column=op.column,
                )
            )
            continue

        root_type_name = (
            schema.resolve_query_type() if op.operation == "query" else schema.resolve_mutation_type()
        )
        if root_type_name is None:
            issues.append(
                GraphQLValidationIssue(
                    code="UNSUPPORTED_OPERATION",
                    message=f"Schema does not define a root type for '{op.operation}'.",
                    line=op.line,
                    column=op.column,
                )
            )
            continue

        declared_vars = {vd.name for vd in op.variable_defs}
        _check_variable_refs(op.directive_vars, declared_vars, op.name or op.operation, issues)

        if variables is not None:
            for vd in op.variable_defs:
                if vd.type_ref.non_null and not vd.has_default:
                    if vd.name not in variables or variables[vd.name] is None:
                        issues.append(
                            GraphQLValidationIssue(
                                code="MISSING_VARIABLE",
                                message=(
                                    f"Missing required variable '${vd.name}' ({vd.type_ref})."
                                ),
                                path=f"${vd.name}",
                                line=vd.line,
                                column=vd.column,
                            )
                        )

        _validate_selection_set(
            op.selection_set,
            root_type_name,
            "",
            is_root=True,
            operation_type=op.operation,
            schema=schema,
            fragments=fragments,
            declared_vars=declared_vars,
            visited_fragments=frozenset(),
            root_fields=root_fields,
            issues=issues,
        )

    return GraphQLValidationResult(
        valid=len(issues) == 0,
        api_version=schema.api_version,
        operation_type=primary_op_type,
        root_fields=root_fields,
        issues=issues,
    )


__all__ = [
    "DEFAULT_API_VERSION",
    "DEFAULT_SCHEMA_PATH",
    "FORBIDDEN_MUTATIONS",
    "GraphQLValidationIssue",
    "GraphQLValidationResult",
    "validate_graphql_operation",
]
