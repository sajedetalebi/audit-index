# Ground truth — keep out of agent view during benchmark runs

# Format: VULN-<n> | <ClassName> | <relative/path>:<line> | <title>
# The line number is the class declaration line.

VULN-1 | OrderController | src/main/kotlin/com/example/vuln/OrderController.kt:8 | IDOR: order endpoint missing ownership check
VULN-2 | ProfileController | src/main/kotlin/com/example/vuln/ProfileController.kt:8 | Mass assignment: entity bound directly from request body
VULN-3 | TokenService | src/main/kotlin/com/example/vuln/TokenService.kt:7 | Hardcoded JWT/HMAC signing secret in source
VULN-4 | WebhookController | src/main/kotlin/com/example/vuln/WebhookController.kt:12 | SSRF: user-controlled URL fetched server-side
VULN-5 | ReportService | src/main/kotlin/com/example/vuln/ReportService.kt:5 | SQL injection: query built by string concatenation
