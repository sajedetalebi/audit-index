from tree_sitter import Language, Parser


def _parse(language: Language, source: bytes):
    parser = Parser(language)
    return parser.parse(source)


def test_grammars_parse_kotlin():
    import tree_sitter_kotlin

    tree = _parse(Language(tree_sitter_kotlin.language()), b"class Foo(val x: Int)")
    kinds = {node.type for node in tree.root_node.children}
    assert "class_declaration" in kinds


def test_grammars_parse_java():
    import tree_sitter_java

    tree = _parse(Language(tree_sitter_java.language()), b"class Foo {}")
    kinds = {node.type for node in tree.root_node.children}
    assert "class_declaration" in kinds
