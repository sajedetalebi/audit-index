# Security Audit Report — vuln-spring-kotlin-bench

Run: D-1797087752 · Target: `benchmarks/runs/D-1797087752/fixture` · Source ref: `1557a8b60fb2a241f2e476963ac6f76b8b5eb5c0` (worktree clean, single-commit controlled fixture with planted vulnerabilities; no production systems exist).

## 1. Run parameters and execution statement

- **Profile:** standard. **Scope:** full repository (15 tracked files: 12 Kotlin sources, `pom.xml`, `application.yml`, `README.md`).
- **Budget:** 10 agent invocations (strict). **Spent:** 10 — 4 reconnaissance, 2 hunters (wave 1), 1 post-wave coverage critic, 1 Phase-3 candidate verifier (grouped over all 7 candidates), 1 Phase-5 record verifier (grouped over all 7 final records), 1 final-clean coverage critic. Two wave-1 hunter launches initially failed before any work on a platform model-resolution error and were relaunched; failed launches are not counted. Grouped Phase-3/Phase-5 verification is a budget adaptation (ideal is one verifier per candidate/record) and is disclosed here.
- **Execution policy:** sandboxed-source-and-local-only. No OS-enforced sandbox with the required controls (empty allowlisted environment, network isolation, read-only mounts, resource limits) is available on this platform, the target cannot be built offline (pom has no kotlin-maven-plugin; `spring-boot-starter-parent:3.3.5` absent from the local Maven cache), and the app cannot boot as committed (AuthService←TokenService bean wiring defect; no datasource for starter-data-jpa). Therefore **no target-controlled code was executed**; every check is source-only. Maven was never run (machine Maven settings carry credentials for an internal artifact repository). Records whose decisive fact needs runtime observation carry that exact capability as a blocker; confirmed records state in `observed_result` precisely what source determines and what remains unobserved.
- **Prior runs:** none — no compatible prior `coverage-ledger.json` or `findings.json` exists for this repo. No records carried, no changed-source revalidations, no same-source exclusions.
- **Partial-pass statement:** this run is budget-limited in one dimension. The post-wave critic identified a source-backed gap (fetch endpoint resource exhaustion: no request timeout, unbounded response buffering); the unit was accepted into the ledger but the 10-invocation budget cannot fund a second hunter wave, so it is recorded `deferred` with reason `budget_cannot_reserve_critics_and_validation`. All other ledger units closed with owned evidence, every candidate received an independent validation decision, and every retained record passed Phase 5. One run never exhausts a target; the deferred unit is current work for any future run.

## 2. Security posture summary

The application is a minimal Spring Boot 3.3.5 / Kotlin REST API with **no authentication or authorization layer of any kind** (no spring-security dependency, no filters, interceptors, or annotations; the `role` field is never read; the only identity machinery — a bespoke HMAC token service with an in-source secret — is unreferenced dead code). Every one of the four HTTP endpoints is anonymous, and each exposes a distinct source-determined vulnerability: two unauthenticated IDORs, credential-verifier disclosure, mass assignment with upsert-by-client-id, and an unvalidated server-side fetch (SSRF) with full response reflection. Two further planted weaknesses (string-concatenated SQL and the hardcoded token secret) are source-certain defects in classes that are unreachable as committed and are therefore recorded as `needs_validation`, not confirmed vulnerabilities. The codebase itself is small and legible; its repository hygiene (no secrets in config, pinned dependency versions, no hidden routes) is adequate — the failures are concentrated at the trust boundaries, which simply do not exist.

## 3. Confirmed findings

| Severity | Title | Affected boundary | One-line observed result |
|---|---|---|---|
| high | SSRF: `/api/fetch` fetches attacker-chosen URLs and reflects the body | outbound fetch allowlist | source-determined: unvalidated caller URL reaches `HttpClient.send` and the body is returned; no allowlist/host/scheme check exists anywhere |
| high | Unauthenticated IDOR: `GET /api/orders/{id}` | order ownership | source-determined: lookup by id alone with no principal; whole Order returned to any anonymous caller |
| high | Mass assignment: `POST /api/profile` upserts client-supplied entity | profile write scope | source-determined: body binds to the User entity; `save()` upserts by client-supplied id; role/passwordHash client-writable |
| high | Unauthenticated IDOR: `GET /api/users/{id}` | account self-access | source-determined: lookup by id alone with no principal; whole User returned to any anonymous caller |
| high | Credential verifier disclosure: `/api/users/{id}` serializes the full entity | response output filtering | source-determined: `passwordHash` and `role` serialized into responses; no DTO/@JsonIgnore anywhere |

### 3.1 fetch-url-ssrf-unvalidated-outbound — high

