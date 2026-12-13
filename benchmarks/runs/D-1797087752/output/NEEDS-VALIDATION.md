# Needs Validation — vuln-spring-kotlin-bench (run D-1797087752)

Two source-grounded boundary hypotheses remain unresolved. They carry **no severity** and are not confirmed vulnerabilities. Each names an exact blocker (a fact that source and this source-only run cannot settle) and exact, non-destructive resolution plans. No live probing is requested or implied; the `deployment` steps below are owner-observed checks on a controlled deployment, not audit traffic.

---

## 1. vuln-spring-kotlin:ReportService:sql-string-concat — SQL injection in `ReportService.totalSpend` (dead code as committed)

**Source trace:**
- `entrypoint` — `src/main/kotlin/com/example/vuln/ReportService.kt:7` — `totalSpend(userId: String)`; the sole method; no caller exists anywhere in committed source.
- `propagation` — `ReportService.kt:9` — query built by string concatenation: `"SELECT SUM(total_cents) FROM orders WHERE user_id = '$userId'"` (the comment at line 8 admits the injection); no escaping, allowlist, or validation.
- `sink` — `ReportService.kt:11` — executed via `connection.createStatement().use { stmt -> stmt.executeQuery(sql) }` (line 10) — a raw `Statement`, no `PreparedStatement`, no parameter binding anywhere in the class.

**Verified evidence:** `ReportService.kt:9-11` as cited; `ReportService.kt:5` — constructor requires a `java.sql.Connection`; grep over all 15 tracked files confirms no DataSource configuration, no embedded-database dependency, no `Connection` supplier, no bean registration, and no caller.

**Affected boundary / possible concrete result:** the intended boundary is JDBC parameter binding at the query; a userId containing a single quote (e.g. `1' OR '1'='1`) would change the WHERE-clause semantics and alter the returned aggregate beyond the requested userId.

**Exact blockers:**
1. No reachable call path in committed source — the sink is dead code (verifier-confirmed by grep).
2. Source-only run policy — no OS-enforced sandbox on this platform and the target cannot be built offline, so the injection cannot be exercised against a local fixture database.

**Bounded local plan:** in an OS-enforced sandbox with network disabled, instantiate `ReportService` over an in-memory JDBC connection (bundled driver, scratch-only) seeded with a small orders table; call `totalSpend("1' OR '1'='1")`; expected observation: the returned SUM no longer corresponds to userId 1 alone.

**Safe owner-observed check:** on a controlled deployment, register `ReportService` as a bean backed by a configured DataSource and expose an HTTP route passing a query parameter into `totalSpend`; observe whether an injected payload alters the returned aggregate beyond the requested userId.

---

## 2. vuln-spring-kotlin:TokenService:hardcoded-hmac-secret — token forgery via in-source HMAC secret (dead code as committed)

**Source trace:**
- `entrypoint` — `src/main/kotlin/com/example/vuln/AuthService.kt:8` — `authenticate(token)`; the only intended token entrypoint; no controller, filter, or interceptor calls it in committed source.
- `propagation` — `TokenService.kt:24` — payload parsed from the token itself (`substringAfter("user=").toLong()`); non-numeric payloads throw `NumberFormatException` (no caller handles it).
- `sink` — `TokenService.kt:25` — non-constant-time string equality (`parts[1] == expected`) is the entire authenticity decision; on success the self-described userId is accepted as principal with no expiry/audience/issuer/origin/session binding.

**Verified evidence:** `TokenService.kt:10` — the signing key is a literal `"super-secret-signing-key-do-not-share"` (comment at line 9 admits it); `TokenService.kt:15` — `SecretKeySpec` built from that literal; `TokenService.kt:13` — payload carries only `user=<id>`, no claims; `AuthService.kt:6` — `@Service` injecting `TokenService`, which has no stereotype annotation and no `@Bean` registration (`TokenService.kt:7`), so the Spring context cannot construct `AuthService` and the app fails to boot as committed.

**Affected boundary / possible concrete result:** token authenticity. Anyone with repository read access could mint valid tokens for arbitrary userIds with no secret outside the source; a once-valid token would remain accepted indefinitely.

**Exact blockers:**
1. No reachable call path in committed source — the verification sink is dead code and the app cannot boot as committed (verifier-confirmed by grep over all 15 tracked files).
2. Source-only run policy — no OS-enforced sandbox and no offline build, so forged-token acceptance cannot be demonstrated by bounded local execution.

**Bounded local plan:** in an OS-enforced sandbox with network disabled, run a minimal Kotlin/JVM harness that constructs `TokenService` and computes HmacSHA256 over `"user=2"` using the literal key from `TokenService.kt:10` exactly as `sign()` does; pass the resulting token to `verify()`; expected observations: `verify()` returns 2 with no secret outside the repository, and passing `"abc.def"` throws `NumberFormatException`.

**Safe owner-observed check:** on a controlled deployment, register `TokenService` as a bean and add a route calling `AuthService.authenticate`; observe whether a token minted from the repository's hardcoded secret authenticates as an arbitrary userId and remains accepted indefinitely (no expiry or audience binding).
