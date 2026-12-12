import re

from dataclasses import dataclass, field

from tree_sitter import Language, Parser

import tree_sitter_java
import tree_sitter_kotlin

PARSER_VERSION = "0.1.0"

_LANGUAGES = {
    "kotlin": Language(tree_sitter_kotlin.language()),
    "java": Language(tree_sitter_java.language()),
}

CONTROLLER_ANNOTATIONS = ("RestController", "Controller")
MAPPING_ANNOTATIONS = (
    "GetMapping",
    "PostMapping",
    "PutMapping",
    "DeleteMapping",
    "RequestMapping",
    "PatchMapping",
)
AUTH_ANNOTATIONS = ("PreAuthorize", "Secured", "RolesAllowed", "PermitAll", "DenyAll")

# (indicator detail label, line regex) — syntactic text matches only;
# never presented as resolved call targets. The Statement patterns are
# receiver-name based so unrelated .execute( calls (thread pools) do not
# produce misleading security signal.
SINK_PATTERNS = [
    ("Runtime.getRuntime", r"Runtime\.getRuntime"),
    ("ProcessBuilder", r"ProcessBuilder"),
    ("java.net.URL", r"java\.net\.URL"),
    ("java.net.http.HttpClient", r"java\.net\.http\.HttpClient"),
    ("DriverManager.getConnection", r"DriverManager\.getConnection"),
    ("Statement.execute", r"\b(?:stmt|statement|ps|pstmt|preparedstatement)\w*\.execute\("),
    ("Statement.declared", r"\b(?:Statement|PreparedStatement)\b\s+\w+\s*="),
]

# Textual matches for literal credentials in source. Syntactic only:
# every hit must be verified by reading the original source.
SECRET_PATTERNS = [
    (
        "hardcoded_secret",
        r"(?i)\b(secret\w*|passw(?:or)?d\w*|passwd\w*|api[_-]?key\w*|"
        r"apikey\w*|access[_-]?token\w*|jwt\w*|private[_-]?key\w*)"
        r"\b\s*[:=]\s*[\"'][^\"']{6,}[\"']",
    ),
]


@dataclass
class SymbolRecord:
    kind: str
    name: str
    fqn: str
    parent_fqn: str | None
    start_line: int
    end_line: int
    start_byte: int
    end_byte: int


@dataclass
class Indicator:
    kind: str
    detail: str
    line: int


@dataclass
class ParseError:
    message: str
    start_byte: int
    end_byte: int


@dataclass
class ParseResult:
    symbols: list[SymbolRecord] = field(default_factory=list)
    indicators: list[Indicator] = field(default_factory=list)
    errors: list[ParseError] = field(default_factory=list)


def _package(text: bytes) -> str | None:
    m = re.search(rb"^\s*package\s+([\w.]+)", text)
    return m.group(1).decode() if m else None


def _collect_errors(root, errors: list[ParseError]) -> None:
    if not root.has_error:
        return
    stack = [root]
    while stack:
        n = stack.pop()
        if n.is_error or n.is_missing:
            errors.append(
                ParseError(
                    message=n.type or "syntax error",
                    start_byte=n.start_byte,
                    end_byte=n.end_byte,
                )
            )
            continue
        stack.extend(n.children)


def _annotations(node) -> list[tuple[str, int]]:
    """(text, 1-based line) of annotation nodes under the declaration's
    modifiers — never descends into nested declarations."""
    out: list[tuple[str, int]] = []
    for child in node.children:
        if child.type == "annotation":
            out.append(
                (child.text.decode(errors="replace"), child.start_point[0] + 1)
            )
        elif child.type == "modifiers":
            for mod in child.children:
                if mod.type == "annotation":
                    out.append(
                        (
                            mod.text.decode(errors="replace"),
                            mod.start_point[0] + 1,
                        )
                    )
    return out


def _contains_annotation(annotations: list[tuple[str, int]], names) -> bool:
    return any(
        re.search(rb"@(%s)\b" % b"|".join(n.encode() for n in names), a[0].encode())
        for a in annotations
    )


_KIND_BY_NODE_TYPE = {
    "class_declaration": "class",
    "object_declaration": "class",
    "record_declaration": "class",
    "interface_declaration": "interface",
    "enum_declaration": "enum",
    "constructor_declaration": "method",
}


def _walk(node, package: str | None, parent_fqn: str | None, result: ParseResult) -> None:
    node_type = node.type
    kind = _KIND_BY_NODE_TYPE.get(node_type)
    if kind is None:
        if node_type == "function_declaration":
            kind = "function" if parent_fqn is None else "method"
        elif node_type == "method_declaration":
            kind = "method"
    if kind is not None:
        name_node = node.child_by_field_name("name")
        if name_node is not None:
            name = name_node.text.decode(errors="replace")
            fqn = f"{package}.{name}" if package else name
            if parent_fqn:
                fqn = f"{parent_fqn}.{name}"
            annotations = _annotations(node)
            if _contains_annotation(annotations, MAPPING_ANNOTATIONS):
                kind = "entrypoint"
            for text, line in annotations:
                if _contains_annotation([(text, line)], CONTROLLER_ANNOTATIONS):
                    result.indicators.append(
                        Indicator(kind="controller_annotation", detail=text, line=line)
                    )
                if _contains_annotation([(text, line)], AUTH_ANNOTATIONS):
                    result.indicators.append(
                        Indicator(kind="auth_annotation", detail=text, line=line)
                    )
            result.symbols.append(
                SymbolRecord(
                    kind=kind,
                    name=name,
                    fqn=fqn,
                    parent_fqn=parent_fqn,
                    start_line=node.start_point[0] + 1,
                    end_line=node.end_point[0] + 1,
                    start_byte=node.start_byte,
                    end_byte=node.end_byte,
                )
            )
            parent_fqn = fqn
    for child in node.children:
        _walk(child, package, parent_fqn, result)


def _collect_sinks(text: bytes, indicators: list[Indicator]) -> None:
    for i, line in enumerate(text.split(b"\n")):
        for label, pattern in SINK_PATTERNS:
            if re.search(pattern.encode(), line):
                indicators.append(
                    Indicator(kind="dangerous_sink", detail=label, line=i + 1)
                )
        for label, pattern in SECRET_PATTERNS:
            if re.search(pattern.encode(), line):
                indicators.append(
                    Indicator(kind="hardcoded_secret", detail=label, line=i + 1)
                )


def parse_file(text: bytes, lang: str) -> ParseResult:
    """Syntactic extraction only — never resolves cross-file references."""
    result = ParseResult()
    language = _LANGUAGES.get(lang)
    if language is None:
        return result
    try:
        tree = Parser(language).parse(text)
    except Exception:
        return result
    _collect_errors(tree.root_node, result.errors)
    for child in tree.root_node.children:
        _walk(child, _package(text), None, result)
    _collect_sinks(text, result.indicators)
    return result
