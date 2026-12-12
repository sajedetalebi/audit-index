from pathlib import Path

from audit_index.parsers import parse_file

DATA = Path(__file__).resolve().parent / "data" / "parsers"


def _symbols(lang):
    ext = "kt" if lang == "kotlin" else "java"
    source = (DATA / f"Sample.{ext}").read_bytes()
    return parse_file(source, lang).symbols


def _by_name(symbols, name):
    return next(s for s in symbols if s.name == name)


def test_kotlin_symbols():
    symbols = _symbols("kotlin")
    ctl = _by_name(symbols, "SampleController")
    assert ctl.kind == "class"
    assert ctl.fqn == "com.example.sample.SampleController"
    ep = _by_name(symbols, "sampleEndpoint")
    assert ep.fqn == "com.example.sample.SampleController.sampleEndpoint"
    assert ep.start_line <= ep.end_line
    helper = _by_name(symbols, "helper")
    assert helper.kind == "method"
    assert _by_name(symbols, "Payload").kind == "class"
    top = _by_name(symbols, "topLevel")
    assert top.kind == "function"
    assert top.fqn == "com.example.sample.topLevel"


def test_kotlin_entrypoint_and_sink_indicators():
    result = parse_file((DATA / "Sample.kt").read_bytes(), "kotlin")
    ep = _by_name(result.symbols, "sampleEndpoint")
    assert ep.kind == "entrypoint"
    controller_annotations = [
        i for i in result.indicators if i.kind == "controller_annotation"
    ]
    assert len(controller_annotations) == 1
    assert "@RestController" in controller_annotations[0].detail
    sinks = [i for i in result.indicators if i.kind == "dangerous_sink"]
    assert any("Runtime.getRuntime" in s.detail for s in sinks)


def test_java_symbols_and_enum():
    symbols = _symbols("java")
    svc = _by_name(symbols, "SampleService")
    assert svc.kind == "class"
    assert svc.fqn == "com.example.sample.SampleService"
    assert _by_name(symbols, "process").kind == "method"
    assert _by_name(symbols, "Status").kind == "enum"
    result = parse_file((DATA / "Sample.java").read_bytes(), "java")
    sinks = [i for i in result.indicators if i.kind == "dangerous_sink"]
    assert any("Statement.execute" in s.detail for s in sinks)


def test_parse_malformed_records_error():
    result = parse_file(
        b"package x\n\nclass Broken { fun oops( {", "kotlin"
    )
    assert result.errors, "malformed source must record parse errors"
    assert all(e.start_byte <= e.end_byte for e in result.errors)


def test_parse_empty_and_binary():
    for source in (b"", b"\xff\xfe\x00"):
        for lang in ("kotlin", "java"):
            result = parse_file(source, lang)
            assert result.symbols == []


def test_sink_pattern_no_threadpool_false_positive():
    result = parse_file(
        b"package x\n\nfun run(e: java.util.concurrent.ExecutorService) {\n"
        b"    executorService.execute(runnable)\n"
        b"    e.execute(runnable)\n"
        b"}\n",
        "kotlin",
    )
    sinks = [i for i in result.indicators if i.kind == "dangerous_sink"]
    assert not any(s.detail == "Statement.execute" for s in sinks)
