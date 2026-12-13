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


def test_hardcoded_secret_indicator():
    result = parse_file(
        b"package x\n\nclass TokenService {\n"
        b"    private val secret = \"super-secret-key-123456\"\n"
        b"    val name = \"user\"\n"
        b"    val count = 3\n"
        b"}\n",
        "kotlin",
    )
    secrets = [
        i for i in result.indicators if i.kind == "hardcoded_secret"
    ]
    assert len(secrets) == 1
    assert secrets[0].detail == "hardcoded_secret"
    assert secrets[0].line == 4


def test_no_secret_false_positive_on_short_or_benign():
    result = parse_file(
        b'package x\n\nval greeting = "hello"\nval mode = "user"\n',
        "kotlin",
    )
    secrets = [
        i for i in result.indicators if i.kind == "hardcoded_secret"
    ]
    assert secrets == []


def test_kotlin_import_call_extend_relations():
    result = parse_file(
        b"package p\n\n"
        b"import com.example.vuln.Order\n"
        b"import com.example.vuln.OrderRepository\n"
        b"import java.util.List\n\n"
        b"class Ctl(private val repo: OrderRepository) : BaseService() {\n"
        b"    fun m(id: Long): Order = repo.findById(id)\n"
        b"}\n",
        "kotlin",
    )
    rels = {(r.kind, r.from_ref, r.to_ref) for r in result.relations}
    assert ("imports", None, "symbol:com.example.vuln.Order") in rels
    assert ("imports", None, "symbol:com.example.vuln.OrderRepository") in rels
    assert ("imports", None, "symbol:java.util.List") in rels
    assert ("calls", "symbol:p.Ctl.m", "symbol:findById") in rels
    assert ("extends", "symbol:p.Ctl", "symbol:BaseService") in rels


def test_kotlin_spring_relations():
    result = parse_file(
        b"package p\n\n"
        b"@RestController\n"
        b"class Ctl(private val repo: Repo) {\n"
        b'    @GetMapping("/api/x")\n'
        b'    fun m(): String = "x"\n'
        b"}\n\n"
        b'@Service("orders")\n'
        b"class Repo\n\n"
        b"@Configuration\n"
        b"class Conf {\n"
        b'    @Bean("tx")\n'
        b"    fun tx(): Tx = Tx()\n"
        b"}\n\n"
        b"class Props {\n"
        b'    @Value("${app.timeout}")\n'
        b"    lateinit var timeout: String\n"
        b"}\n",
        "kotlin",
    )
    rels = {(r.kind, r.from_ref, r.to_ref) for r in result.relations}
    assert ("declares_bean", "symbol:p.Ctl", "bean:ctl") in rels
    assert ("declares_bean", "symbol:p.Repo", "bean:orders") in rels
    assert ("declares_bean", "symbol:p.Conf", "bean:conf") in rels
    assert ("declares_bean", "symbol:p.Conf.tx", "bean:tx") in rels
    assert ("injects", "symbol:p.Ctl", "bean:repo") in rels
    assert ("routes", "symbol:p.Ctl.m", "route:GET /api/x") in rels
    assert ("uses_property", "symbol:p.Props", "property:app.timeout") in rels


def test_java_extends_implements_relations():
    result = parse_file(
        b"package p;\n\n"
        b"public class Ctl extends Base implements Runnable {\n"
        b"    public void run() {}\n"
        b"}\n",
        "java",
    )
    rels = {(r.kind, r.from_ref, r.to_ref) for r in result.relations}
    assert ("extends", "symbol:p.Ctl", "symbol:Base") in rels
    assert ("implements", "symbol:p.Ctl", "symbol:Runnable") in rels


def test_java_import_and_call_relations():
    result = parse_file(
        b"package p;\n\n"
        b"import p.Repo;\n\n"
        b"public class Ctl {\n"
        b"    public long m(long id) { return new Repo().find(id); }\n"
        b"}\n",
        "java",
    )
    rels = {(r.kind, r.from_ref, r.to_ref) for r in result.relations}
    assert ("imports", None, "symbol:p.Repo") in rels
    assert ("calls", "symbol:p.Ctl.m", "symbol:find") in rels
