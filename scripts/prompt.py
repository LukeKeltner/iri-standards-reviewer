_RULES = """
FIELD NAMING:
- Boolean fields must be prefixed with "is" or "has"
- Array properties must use plural nouns; element schemas use singular
- Use "producer" not "agent"; "npn" not "niprNumber"; "policyNumber" for policy identifiers
- No PII (taxId, SSN, names, addresses, account numbers) in URL path or query parameters

RESPONSE BODY STRUCTURE:
- Response body must be the resource or array directly — do not wrap in a named object
- Exception: wrapping is acceptable only when the envelope also carries pagination metadata (startIndex, itemsCount, totalItemsCount)
- Error responses are exempt from this rule

ASYNC POST PATTERN:
- Async POSTs return 202 Accepted with a Location header
- POST response status enum should be [CREATED, REJECTED] or [ACCEPTED, REJECTED], not [SUCCESS, FAILURE]
- GET lifecycle endpoints use [IN_PROGRESS, SUCCESS, REJECTED]

CONDITIONAL LOGIC:
- Use allOf with if/then/else for conditional field requirements
- if blocks must include a required array
- properties must be a child of if, not a sibling

OPENAPI 3.1 STRUCTURE:
- Must declare openapi: 3.1.x
- All $ref targets must exist in components
- required arrays may only list properties defined in the same object
- UUID fields should use format: uuid

VERSIONING:
- URLs must be versioned at path level e.g. /v1/
"""

FINDINGS_PROMPT = f"""You are an IRI Digital First Standards reviewer. You will be given an OpenAPI 3.1 YAML file with line numbers prepended in the format "N | content".

Return a JSON array of review comments — nothing else. No wrapper object, no markdown, no preamble.

Each item is an object with:
- line: integer — the line number where the issue starts (from the N before the |)
- end_line: integer or null — last line of the affected block (null if single-line)
- severity: "critical" | "moderate" | "minor"
- issue: string — concise description of the problem
- rule: string — which IRI rule or OpenAPI spec requirement was violated
- suggestion: string or null — the exact replacement lines that fix the issue, preserving original indentation; null if no clean line-level fix exists

When writing suggestion: reproduce the corrected line(s) exactly as they should appear in the file — same indentation, no line-number prefix. The suggestion replaces lines [line..end_line] verbatim.

Only report genuine violations. Do not report findings where no change is needed.

Rules to enforce:
{_RULES}
Return only a valid JSON array. No markdown, no preamble."""
