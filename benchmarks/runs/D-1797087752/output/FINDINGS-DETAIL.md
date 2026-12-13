# Findings Detail — vuln-spring-kotlin-bench (run D-1797087752)

All records below are `confirmed` findings (severity high) from `findings.json`, verified independently in Phase 3 and re-verified in Phase 5. This run was source-only (see REPORT.md §1 for the execution policy); each reproduction is the target-native invocation traced in source, and `observed_result` states exactly what source determines.

---

## fetch-url-ssrf-unvalidated-outbound — high — SSRF with response reflection

**Trace (ordered):**
1. `entrypoint` — `src/main/kotlin/com/example/vuln/WebhookController.kt:15` — `WebhookController.fetch`: `GET /api/fetch` (mapping at line 14) accepts the `url` query parameter verbatim from an unauthenticated caller.
2. `propagation` — `WebhookController.kt:18` — `URI.create(url)` and `HttpRequest.newBuilder().uri(...)` forward the caller-chosen destination with no validation or allowlist.
3. `sink` — `WebhookController.kt:19` — `client.send(...)` performs the server-side GET; the response body is returned verbatim to the caller.

**Evidence:** comment at `WebhookController.kt:16` admits the flaw; `WebhookController.kt:17` (`HttpClient.newHttpClient()`) pins the only bounds to library defaults (http/https schemes, redirect NEVER).

**Dummy attacker / affected resource:** anonymous web client; affected resource is the server's network position — any HTTP endpoint reachable from the host (loopback, RFC1918, metadata endpoints).

**Native invocation:** `GET /api/fetch?url=http://127.0.0.1:8080/api/users/1` (or any internal URL).

**Observed result (source-determined):** the URL reaches `client.send` with zero validation and the body is reflected to the caller. Unobserved (deployment facts, not asserted): which internal targets exist.

**Conditions / containment:** host needs outbound HTTP; `java.net.http` limits schemes to http/https and does not follow redirects by default — no file:/gopher:/redirect chains, but direct loopback/private-network fetches are not prevented.

**Remediation:** allowlist scheme+host+port (reject loopback/private/link-local), constrain redirects and response size.
**Regression case:** a fetch to `http://127.0.0.1/...` must be rejected with 400.

---

## order-read-idor-no-owner-binding — high — unauthenticated IDOR on orders

**Trace (ordered):**
1. `entrypoint` — `src/main/kotlin/com/example/vuln/OrderController.kt:11` — `getOrder`: `GET /api/orders/{id}` (mapping at line 10), numeric id, no principal consulted.
2. `propagation` — `OrderRepository.kt:5` — bare `CrudRepository<Order, Long>`; `findById` by id alone; no owner-scoped finder exists.
3. `propagation` — `Order.kt:9` — the `userId` ownership field is referenced by no query or check anywhere in source.
4. `sink` — `OrderController.kt:13` — the full `Order` (id, userId, item, totalCents) is returned; `orElseThrow()` for unknown ids.

**Evidence:** `OrderController.kt:12` comment admits the missing ownership check; `pom.xml:18-31` declares no spring-security dependency.

**Dummy attacker / affected resource:** anonymous web client; affected resource: every `Order` row (items, amounts, owner ids).

**Native invocation:** `GET /api/orders/1`, `GET /api/orders/2`, … (sequential numeric ids).

**Observed result (source-determined):** unauthenticated, ownership-blind full-entity read of any order; no preventing layer anywhere in source. Unobserved: live HTTP responses, DB contents, boot behavior.

**Conditions / containment:** requires ≥1 row with the requested id. The committed app cannot boot as-is (no datasource; bean wiring defect), so any deployment must first supply those fixes — none of which adds a control on this path.

**Remediation:** authenticate; query via `findByIdAndUserId(id, currentUserId)`; 404 for foreign ids.
**Regression case:** principal A requesting principal B's order id must receive 404.

---

## profile-write-mass-assignment-entity-binding — high — mass assignment / upsert by client id

**Trace (ordered):**
1. `entrypoint` — `src/main/kotlin/com/example/vuln/ProfileController.kt:11` — `updateProfile`: `POST /api/profile` (mapping at line 10) binds the JSON body directly to the persistent `User` entity — id, name, email, role, passwordHash all client-writable, no authentication.
2. `propagation` — `ProfileController.kt:13` — `users.save(update)` receives the client-controlled entity unchanged.
3. `propagation` — `UserRepository.kt:5` — `CrudRepository.save` upserts by entity id (update on match, insert otherwise).
4. `sink` — `ProfileController.kt:13` — the client-controlled record, including role and passwordHash, is persisted and returned.

