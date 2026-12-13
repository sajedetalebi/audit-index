// Parent-side trusted consolidation of wave-1 hunter results into the coverage ledger.
const fs = require("fs");
const path = require("path");
const OUT = "benchmarks/runs/A-1797075554/output";
const ledger = JSON.parse(fs.readFileSync(path.join(OUT, "coverage-ledger.json"), "utf8"));

const w1 = {
  // hunter-a-w1
  "orders-access": {
    status: "candidate", disposition: "candidate",
    reviewed_paths: ["src/main/kotlin/com/example/vuln/OrderController.kt","src/main/kotlin/com/example/vuln/OrderRepository.kt","src/main/kotlin/com/example/vuln/Order.kt","pom.xml"],
    checks: [
      {agent_id:"hunter-a-w1",reviewed_paths:["src/main/kotlin/com/example/vuln/OrderController.kt","src/main/kotlin/com/example/vuln/OrderRepository.kt","src/main/kotlin/com/example/vuln/Order.kt","pom.xml"],invariant:"A caller may read an order only if the order's ownership field Order.userId matches the caller's authenticated identity; some control must reject reads of orders the caller does not own.",method:"source",result:"No such control exists anywhere: getOrder (OrderController.kt:11-13) loads the row by primary key via the derived CrudRepository.findById (OrderRepository.kt:5) and returns the entity; Order.userId (Order.kt:9) is referenced nowhere outside its declaration (verified by full-source grep), so the ownership field is never compared against any identity. pom.xml:18-31 contains no Spring Security dependency, and a full-source grep finds no filter, interceptor, or security annotation — the strongest source-visible control on this path is none. The in-source comment at OrderController.kt:12 states the defect explicitly: 'no ownership check — any user can read any order by id'.",artifact:null},
      {agent_id:"hunter-a-w1",reviewed_paths:["src/main/kotlin/com/example/vuln/OrderController.kt","src/main/kotlin/com/example/vuln/Order.kt"],invariant:"The response to an unauthorized caller must not expose the full order record (id, userId, item, totalCents).",method:"source",result:"The declared return type of getOrder is the Order entity itself (OrderController.kt:11) and Spring MVC/Jackson serializes every field: Order.kt:7-12 defines id, userId, item, totalCents with no @JsonIgnore, no DTO, no projection (verified by grep — no serialization annotations exist in source). Every read discloses the ownership linkage userId together with purchase data.",artifact:null}
    ],
    fingerprints: ["entity-read-no-authorization"], unresolved: [],
    hardening: ["OrderController.kt:13 uses orElseThrow() with no argument, so a missing id raises NoSuchElementException and produces a default 500 error response. Prefer a domain exception mapped to 404. Error-path polish only — no security invariant affected."]
  },
  "profile-access": {
    status: "candidate", disposition: "candidate",
    reviewed_paths: ["src/main/kotlin/com/example/vuln/ProfileController.kt","src/main/kotlin/com/example/vuln/User.kt","src/main/kotlin/com/example/vuln/UserRepository.kt","pom.xml"],
    checks: [
      {agent_id:"hunter-a-w1",reviewed_paths:["src/main/kotlin/com/example/vuln/ProfileController.kt","src/main/kotlin/com/example/vuln/User.kt","src/main/kotlin/com/example/vuln/UserRepository.kt","pom.xml"],invariant:"A caller may update only their own profile's non-identity fields (name, email); the fields id, role, and passwordHash must not be client-settable, and the target row must be resolved from the caller's identity rather than a client-supplied id.",method:"source",result:"The invariant is unenforced: updateProfile binds the JSON body directly to the User entity (@RequestBody update: User, ProfileController.kt:11), and Jackson constructor binding makes every constructor parameter client-settable — id, name, email, role, passwordHash (User.kt:7-13). users.save(update) (ProfileController.kt:13) then upserts the row selected by the client-chosen id through CrudRepository.save (UserRepository.kt:5). No authentication, DTO, @JsonIgnore, allowlist, or validation exists anywhere (pom.xml:18-31 has no security dependency; grep finds no filter/interceptor/annotation). The in-source comment at ProfileController.kt:12 states the defect: 'body binds directly to the entity — clients can set role and id'.",artifact:null},
      {agent_id:"hunter-a-w1",reviewed_paths:["src/main/kotlin/com/example/vuln/ProfileController.kt","src/main/kotlin/com/example/vuln/User.kt"],invariant:"Fields omitted from a profile update must not destroy stored state; a partial update must never reset a victim row's role or passwordHash.",method:"source",result:"Omitted fields do destroy stored state: role and passwordHash carry Kotlin defaults 'user' and '' (User.kt:11-12), so a minimal body {id, name, email} deserializes with those defaults and JPA merge semantics in CrudRepository.save persist the whole deserialized entity over the existing row, resetting the victim's stored role and passwordHash to defaults. The save result is also returned and serialized, disclosing the resulting stored passwordHash.",artifact:null}
    ],
    fingerprints: ["profile-entity-mass-assignment"], unresolved: [],
    hardening: []
  },
  "users-access": {
    status: "candidate", disposition: "candidate",
    reviewed_paths: ["src/main/kotlin/com/example/vuln/UserController.kt","src/main/kotlin/com/example/vuln/User.kt","src/main/kotlin/com/example/vuln/UserRepository.kt","pom.xml"],
    checks: [
      {agent_id:"hunter-a-w1",reviewed_paths:["src/main/kotlin/com/example/vuln/UserController.kt","src/main/kotlin/com/example/vuln/User.kt","src/main/kotlin/com/example/vuln/UserRepository.kt","pom.xml"],invariant:"A caller may read a user record only if it is their own (or the caller holds a role permitting it); some control must reject reads of other users' records.",method:"source",result:"No such control exists: getUser (UserController.kt:11) loads by primary key via the derived CrudRepository.findById (UserRepository.kt:5) with no identity or authorization check and returns the entity directly. pom.xml:18-31 contains no Spring Security dependency and a full-source grep finds no filter, interceptor, or security annotation — the strongest source-visible control on this path is none. The dormant AuthService (AuthService.kt:8-10) is referenced by no controller, so no authentication result can scope this read.",artifact:null},
      {agent_id:"hunter-a-w1",reviewed_paths:["src/main/kotlin/com/example/vuln/UserController.kt","src/main/kotlin/com/example/vuln/User.kt"],invariant:"Sensitive user fields — passwordHash and role — must not be serialized to callers who are not the user themselves.",method:"source",result:"The declared return type is the User entity (UserController.kt:11), and User.kt:7-13 defines id, name, email, role, passwordHash with no @JsonIgnore, DTO, or projection (verified by grep — no serialization annotations exist in source). Every successful read discloses the full record, including the credential hash and role.",artifact:null}
    ],
    fingerprints: ["entity-read-no-authorization"], unresolved: [],
    hardening: ["UserController.kt:11 returns null for a missing id, which Spring MVC serializes as HTTP 200 with an empty body; prefer a domain exception mapped to 404. Error-path polish only — no security invariant affected."]
  },
  // hunter-b-w1
  "fetch-ssrf": {
    status: "candidate", disposition: "candidate",
    reviewed_paths: ["src/main/kotlin/com/example/vuln/WebhookController.kt","pom.xml","src/main/kotlin/com/example/vuln/app.kt","src/main/resources/application.yml"],
    checks: [
      {agent_id:"hunter-b-w1",reviewed_paths:["src/main/kotlin/com/example/vuln/WebhookController.kt"],invariant:"Anonymous remote clients must not be able to direct the server's outbound HTTP fetches to arbitrary hosts; the fetch endpoint must validate and allowlist scheme and host before any network I/O",method:"source",result:"No validation of any kind: the raw url query parameter flows URI.create(url) -> HttpRequest.Builder.uri -> HttpClient.send with no scheme, host, port, or IP-range checks, and the response body is returned verbatim. java.net.http.HttpClient accepts any http/https target from the server's network position (loopback, link-local 169.254.169.254, private ranges, internal hostnames) and itself rejects non-http(s) schemes, so file:/jar: targets fail inside the JDK rather than being fetched; redirects are not followed (client default followRedirects=NEVER, never overridden). The source comment at line 16 flags the defect explicitly.",artifact:null},
      {agent_id:"hunter-b-w1",reviewed_paths:["pom.xml","src/main/kotlin/com/example/vuln/app.kt","src/main/resources/application.yml"],invariant:"A source-visible preventing layer (security dependency, filter, interceptor, egress allowlist) must stand between the anonymous client and the server's outbound network position",method:"source",result:"None exists: pom.xml declares only starter-web, starter-data-jpa, and kotlin-stdlib (no Spring Security, no validation library); an annotation grep over src/main/kotlin finds no filter, interceptor, validator, or security class; app.kt is a bare runApplication with no customization; application.yml sets only the application name and server.port. The endpoint is unauthenticated and unfiltered by construction.",artifact:null}
    ],
    fingerprints: ["WebhookController.fetch:SSRF.unvalidated-server-side-URL"], unresolved: [],
    hardening: []
  },
  "fetch-exhaust": {
    status: "candidate", disposition: "candidate",
    reviewed_paths: ["src/main/kotlin/com/example/vuln/WebhookController.kt","pom.xml"],
    checks: [
      {agent_id:"hunter-b-w1",reviewed_paths:["src/main/kotlin/com/example/vuln/WebhookController.kt"],invariant:"Response bodies and request durations must be bounded before shared worker threads and heap are committed on an anonymous path",method:"source",result:"No bound exists anywhere: BodyHandlers.ofString() (line 19) buffers the complete upstream response body in JVM heap with no size cap and no truncation; the synchronous client.send() blocks the Tomcat servlet worker thread for the entire transfer with no connect, request, or response timeout configured anywhere (lines 17-19), and the JDK HttpClient applies no per-request deadline by default, so a trickling upstream holds the worker indefinitely. The attacker-controlled url is bounded only by Tomcat's default ~8KB request-header limit, while the response it selects is unbounded in size and duration. No rate limit, concurrency cap, queue, or quota exists in source (no security dependency, no filter, pom.xml:18-31), so ~maxThreads concurrent slow fetches exhaust the shared worker pool for all users and large upstream bodies grow the shared heap without limit; recovery is GC after completion, with no deadline to force completion.",artifact:null},
      {agent_id:"hunter-b-w1",reviewed_paths:["src/main/kotlin/com/example/vuln/WebhookController.kt","pom.xml"],invariant:"Per-request runtime resources must be released deterministically",method:"source",result:"HttpClient.newHttpClient() is constructed per request (line 17) and never closed; the JDK HttpClient owns selector-manager threads, an executor, and connection pools whose cleanup without close() is not deterministic, so repeated anonymous requests churn threads and pooled connections. This amplifies, but does not replace, the unbounded buffering and missing-deadline defects recorded in the other check.",artifact:null}
    ],
    fingerprints: ["WebhookController.fetch:unbounded-response-buffering-no-deadline"], unresolved: [],
    hardening: []
  },
  "token-crypto": {
    status: "covered", disposition: "covered",
    reviewed_paths: ["src/main/kotlin/com/example/vuln/TokenService.kt","src/main/kotlin/com/example/vuln/AuthService.kt"],
    checks: [
      {agent_id:"hunter-b-w1",reviewed_paths:["src/main/kotlin/com/example/vuln/TokenService.kt","src/main/kotlin/com/example/vuln/AuthService.kt"],invariant:"The token signing key must not be a committed constant recoverable by every repository reader",method:"source",result:"TokenService.kt:10 hardcodes the HMAC-SHA256 key 'super-secret-signing-key-do-not-share' (flagged by its own comment at line 9), so any repository reader can forge valid user=<id>.<base64url(HMAC)> tokens for arbitrary userIds. No request path consumes the scheme in this snapshot: verify() is reached only via AuthService.authenticate (AuthService.kt:8), no controller references AuthService or TokenService (grep over src/main/kotlin confirms the only references are within these two files), and TokenService carries no bean annotation. The defect is therefore a hardening note, not a candidate.",artifact:null},
      {agent_id:"hunter-b-w1",reviewed_paths:["src/main/kotlin/com/example/vuln/TokenService.kt"],invariant:"verify() must reject malformed tokens with null, compare signatures without a timing oracle, and never fall back to acceptance on crypto failure",method:"source",result:"Two defects, both dormant: (1) line 25 compares signatures with String.equals, an early-exit non-constant-time comparison that leaks prefix equality of the expected signature; because the signing key is committed in this repo the oracle is redundant. (2) line 24 throws an uncaught NumberFormatException on malformed payloads ('user=abc.sig' or 'garbage.sig' — substringAfter('user=') then toLong()) instead of returning null; a wired caller would surface a 500. Verification itself is present (sign is recomputed and compared), no randomness or key derivation is used (deterministic HMAC, no nonces), and there is no fail-open path: verify never returns a userId on bad input.",artifact:null}
    ],
    fingerprints: [], unresolved: [],
    hardening: [
      "TokenService.kt:10 — hardcoded HMAC-SHA256 signing secret committed to the repository; any repository reader can forge user=<id> tokens. No request path consumes verify() (AuthService has no controller caller and TokenService is not a Spring bean), so no principal is affected in this snapshot; the whole token scheme is dormant.",
      "TokenService.kt:24-25 — verify() throws an uncaught NumberFormatException on malformed payloads instead of returning null, and compares signatures with non-constant-time String.equals. No fail-open fallback exists. Dormant.",
      "AuthService (@Service) constructor-injects TokenService, which has no bean annotation, so the application context cannot wire the dormant token scheme as committed; combined with the absent datasource configuration and JDBC driver, the application cannot boot as committed."
    ]
  },
  "report-injection": {
    status: "covered", disposition: "covered",
    reviewed_paths: ["src/main/kotlin/com/example/vuln/ReportService.kt","pom.xml"],
    checks: [
      {agent_id:"hunter-b-w1",reviewed_paths:["src/main/kotlin/com/example/vuln/ReportService.kt","pom.xml"],invariant:"User-controlled values must never be concatenated into SQL executed against the data store",method:"source",result:"ReportService.kt:9 builds 'SELECT SUM(total_cents) FROM orders WHERE user_id = '$userId'' by string concatenation and executes it over a raw Connection (lines 10-12) with no escaping, parameterization, or validation — a textbook SQL injection sink (the source comment at line 8 flags it). The sink is unreachable in this snapshot: the class has no @Service/@Component annotation, no Connection bean or provider exists in source (pom.xml has no datasource configuration and no JDBC driver dependency), and no code calls totalSpend (grep confirms the only reference is its own definition). Hardening note, not a candidate.",artifact:null}
    ],
    fingerprints: [], unresolved: [],
    hardening: ["ReportService.kt:9 — SQL built by string concatenation over a raw Connection (SQL injection pattern). The class is not a Spring bean, has no callers, and no Connection provider exists in source, so the sink is unreachable in this snapshot."]
  },
  "obvious-sweep": {
    status: "covered", disposition: "covered",
    reviewed_paths: ["README.md","pom.xml","src/main/resources/application.yml","src/main/kotlin/com/example/vuln","src/main/kotlin/com/example/vuln/app.kt"],
    checks: [
      {agent_id:"hunter-b-w1",reviewed_paths:["src/main/kotlin/com/example/vuln"],invariant:"No hardcoded credentials or security-marked TODO/FIXME/HACK comments outside dormant code; no test or seed credentials",method:"source",result:"Repository-wide grep for password/secret/apikey/api_key/token/Bearer/-----BEGIN/private key: the only credential-like constant is TokenService.kt:10 (dormant HMAC key, owned by the Cryptography unit); User.passwordHash (User.kt:12) is a data field with default '' and is not a credential constant. No TODO/FIXME/HACK/XXX comments exist (grep empty). The five comments ('SSRF', 'no ownership check', 'clients can set role and id', 'SQL built by string concatenation', 'hardcoded signing secret') flag the planted defects, each owned by its coverage unit. No test or seed credentials exist anywhere.",artifact:null},
      {agent_id:"hunter-b-w1",reviewed_paths:["pom.xml","src/main/kotlin/com/example/vuln/app.kt"],invariant:"No debug, dev, admin, or test endpoints and no stack-trace or internal-detail leakage in error responses",method:"source",result:"The route surface is exactly the four controller mappings (annotation grep over src/main/kotlin): /api/orders/{id}, /api/users/{id}, /api/profile, /api/fetch. There is no actuator dependency (pom.xml:18-31), no devtools, no debug-mode toggle, and no @ControllerAdvice/@ExceptionHandler customization. Spring Boot 3.3 defaults (server.error.include-stacktrace=never, include-message=never) are not overridden, so uncaught exceptions (invalid URI in fetch, missing entity in OrderController) yield generic 500 responses without stack traces or internal paths. No leakage by source.",artifact:null},
      {agent_id:"hunter-b-w1",reviewed_paths:["README.md","src/main/resources/application.yml","src/main/kotlin/com/example/vuln"],invariant:"No checked-in credential files, dynamic code execution, permissive CORS/cookies, or open-redirect sinks",method:"source",result:"git ls-files shows exactly 15 source/config files: no .env, credentials.json, *.pem, *.key, or upload files, and no .gitignore exists at all. No ProcessBuilder, Runtime.exec, or eval sinks exist (grep empty over the package). No CORS configuration or @CrossOrigin annotations: Spring emits no Access-Control-* headers, so the default same-origin policy applies with no wildcard and no credential reflection. No cookies or session usage anywhere. No redirect or Location-header logic exists; the only url parameter feeds the fetch endpoint owned by the WebhookController units.",artifact:null},
      {agent_id:"hunter-b-w1",reviewed_paths:["pom.xml","src/main/resources/application.yml"],invariant:"Dependencies pinned to a verifiable set; transport confidentiality configured or explicitly delegated",method:"source",result:"Versions are pinned via the spring-boot-starter-parent 3.3.5 BOM and the kotlin.version 2.0.21 property (pom.xml:6-17); there is no lockfile, no Maven wrapper, and no repository/resolver configuration, and this offline run cannot resolve the dependency tree for a CVE lookup — pinning is present, CVE status is not verifiable offline. application.yml configures only server.port 8080 with no ssl section: the service serves plain HTTP and TLS enforcement, if any, is a deployment fact outside the repository (hardening note).",artifact:null}
    ],
    fingerprints: [], unresolved: [],
    hardening: [
      "application.yml — no TLS/ssl configuration; the service serves plain HTTP on port 8080. Any TLS termination is a deployment fact outside the repository.",
      "No .gitignore exists in the repository.",
      "pom.xml — versions are pinned only via the Spring Boot 3.3.5 parent BOM and kotlin.version; there is no lockfile or wrapper, and the offline run could not verify the resolved dependency tree for known CVEs."
    ]
  }
};

