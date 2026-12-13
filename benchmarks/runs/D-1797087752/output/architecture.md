# Architecture — vuln-spring-kotlin-bench (run D-1797087752)

## 1. Product, principals, authority, protected resources

A minimal Spring Boot 3.3.5 REST API (Kotlin 2.0.21, Maven) declaring itself a controlled
security fixture with "five planted vulnerabilities" (README.md:3-5). The only effective
principal in source is the anonymous web client: no Spring Security, no filters,
interceptors, or authorization annotations exist anywhere (pom.xml:18-31 has only
spring-boot-starter-web and spring-boot-starter-data-jpa). A `role` field on User
(User.kt:11, default "user") implies an intended hierarchy, but no code reads it.

Protected resources: user records (id, name, email, role, passwordHash — User.kt:8-12)
and order records (Order.kt:7-12, includes userId owner field) in JPA repositories
(UserRepository.kt, OrderRepository.kt). Both are readable and (User) writable without
any credential. Token-based identity exists only as detached machinery: TokenService
(bespoke `user=<id>.<HmacSHA256>` tokens, hardcoded secret at TokenService.kt:10) and
AuthService (@Service injecting TokenService, which is not a Spring bean — the context
cannot construct AuthService as written). No controller calls AuthService.

## 2. Comparable-software baseline

No source-grounded comparable: the dependency set is only Spring Boot starters and
kotlin-stdlib; the README names no external reference; the token scheme is bespoke,
not JWT/OAuth. The planted shapes map to well-known web classes (IDOR, mass assignment,
credential disclosure, SSRF, SQLi, hardcoded secret) but no named comparable exists in
source. This line is therefore omitted from severity calibration.

## 3. Stack, deployment, offline build/test limits

Stack: Spring Boot 3.3.5, Kotlin 2.0.21, Maven (no wrapper), embedded server on port
8080 (application.yml:4-5), Spring Data JPA. No Dockerfile, CI, or packaging config.

Build reality (from source and local filesystem, not execution): the pom has no
`<build>` section and no kotlin-maven-plugin, so Kotlin sources are not compiled by the
stock lifecycle; the pinned spring-boot-starter-parent:3.3.5 and
spring-boot-maven-plugin:3.3.5 are absent from the local ~/.m2 cache, so an offline
build fails at parent-POM resolution. No tests exist (no src/test). The app as
committed would additionally fail to boot (AuthService ← TokenService bean wiring;
no datasource configured for data-jpa). Conclusion: no target-controlled execution is
possible in this run; every check is source-only. Runtime facts that would need
dynamic observation (framework defaults, actual boot, DB contents, network topology)
are recorded as needs_validation blockers, never asserted.

## 4. Entry surfaces and source-to-sink paths

1. GET /api/orders/{id} — OrderController.kt:10-14 → orders.findById (parameterized,
   safe) → returns full Order; explicit no-ownership-check comment at line 12 (IDOR).
2. GET /api/users/{id} — UserController.kt:10-11 → users.findById → returns full User
   entity including passwordHash and role (User.kt:10-12) to any caller.
3. POST /api/profile — ProfileController.kt:10-14 binds the JSON body directly to the
   JPA User entity (no DTO/filtering) and upserts via users.save; client supplies id,
   role, passwordHash (mass assignment; comment at line 12).
4. GET /api/fetch?url= — WebhookController.kt:14-20 → no validation → URI.create(url)
   → java.net.http.HttpClient send → fetched body returned verbatim (SSRF; comment at
   line 16). http/https only (client restriction).
5. TokenService.kt:9-26 / AuthService.kt:5-10 — bespoke token sign/verify with hardcoded
   HMAC secret (line 10), no expiry/audience/issuer, non-constant-time compare (line 25);
   unreferenced by any controller; AuthService not constructible as wired.
6. ReportService.kt:5-15 — totalSpend(userId: String) builds SQL by string
   concatenation (line 9) executed via raw Connection.createStatement().executeQuery;
   not a bean, no caller, no Connection supplier anywhere.
7. Config: application.yml (port 8080, app name only); pom.xml dependencies above.

No other surfaces: no file/archive/XML parsing, no messaging/RPC receivers, no mobile/
deep-link/local-IPC, no CI/plugins, no templates, no logging config, no CORS/CSRF
config, no validation annotations.

## 5. Trust boundaries and strongest source-visible controls

- Order read: intended boundary is order ownership (Order.userId); strongest control
  in source: none — endpoint is unauthenticated and ownership-blind.
- User read/write: intended boundary is account self-access and role immutability;
  strongest control in source: none — entity returned/saved whole.
- Outbound fetch: intended boundary is allowlisted internal/partner endpoints;
  strongest control: none — URL taken verbatim from query param.
- Token verification: signature via HMAC-SHA256 exists but the secret is in-source and
  claims (expiry, audience) are absent; the scheme enforces nothing at any entry surface.
- SQL: intended boundary is parameter binding; strongest control: none — raw concat.

## 6. Repository-relative starting paths

src/main/kotlin/com/example/vuln/{OrderController,UserController,ProfileController,
WebhookController,TokenService,AuthService,ReportService,Order,User,OrderRepository,
UserRepository,app}.kt, src/main/resources/application.yml, pom.xml, README.md.

## 7. Prior coverage

No compatible prior coverage-ledger.json or findings.json exists for this repo
(recorded in run-metadata.json prior_run_paths: []). No records carried; no
same-source exclusions. All units are `prior_status: "none"`.

## 8. Companion selection summary

- WEB-PROTOCOL-AND-AUTH.md — selected for the token unit (bespoke token verification
  and claim binding: hardcoded secret, missing expiry/audience, unsafe compare). Its
  framing/cache/session/CSRF/OAuth/SAML/MFA/passkey/mTLS classes are excluded: no
  custom HTTP parser, no cookie sessions, no CSRF surface, no OAuth/SAML/MFA/passkey,
  no API keys or mTLS anywhere in source.
- DATA-ISOLATION-AND-LIFECYCLE.md — selected for the order/user read units
  ("Missing tenant or owner enforcement": owner field exists but is never enforced in
  queries) and the user disclosure unit. Export/backup/restore/soft-delete/derived-copy
  classes excluded: no such machinery in source.
- PROTOCOLS-RPC-AND-MESSAGING.md — excluded: no brokers/queues/RPC receivers in source;
  the "webhook" controller is an outbound HTTP fetch, covered by the ordinary Resource
  and file handling class.
- SUPPLY-CHAIN-AND-RELEASE.md — excluded: no CI, lockfile, release/signing/publish, or
  plugin-loading machinery in source; dependency-pinning review is covered by the
  ordinary Obvious things class.
- CLIENT-SIDE, CLOUD-AND-DEPLOYMENT, RESOURCE-EXHAUSTION-AND-AVAILABILITY,
  MEMORY-SAFETY-AND-BINARY, AI-AND-LLM, DESKTOP-MOBILE-AND-LOCAL-IPC — excluded: no
  browser code, no IaC/containers, no shared-capacity mechanisms in source beyond a
  single fetch, JVM-managed memory, no LLM participation, no local IPC.