**Evidence:** `ProfileController.kt:12` comment admits the flaw; `User.kt:11-12` are plain writable entity fields; no DTO/whitelist/filter exists anywhere.

**Dummy attacker / affected resource:** anonymous web client sending a crafted body; affected resource: the entire `User` table (integrity).

**Native invocation:** `POST /api/profile {"id":1,"name":"attacker","email":"a@example.test","role":"admin","passwordHash":"<attacker-known-hash>"}`.

**Observed result (source-determined):** any caller can rewrite any existing account's fields or insert arbitrary rows. Demonstrated impact is stored-credential corruption and account-data integrity loss — not live privilege gain, because nothing in source reads `role` or verifies `passwordHash`. Unobserved: live HTTP responses, DB contents.

**Conditions / containment:** overwrite requires a matching existing id; new ids insert rows. The committed app cannot boot as-is (deployment must supply datasource and bean fixes; none adds a control here).

**Remediation:** bind a DTO with only client-writable fields; derive identity from the authenticated principal; keep id/role/passwordHash server-controlled.
**Regression case:** a body containing `"role":"admin"` must not change the stored role.

---

## user-read-idor-no-owner-binding — high — unauthenticated IDOR on users

**Trace (ordered):**
1. `entrypoint` — `src/main/kotlin/com/example/vuln/UserController.kt:11` — `getUser`: `GET /api/users/{id}` (mapping at line 10), numeric id, no principal.
2. `propagation` — `UserRepository.kt:5` — bare `CrudRepository<User, Long>`; no account-scoped finder.
3. `sink` — `UserController.kt:11` — the full `User` entity (name, email, role, passwordHash) is returned; unknown ids yield null → empty 200 under Spring defaults.

**Evidence:** `UserController.kt:11` performs `findById(id).orElse(null)` with no principal; `pom.xml:18-31` has no spring-security; `User.kt:8` — records keyed by plain numeric `@Id`.

**Dummy attacker / affected resource:** anonymous web client; affected resource: every `User` record.

**Native invocation:** `GET /api/users/1`, `GET /api/users/<any-numeric-id>`.

**Observed result (source-determined):** account-scope-blind full-entity read of any user; no preventing layer anywhere in source. Unobserved: live HTTP responses, DB contents.

**Conditions / containment:** requires ≥1 row with the requested id; committed app cannot boot as-is (deployment must supply fixes; none adds a control here).

**Remediation:** restrict reads to the authenticated caller's own id (404 otherwise) or an explicitly authorized admin view.
**Regression case:** principal A requesting `/api/users/<B-id>` must receive 404.

---

## user-read-passwordhash-disclosure — high — credential verifier and role in responses

**Trace (ordered):**
1. `entrypoint` — `src/main/kotlin/com/example/vuln/UserController.kt:11` — `getUser`: resolves any id with no authentication; the return type is the `User` entity itself.
2. `propagation` — `UserRepository.kt:5` — `findById` returns the full managed entity; no projection applied.
3. `sink` — `User.kt:12` — `passwordHash` (and `role` at `User.kt:11`) are serialized into the response because no DTO/@JsonIgnore/@JsonView/response wrapper exists anywhere in source.

**Evidence:** `UserController.kt:11` (entity as return value); `User.kt:11-12` (plain properties, no exclusion annotations); `application.yml:1-5` (name + port only; no TLS, so plaintext transport unless a proxy terminates TLS).

**Dummy attacker / affected resource:** anonymous web client; affected resource: credential verifier material and role of every account.

**Native invocation:** `GET /api/users/1`.

**Observed result (source-determined):** starter-web Jackson serializes every entity property, including `passwordHash` and `role`, into the response. Unobserved (deployment data): actual stored hash values, exact response bytes, hash strength (affects cracking cost, not the disclosure).

**Conditions / containment:** non-empty stored hashes give full impact; the entity default for `passwordHash` is the empty string; TLS is deployment-dependent.

**Remediation:** return a `UserDto(id, name, email)`; never serialize the credential-bearing entity.
**Regression case:** the response JSON for any user read must not contain a `passwordHash` field.
