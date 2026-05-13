# IRI Standards Reviewer

A GitHub Actions bot that reviews OpenAPI 3.1 YAML files against IRI Digital First Standards. Triggered by a `/review <path/to/file.yaml>` comment on a PR or issue.

## How it works

1. A user comments `/review path/to/api.yaml` on a GitHub PR or issue
2. GitHub Actions runs `scripts/review.py`
3. The script fetches the YAML, sends it to Azure AI Foundry (Azure OpenAI) with line numbers prepended
4. The model returns a JSON array of findings (line numbers, severity, issue, rule, suggestion)
5. For PRs: posts a GitHub PR Review with inline comments (with `suggestion` blocks) on diff lines; falls back to review body for lines outside the diff
6. For issues: posts a plain markdown comment with a findings table

## Key files

- `scripts/review.py` — main logic (Azure AI call, diff parsing, GitHub API calls)
- `scripts/prompt.py` — system prompt and IRI rules (`FINDINGS_PROMPT`)
- `.github/workflows/iri-review.yml` — GitHub Actions workflow
- `requirements.txt` — `requests`, `python-dotenv`
- `.env.example` — template for local dev env vars

## Running locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # fill in your Azure values
python scripts/review.py --local --file path/to/api.yaml --output ./review-output
```

Local mode writes `review-output/<filename>-findings.md` and prints a severity summary. It does not touch GitHub.

## Environment variables

| Variable | Description |
|---|---|
| `AZURE_AI_ENDPOINT` | Base resource URL, e.g. `https://your-resource.cognitiveservices.azure.com` (no trailing slash) |
| `AZURE_AI_API_KEY` | API key from Azure AI Foundry |
| `AZURE_AI_DEPLOYMENT` | Deployment name, e.g. `gpt-4.1-mini` |
| `GITHUB_TOKEN` | Set automatically by the workflow (GitHub App token) |

The script builds the full chat completions URL internally:
`{AZURE_AI_ENDPOINT}/openai/deployments/{AZURE_AI_DEPLOYMENT}/chat/completions?api-version=2025-01-01-preview`

## GitHub App setup (for Actions mode)

The workflow uses a GitHub App for authentication (not the default `GITHUB_TOKEN`) so it can post PR reviews. Required secrets in repo Actions settings:

- `GITHUB_APP_ID`
- `GITHUB_APP_PRIVATE_KEY` (full `.pem` contents)
- `GITHUB_APP_INSTALLATION_ID`
- `AZURE_AI_ENDPOINT`
- `AZURE_AI_API_KEY`
- `AZURE_AI_DEPLOYMENT`

GitHub App permissions needed: Contents (read), Issues (read+write), Pull requests (read+write). Webhook can be disabled — GitHub Actions handles event triggering.

## Findings format

The model returns a JSON array. Each finding:
```json
{
  "line": 42,
  "end_line": 45,
  "severity": "critical",
  "issue": "Boolean field not prefixed with 'is' or 'has'",
  "rule": "FIELD NAMING: Boolean fields must be prefixed with 'is' or 'has'",
  "suggestion": "        isActive: true"
}
```

`suggestion` contains the exact replacement lines (preserving indentation) for GitHub's one-click apply feature. `null` if no clean line-level fix.

## IRI rules enforced

See `scripts/prompt.py` for the full rule set. Key areas:
- Field naming (boolean prefixes, plural arrays, no PII in URLs)
- Response body structure (no unnecessary envelope wrapping)
- Async POST pattern (202 + Location header, correct status enums)
- Conditional logic (allOf with if/then/else)
- OpenAPI 3.1 structure ($ref targets, required arrays, uuid format)
- Versioning (/v1/ in paths)