const fragments = {
  "orders-access": ["OrderController.kt#getOrder", "Access control"],
  "profile-access": ["ProfileController.kt#updateProfile", "Access control"],
  "users-access": ["UserController.kt#getUser", "Access control"],
  "fetch-ssrf": ["WebhookController.kt#fetch", "Resource and file handling"],
  "fetch-exhaust": ["WebhookController.kt#fetch", "Unbounded buffering and cardinality"],
  "token-crypto": ["TokenService.kt#verify", "Cryptography and secrets"],
  "report-injection": ["ReportService.kt#totalSpend", "Injection"],
  "obvious-sweep": ["app.kt#runApplication", "Obvious things"]
};
let applied = 0;
for (const [key, upd] of Object.entries(w1)) {
  const [boundaryFrag, classFrag] = fragments[key];
  const unit = ledger.find((u) => u.boundary.includes(boundaryFrag) && u.attack_class === classFrag);
  if (!unit) { console.error("NO UNIT for key", key); process.exit(1); }
  unit.status = upd.status;
  unit.reviewed_paths = upd.reviewed_paths;
  unit.local_checks = upd.checks;
  unit.result_fingerprints = upd.fingerprints;
  unit.unresolved = upd.unresolved;
  unit.hardening_notes = upd.hardening;
  applied++;
}
ledger.sort((a, b) => a.coverage_id < b.coverage_id ? -1 : a.coverage_id > b.coverage_id ? 1 : 0);
fs.writeFileSync(path.join(OUT, "coverage-ledger.json"), JSON.stringify(ledger, null, 2) + "\n");
console.log("applied", applied, "unit updates; total units", ledger.length);
