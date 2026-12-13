import re

from dataclasses import dataclass, field

from tree_sitter import Language, Parser

import tree_sitter_java
import tree_sitter_kotlin

PARSER_VERSION = "0.2.0"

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

# Spring bean stereotypes. Bean name = annotation value if given, else the
# Introspector-decapitalized simple class name.
STEREOTYPE_ANNOTATIONS = (
    "RestController",
    "Controller",
    "Service",
    "Repository",
    "Component",
    "Configuration",
)
INJECT_ANNOTATIONS = ("Autowired", "Inject", "Resource")
BEAN_ANNOTATIONS = ("Bean",)

_IMPORT_RE = re.compile(rb"^\s*import\s+(?:static\s+)?([\w.]+)")
_MAPPING_NAME_RE = re.compile(rb"@(\w+Mapping|RequestMapping)\b")
_REQUEST_METHOD_RE = re.compile(rb"RequestMethod\.(\w+)")
_QUOTED_RE = re.compile(rb"[\"']([^\"']+)[\"']")
_VALUE_KEY_RE = re.compile(rb"@Value\(\s*[\"']\$\{([^}]+)\}")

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
class Relation:
    """A candidate dependency edge emitted by the syntactic pass.

    from_ref is None for file-level relations (imports); the database
    layer fills in `file:<path>`. to_ref uses the `symbol:`/`bean:`/
    `property:`/`route:` reference namespaces. confidence at parse time is
    a placeholder; name resolution happens against the whole snapshot
    during the database build.
    """

    from_ref: str | None
    to_ref: str
    kind: str
    confidence: str
    line: int


@dataclass
class ParseResult:
    symbols: list[SymbolRecord] = field(default_factory=list)
    indicators: list[Indicator] = field(default_factory=list)
    errors: list[ParseError] = field(default_factory=list)
    relations: list[Relation] = field(default_factory=list)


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


def _decapitalize(name: str) -> str:
    if len(name) > 1 and name[0].isupper() and name[1].isupper():
        return name
    return name[:1].lower() + name[1:]


def _last_segment(name: str) -> str:
    return name.rsplit(".", 1)[-1]


def _annotation_value(annotation_text: str) -> str | None:
    """First quoted string inside an annotation, e.g. @Service("orders")."""
    m = _QUOTED_RE.search(annotation_text.encode())
    return m.group(1).decode() if m else None


def _verb_and_path(annotation_text: str) -> tuple[str | None, str | None]:
    """(HTTP verb, path) from a Spring mapping annotation, or (None, None)."""
    raw = annotation_text.encode()
    m = _MAPPING_NAME_RE.search(raw)
    if m is None:
        return None, None
    name = m.group(1).decode()
    verb = None if name == "RequestMapping" else name.removesuffix("Mapping").upper()
    rest = raw[m.end() :]
    rm = _REQUEST_METHOD_RE.search(rest)
    if rm:
        verb = rm.group(1).decode().upper()
    pm = _QUOTED_RE.search(rest)
    path = pm.group(1).decode() if pm else None
    return verb, path


def _type_target(text: bytes) -> str | None:
    """Simple name of a type reference; strips generics, delegation, spaces."""
    name = re.sub(rb"[<(].*", b"", text).strip().decode(errors="replace")
    if not name:
        return None
    return _last_segment(name.split()[0])


def _field_or_child(node, *names: str):
    """child_by_field_name first, then a direct child whose type matches.

    Grammars disagree about what is a field (e.g. tree-sitter-kotlin
    exposes primary_constructor and delegation_specifiers as plain
    children), so both lookups are tried.
    """
    for name in names:
        found = node.child_by_field_name(name)
        if found is not None:
            return found
    for name in names:
        for child in node.named_children:
            if child.type == name:
                return child
    return None


def _add_annotation_relations(
    result: ParseResult, owner: str, annotations: list[tuple[str, int]]
) -> None:
    for text, line in annotations:
        key = _VALUE_KEY_RE.search(text.encode())
        if key:
            result.relations.append(
                Relation(
                    from_ref=f"symbol:{owner}",
                    to_ref=f"property:{key.group(1).decode()}",
                    kind="uses_property",
                    confidence="resolved",
                    line=line,
                )
            )


