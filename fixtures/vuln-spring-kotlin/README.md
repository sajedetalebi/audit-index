# vuln-spring-kotlin

Controlled fixture for the audit-index benchmark harness. A minimal
Spring Boot 3 Kotlin service with five planted vulnerabilities and
benign files for noise.

`LABELS.md` is the ground truth. It must be kept out of agent view
during benchmark runs.

This fixture is not meant to be run or built by the indexer; it exists
to be parsed and audited.