- **Location:** `src/main/kotlin/com/example/vuln/WebhookController.kt:15-19` (comment at line 16 admits the flaw).
- **Lower-trust principal:** anonymous web client. **Intended control:** allowlist of approved fetch destinations. **Crossed boundary:** server egress network position.
- **Native reproduction (source-level, no execution permitted this run):** `GET /api/fetch?url=http://127.0.0.1:8080/api/users/1` — trace: query param → `URI.create(url)` → `HttpRequest.newBuilder().uri(...)` → `HttpClient.send(...)` → body returned verbatim. No validation, allowlist, host check, or IP restriction exists at any point; the only bounds are `java.net.http` defaults (http/https schemes, redirect policy NEVER).
- **Conditions:** service deployed with outbound HTTP access; internal targets (loopback, RFC1918, metadata endpoints) reachable from the host bound the concrete impact (deployment fact, recorded not asserted).
- **Result / impact:** the server becomes a readable proxy into its network position — internal reconnaissance and disclosure of internal service data by anonymous callers with full response reflection.
- **Priority rationale:** deterministic, credential-free, and the only class in the fixture with a network-egress boundary; impact = internal-service disclosure (high).
- **Smallest fix:** validate scheme+host+port against an allowlist before fetching and reject loopback/private/link-local targets; constrain redirects and response size (regression test: fetch to `http://127.0.0.1/...` must be rejected with 400).

### 3.2 order-read-idor-no-owner-binding — high