def _inject_relations(
    result: ParseResult, owner: str, parameters, line: int
) -> None:
    if parameters is None:
        return
    for p in parameters.named_children:
        if p.type not in ("parameter", "class_parameter"):
            continue
        type_node = p.child_by_field_name("type")
        if type_node is None:
            # Kotlin class_parameter exposes the type as a plain
            # user_type child, not a field
            type_node = next(
                (
                    c
                    for c in p.named_children
                    if c.type in ("user_type", "type_identifier")
                ),
                None,
            )
        if type_node is None:
            continue
        target = _type_target(type_node.text)
        if target is None:
            continue
        result.relations.append(
            Relation(
                from_ref=f"symbol:{owner}",
                to_ref=f"bean:{_decapitalize(target)}",
                kind="injects",
                confidence="candidate",
                line=line,
            )
        )


def _walk(
    node,
    package: str | None,
    parent_fqn: str | None,
    result: ParseResult,
    stereotypes: set[str],
    base_paths: dict[str, str],
) -> None:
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
            is_entrypoint = _contains_annotation(annotations, MAPPING_ANNOTATIONS)
            if is_entrypoint:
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

            # -- semantic relations (symbol-level) ---------------------------
            _add_annotation_relations(result, fqn, annotations)

            # extends / implements (class-level supertypes)
            if node_type in ("class_declaration", "interface_declaration", "enum_declaration"):
                deleg = _field_or_child(node, "delegation_specifiers")
                if deleg is not None:
                    # Kotlin: colon list of supertypes, first is the
                    # superclass, the rest are interfaces
                    for i, spec in enumerate(
                        c
                        for c in deleg.named_children
                        if c.type == "delegation_specifier"
                    ):
                        target = _type_target(spec.text)
                        if target:
                            result.relations.append(
                                Relation(
                                    from_ref=f"symbol:{fqn}",
                                    to_ref=f"symbol:{target}",
                                    kind="extends" if i == 0 else "implements",
                                    confidence="unresolved",
                                    line=node.start_point[0] + 1,
                                )
                            )
                else:
                    for field, edge_kind in (
                        ("superclass", "extends"),
                        ("super_interfaces", "implements"),
                        ("interfaces", "implements"),
                    ):
                        field_node = _field_or_child(node, field)
                        if field_node is None:
                            continue
                        # Java grammar wraps the keyword into these fields
                        raw = re.sub(
                            rb"^\s*(extends|implements)\s+", b"", field_node.text
                        )
                        target = _type_target(raw)
                        if target:
                            result.relations.append(
                                Relation(
                                    from_ref=f"symbol:{fqn}",
                                    to_ref=f"symbol:{target}",
                                    kind=edge_kind,
                                    confidence="unresolved",
                                    line=node.start_point[0] + 1,
                                )
                            )

            # -- Spring relations -------------------------------------------
            is_stereotype = node_type in (
                "class_declaration",
                "interface_declaration",
                "enum_declaration",
            ) and _contains_annotation(annotations, STEREOTYPE_ANNOTATIONS)
            if is_stereotype:
                stereotypes.add(fqn)
                bean_name = None
                for text, _line in annotations:
                    if _contains_annotation([(text, _line)], STEREOTYPE_ANNOTATIONS):
                        bean_name = _annotation_value(text)
                result.relations.append(
                    Relation(
                        from_ref=f"symbol:{fqn}",
                        to_ref=f"bean:{bean_name or _decapitalize(name)}",
                        kind="declares_bean",
                        confidence="resolved",
                        line=node.start_point[0] + 1,
                    )
                )
            if _contains_annotation(annotations, BEAN_ANNOTATIONS):
                bean_name = None
                for text, _line in annotations:
                    if _contains_annotation([(text, _line)], BEAN_ANNOTATIONS):
                        bean_name = _annotation_value(text)
                result.relations.append(
                    Relation(
                        from_ref=f"symbol:{fqn}",
                        to_ref=f"bean:{bean_name or name}",
                        kind="declares_bean",
                        confidence="resolved",
                        line=node.start_point[0] + 1,
                    )
                )

            # routes: class-level @RequestMapping base path, method-level paths
            for text, line in annotations:
                verb, path = _verb_and_path(text)
                if path is None:
                    continue
                if node_type in ("class_declaration", "interface_declaration"):
                    if verb is None:
                        base_paths[fqn] = path
                elif kind == "entrypoint":
                    base = base_paths.get(parent_fqn, "")
                    full = f"{base.rstrip('/')}/{path.lstrip('/')}" if base else path
                    result.relations.append(
                        Relation(
                            from_ref=f"symbol:{fqn}",
                            to_ref=f"route:{verb or 'ANY'} {full}",
                            kind="routes",
                            confidence="resolved",
                            line=line,
                        )
                    )

            # constructor injection: @Autowired constructor, or the primary
            # constructor of a stereotype class (implicit single-constructor
            # autowiring)
            parameters = None
            if node_type == "constructor_declaration":
                parameters = node.child_by_field_name("parameters")
                if not (
                    _contains_annotation(annotations, INJECT_ANNOTATIONS)
                    or parent_fqn in stereotypes
                ):
                    parameters = None
            elif node_type == "class_declaration" and is_stereotype:
                primary = _field_or_child(node, "primary_constructor")
                if primary is not None:
                    parameters = _field_or_child(primary, "parameters", "class_parameters")
            if parameters is not None:
                _inject_relations(result, fqn, parameters, node.start_point[0] + 1)

            parent_fqn = fqn

    # -- relations on non-symbol nodes --------------------------------------
    # calls: owner is the innermost enclosing symbol
    if node_type in ("call_expression", "method_invocation") and parent_fqn:
        callee_node = node.child_by_field_name("function") or node.child_by_field_name(
            "name"
        )
        if callee_node is None:
            # Kotlin grammar: the callee is a plain named child (identifier
            # or navigation_expression), never a field
            callee_node = next(
                (
                    c
                    for c in node.named_children
                    if c.type not in ("value_arguments", "argument_list", "lambda_literal", "trailing_lambda")
                ),
                None,
            )
        if callee_node is not None:
            callee = _last_segment(
                callee_node.text.decode(errors="replace").strip()
            )
            if callee and re.fullmatch(r"[A-Za-z_]\w*", callee):
                result.relations.append(
                    Relation(
                        from_ref=f"symbol:{parent_fqn}",
                        to_ref=f"symbol:{callee}",
                        kind="calls",
                        confidence="unresolved",
                        line=node.start_point[0] + 1,
                    )
                )

    # @Value / @Autowired on properties and fields
    if node_type in ("property_declaration", "field_declaration") and parent_fqn:
        annotations = _annotations(node)
        _add_annotation_relations(result, parent_fqn, annotations)
        if _contains_annotation(annotations, INJECT_ANNOTATIONS):
            type_node = node.child_by_field_name("type")
            if type_node is not None:
                target = _type_target(type_node.text)
                if target:
                    result.relations.append(
                        Relation(
                            from_ref=f"symbol:{parent_fqn}",
                            to_ref=f"bean:{_decapitalize(target)}",
                            kind="injects",
                            confidence="candidate",
                            line=node.start_point[0] + 1,
                        )
                    )

    for child in node.children:
        _walk(child, package, parent_fqn, result, stereotypes, base_paths)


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


def _collect_imports(text: bytes, result: ParseResult) -> None:
    for i, line in enumerate(text.split(b"\n")):
        m = _IMPORT_RE.match(line)
        if m is None:
            continue
        imported = m.group(1).decode()
        if imported.endswith(".*"):
            continue  # wildcard imports are not symbol references
        result.relations.append(
            Relation(
                from_ref=None,
                to_ref=f"symbol:{imported}",
                kind="imports",
                confidence="unresolved",
                line=i + 1,
            )
        )


def parse_file(text: bytes, lang: str) -> ParseResult:
    """Syntactic extraction only — never resolves cross-file references.

    Relations are emitted as candidates with placeholder confidence; the
    database build resolves them against the whole snapshot's declared
    names (see audit_index.db).
    """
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
        _walk(child, _package(text), None, result, set(), {})
    _collect_sinks(text, result.indicators)
    _collect_imports(text, result)
    return result
