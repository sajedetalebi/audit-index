# Architecture — vuln-spring-kotlin-bench (run A-1797075554)

## 1. Product, principals, and protected resources

A benchmark fixture (README.md:3-8): a minimal Spring Boot 3 Kotlin e-commerce-shaped API over `User`/`Order` entities, explicitly "not meant to be run or built" and "exists to be parsed and audited", with planted vulnerabilities. The ground-truth file `LABELS.md` is stripped by the harness and must not be sought by agents. Exactly one principal class exists: **anonymous remote HTTP clients**. No users, roles, sessions, or authentication exist at runtime; `User.role` (User.kt:11) and `User.passwordHash` (User.kt:12) are data fields never consulted by any decision, and `Order.userId` (Order.kt:9) is an ownership field never enforced. Protected resources: user records (including `role`/`passwordHash`), order records, the server's outbound network position (WebhookController fetch), and the HMAC token scheme's integrity (TokenService).

## 2. Comparable-software baseline

Omitted — no documentation or dependency names a comparable product; the only source-grounded comparison is a generic Spring CRUD shape.

## 3. Tech stack, deployment paths, and offline limits

Kotlin 2.0.21 on the JVM; Spring Boot 3.3.5 via `spring-boot-starter-parent` (pom.xml:6-11) with `starter-web`, `starter-data-jpa`, and `kotlin-stdlib` only; **no Spring Security**. Maven build with no wrapper, no `<build>` section, and no `kotlin-maven-plugin` (pom.xml:1-32). `application.yml` sets only `server.port: 8080`; there is no datasource configuration and no JDBC driver dependency, so the app cannot boot as committed. No tests, no CI, no Dockerfile, no scripts, no `.gitignore`.

**Execution limits (verified):** offline build is infeasible — parent POM 3.3.5 and kotlin-maven-plugin are absent from the local `~/.m2`; network access and non-offline `mvn` are prohibited (settings.xml points at an internal artifact repository with stored credentials); standalone `kotlinc` is absent. macOS `sandbox-exec` honors only global `(deny network*)`/`(deny file-write*)` rules — per-path write rules are ineffective (prior-run empirical finding), and no per-process disk quota exists; no maintained scratch-promotion implementation exists. **Target-controlled execution is therefore blocked**: all checks this run are source-static (`method: "source"`, `artifact: null`), and runtime-decisive facts become `needs_validation` blockers.

## 4. Entry surfaces and important paths

- `GET /api/orders/{id}` (OrderController.kt:10-14): `findById` → full entity serialized; no ownership check (VULN comment at line 12).
- `GET /api/users/{id}` (UserController.kt:10-12): `findById` → full entity serialized, including `passwordHash` and `role`.
- `POST /api/profile` (ProfileController.kt:10-14): `@RequestBody` binds the `User` entity directly → `save()` upsert; client-settable `id`, `role`, `passwordHash` (mass assignment).
- `GET /api/fetch?url=` (WebhookController.kt:14-20): `URI.create(url)` → `HttpClient.send` → response body returned verbatim (open-proxy shape); no scheme/host validation, no timeout, no response-size cap, per-request `HttpClient`.
- Dormant: `TokenService.sign/verify` (TokenService.kt:12-26) — hardcoded HMAC-SHA256 secret, non-constant-time compare, uncaught `NumberFormatException` on malformed payload — called only by `AuthService` (AuthService.kt:8-10), which no controller references; `ReportService.totalSpend` (ReportService.kt:7-15) — string-concatenated SQL over a raw `Connection`, not a bean, zero callers, no `Connection` provider.
- CLI/env (app.kt:9-11): standard Spring property overrides only.

## 5. Trust boundaries and strongest source-visible controls

| Boundary | Strongest source-visible control |
|---|---|
| Network → controllers | None — no security dependency, filter, interceptor, or annotation anywhere; Spring MVC routing only |
| Server process → external hosts | None — fetch takes the raw URL |
| App code → data store | `CrudRepository` parameterization for controllers; raw concatenated SQL in dormant ReportService |
| Token scheme | HMAC-SHA256 over `user=<id>` with a committed secret; no consumer on any request path |

Deployment facts not source-visible (fronting proxy/auth, DB presence and driver, outbound egress reachability, ReportService wiring) are recorded as `needs_validation` blockers wherever decisive.

## 6. Repository-relative starting paths

`src/main/kotlin/com/example/vuln/` (all 12 .kt files — controllers, entities, repositories, services, `app.kt`), `pom.xml`, `src/main/resources/application.yml`, `README.md`.

## 7. Prior coverage

One **incompatible** prior run exists (`benchmarks/spike/output`): repo `vuln-spring-kotlin-spike`, source ref `1b93bff` (≠ current `599c8d0`), quick profile, ended incomplete (`validation_budget_exhausted`). No records carried, no root causes excluded, no ledgers merged; all units seed `prior_status: "none"`. Its platform facts (sandbox limits, offline-cache gaps) were verified and adopted here. One run never exhausts the target.

## 8. Companion selection

- **WEB-PROTOCOL-AND-AUTH.md — considered, no blocks selected.** No session or ambient credential (CSRF/session classes void), no custom HTTP parsing or caching layer (framing/cache classes void), no JWT/OAuth/SAML (the token scheme is a custom `user=<id>.<HMAC>`, not JWT), no API keys/mTLS, no account-recovery flows. Per-block exclusions recorded on the controller units.
- **RESOURCE-EXHAUSTION-AND-AVAILABILITY.md — selected** for `GET /api/fetch`: `Unbounded buffering and cardinality` plus `Core discipline`, `Universal moves`, `Validation rules` (no timeout, no response-size cap, per-request `HttpClient`).
- **SUPPLY-CHAIN-AND-RELEASE.md — considered, no blocks selected.** No CI, release, signing, plugin, or resolver configuration exists in the repository; dependency pinning/CVE status is handled under the ordinary `Obvious things` class.
- **Not considered (no matching source surface):** MEMORY-SAFETY-AND-BINARY (no native/unsafe code), AI-AND-LLM (no LLM/agent code), CLIENT-SIDE (no frontend), CLOUD-AND-DEPLOYMENT (no IaC/cloud config), PROTOCOLS-RPC-AND-MESSAGING (no RPC/messaging), DATA-ISOLATION-AND-LIFECYCLE (no multi-tenant store or lifecycle machinery), DESKTOP-MOBILE-AND-LOCAL-IPC (server-side only).