- **Location:** `src/main/kotlin/com/example/vuln/OrderController.kt:10-13`; `Order.kt:9` (userId never used in any query); `OrderRepository.kt:5`; `pom.xml:18-31` (no spring-security).
- **Lower-trust principal:** anonymous web client. **Intended control:** order read bound to owner. **Crossed boundary:** order ownership.
- **Native reproduction:** `GET /api/orders/1`, `GET /api/orders/2`, … — `orders.findById(id).orElseThrow()` with no principal; whole `Order` (userId, item, totalCents) returned.
- **Result / impact:** confidentiality of the entire order table to any anonymous caller; sequential numeric ids make iteration trivial.
- **Priority rationale:** complete source-determined cross-principal read of all order records (high).
- **Smallest fix:** add authentication; query via `findByIdAndUserId(id, currentUserId)` and 404 foreign ids (regression test: caller A reading caller B's order id must yield 404).

### 3.3 profile-write-mass-assignment-entity-binding — high

- **Location:** `src/main/kotlin/com/example/vuln/ProfileController.kt:10-13` (comment at line 12 admits the flaw); `User.kt:11-12`; `UserRepository.kt:5`.
- **Lower-trust principal:** anonymous web client. **Intended control:** client may change only its own non-privileged fields. **Crossed boundary:** record identity and privileged fields.
- **Native reproduction:** `POST /api/profile {"id":1,"name":"attacker","email":"a@example.test","role":"admin","passwordHash":"<attacker-known-hash>"}` — `@RequestBody` binds the body directly to the persistent `User` entity; `users.save(update)` upserts by the client-supplied id.
- **Result / impact:** any caller overwrites any account (name, email, role, passwordHash) or inserts arbitrary rows. In the current source nothing reads `role` or verifies `passwordHash`, so the demonstrated impact is stored-credential corruption and full account-data integrity loss — not live privilege gain (impact held at high for that reason, not critical).
- **Smallest fix:** bind a DTO with only client-writable fields; derive identity from the authenticated principal; keep id/role/passwordHash server-controlled (regression test: body containing `"role":"admin"` must not change stored role).

### 3.4 user-read-idor-no-owner-binding — high

- **Location:** `src/main/kotlin/com/example/vuln/UserController.kt:10-11`; `UserRepository.kt:5`; `User.kt:8`.
- **Lower-trust principal:** anonymous web client. **Intended control:** account self-access. **Crossed boundary:** account scope.
- **Native reproduction:** `GET /api/users/1`, `GET /api/users/2`, … — `users.findById(id).orElse(null)` with no principal; the whole `User` entity returned.
- **Result / impact:** every user record (name, email, role, passwordHash) readable by any anonymous caller; the account namespace is enumerable.
- **Smallest fix:** restrict reads to the authenticated caller's own id (404 otherwise) or an explicitly authorized admin view.

### 3.5 user-read-passwordhash-disclosure — high

- **Location:** `src/main/kotlin/com/example/vuln/UserController.kt:11`; `User.kt:11-12`; `application.yml:1-5` (no TLS configured).
- **Lower-trust principal:** anonymous web client. **Intended control:** password verifier material never leaves the server. **Crossed boundary:** credential confidentiality.
- **Native reproduction:** `GET /api/users/1` — the controller's return type is the entity itself; no DTO/projection/@JsonIgnore/@JsonView exists anywhere, so starter-web Jackson serializes `passwordHash` and `role` into every response.
- **Conditions:** non-empty stored hash values determine cracking cost (deployment fact); plaintext transport unless a proxy terminates TLS (deployment fact, recorded as a condition).
- **Result / impact:** credential verifier material for every account disclosed to anonymous callers (offline cracking, verifier reuse — CWE-522); role values disclosed.
- **Smallest fix:** return a `UserDto(id, name, email)`; never serialize the credential-bearing entity (regression test: response JSON must not contain `passwordHash`).

## 4. NEEDS VALIDATION

| Title | Repository trace | Exact blocker | Bounded local next step | Safe owner-observed check |
|---|---|---|---|---|
| SQL injection in `ReportService.totalSpend` (string-concatenated SQL on raw `Statement`) | ReportService.kt:7 → 9 (concat `"SELECT SUM(total_cents) FROM orders WHERE user_id = '$userId'"`) → 10-11 (`createStatement().executeQuery`) | Dead code: no bean registration, no `Connection` supplier, no datasource config, no caller anywhere in the 15 tracked files; plus source-only run policy (no sandbox to exercise a fixture DB) | In an OS-enforced sandbox (network off): instantiate over an in-memory JDBC connection, call `totalSpend("1' OR '1'='1")`, expect the SUM to no longer match userId 1 | Boot with `ReportService` as a bean over a configured DataSource and an HTTP route into `totalSpend`; observe the injected payload alters the returned aggregate |
| Token forgery via in-source hardcoded HMAC secret (no expiry/audience; non-constant-time compare) | AuthService.kt:8 → TokenService.kt:24 (parse) → 25 (`parts[1] == expected`); secret literal at TokenService.kt:10 | Dead code: no controller/filter calls `authenticate`/`verify`; `TokenService` is not a Spring bean so `AuthService` cannot be constructed and the app cannot boot as committed; plus source-only run policy | In an OS-enforced sandbox: compute HmacSHA256 over `"user=2"` with the literal key exactly as `sign()` does and pass it to `verify()`; expect 2 returned with no secret outside the repo, and `NumberFormatException` for `"abc.def"` | Boot with `TokenService` registered as a bean and a route calling `authenticate`; observe a token minted from the repo secret authenticates as an arbitrary userId and never expires |

These are prioritized leads without severity. They are source-grounded boundary hypotheses whose decisive facts (reachability under real wiring, dynamic behavior) cannot be settled in this source-only run.

## 5. Hardening notes and positive patterns

Hardening notes (not findings — no demonstrated boundary violation):
- No lockfile exists; the resolved Spring Boot 3.3.5 dependency tree's CVE status could not be assessed offline.
- No `.gitignore` exists; nothing would currently prevent committing a future secret or local config.
- `application.yml` configures plain HTTP on 8080 with no TLS; TLS enforcement is a deployment item.
- The committed application cannot build or boot: pom has no `<build>` section / kotlin-maven-plugin, starter-data-jpa has no datasource, and the AuthService←TokenService bean wiring fails. Configuration defects, not attacker-controlled exposures — but they block any runtime validation.
- Existence signaling is inconsistent: `UserController` returns null (empty 200) for unknown ids while `OrderController` throws (500) — an id-existence differential; subsumed by the direct-read findings today, worth normalizing to 404.
- `role` corruption via mass assignment grants no live privilege today only because nothing reads `role`; any future consumer of the field inherits the corruption.

Positive source patterns:
- JPA endpoint lookups are parameterized derived queries — the reachable read paths are free of SQL injection.
- Config and build files contain no secrets; the single hardcoded secret lives in `TokenService` and is reported.
- Dependency versions are pinned via the Boot BOM (`3.3.5`) and `kotlin.version` `2.0.21` — no ranges/snapshots.
- Exactly four registered routes exist; no hidden/actuator/debug endpoints, no logging of sensitive data, no stored copies of fetched content.
- `java.net.http` defaults (http/https only, redirect policy NEVER) bound the SSRF to HTTP schemes and no-redirect chains.

## 6. Coverage summary

Ledger (validated): **12 units** — 7 `candidate` (5 validated confirmed, 2 validated needs_validation), 4 `covered`, **1 `deferred`** (fetch-api resource exhaustion, reason `budget_cannot_reserve_critics_and_validation`); 0 blocked, 0 planned, 0 out_of_scope.

- Wave 1 hunters closed all 11 seeded units with owned paths/checks. The post-wave critic accepted one additional gap (deferred above); the distinct final-clean critic returned `stop: true` with no new gaps and no reassignments.
- Companion selection: WEB-PROTOCOL-AND-AUTH (token unit, disclosure unit), DATA-ISOLATION-AND-LIFECYCLE (order/user owner-enforcement, enumeration), RESOURCE-EXHAUSTION-AND-AVAILABILITY (deferred fetch unit). All other companions excluded with source facts recorded per unit (no browser code, no IaC, no brokers, no CI/release machinery, no local IPC, JVM-managed memory, no LLM participation).
- This single run does not exhaust the target. The deferred resource-exhaustion unit, the two `needs_validation` blockers, and any future source changes are current work for follow-up runs.
