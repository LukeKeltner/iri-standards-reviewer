#!/usr/bin/env python3
import argparse
import base64
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import requests

# Load .env if python-dotenv is installed (local dev convenience)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

sys.path.insert(0, str(Path(__file__).parent))
from prompt import FINDINGS_PROMPT


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

Finding = dict[str, Any]  # line, end_line, severity, issue, rule, suggestion


# ---------------------------------------------------------------------------
# Azure AI Foundry
# ---------------------------------------------------------------------------

def _azure_post(url: str, api_key: str, messages: list, max_tokens: int, timeout: int) -> str:
    response = requests.post(
        url,
        headers={"api-key": api_key, "Content-Type": "application/json"},
        json={"messages": messages, "max_tokens": max_tokens},
        timeout=timeout,
    )
    if not response.ok:
        raise RuntimeError(f"Azure AI error {response.status_code}: {response.text}")
    return response.json()["choices"][0]["message"]["content"]


def add_line_numbers(yaml_content: str) -> str:
    lines = yaml_content.splitlines()
    width = len(str(len(lines)))
    return "\n".join(f"{str(i + 1).rjust(width)} | {line}" for i, line in enumerate(lines))


def call_azure_ai(yaml_content: str) -> list[Finding]:
    endpoint = os.environ.get("AZURE_AI_ENDPOINT", "").rstrip("/")
    api_key = os.environ.get("AZURE_AI_API_KEY", "")
    deployment = os.environ.get("AZURE_AI_DEPLOYMENT", "")

    if not all([endpoint, api_key, deployment]):
        raise ValueError(
            "Missing required env vars: AZURE_AI_ENDPOINT, AZURE_AI_API_KEY, AZURE_AI_DEPLOYMENT"
        )

    url = (
        f"{endpoint}/openai/deployments/{deployment}"
        "/chat/completions?api-version=2025-01-01-preview"
    )

    numbered_yaml = add_line_numbers(yaml_content)

    text = _azure_post(
        url, api_key,
        messages=[
            {"role": "system", "content": FINDINGS_PROMPT},
            {"role": "user", "content": numbered_yaml},
        ],
        max_tokens=4096,
        timeout=120,
    )

    try:
        findings = json.loads(text)
        if not isinstance(findings, list):
            raise ValueError("expected a JSON array")
    except (json.JSONDecodeError, ValueError):
        raise RuntimeError(f"Failed to parse findings as JSON array:\n{text}")

    return findings


# ---------------------------------------------------------------------------
# Diff parsing
# ---------------------------------------------------------------------------

def parse_diff_lines(patch: str) -> set[int]:
    """Return the set of new-file line numbers present in a GitHub diff patch."""
    available: set[int] = set()
    current_line = 0
    for line in patch.splitlines():
        if line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            if m:
                current_line = int(m.group(1)) - 1
        elif line.startswith("-"):
            pass  # deleted line, no new-file line number
        else:
            # "+" lines and context lines both have new-file line numbers
            current_line += 1
            available.add(current_line)
    return available


# ---------------------------------------------------------------------------
# Comment formatting
# ---------------------------------------------------------------------------

SEVERITY_EMOJI = {"critical": "🔴", "moderate": "🟡", "minor": "🔵"}


def build_inline_body(f: Finding) -> str:
    emoji = SEVERITY_EMOJI.get(f["severity"], "")
    parts = [
        f"{emoji} **{f['severity'].capitalize()}** — {f['issue']}",
        f"\n**Rule:** {f['rule']}",
    ]
    if f.get("suggestion"):
        parts.append(f"\n```suggestion\n{f['suggestion']}\n```")
    return "\n".join(parts)


def findings_to_markdown(findings: list[Finding], file_path: str) -> str:
    def by_severity(s: str) -> list[Finding]:
        return [f for f in findings if f["severity"] == s]

    critical = by_severity("critical")
    moderate = by_severity("moderate")
    minor = by_severity("minor")

    def render_group(label: str, emoji: str, items: list[Finding]) -> str:
        if not items:
            return ""
        rows = "\n\n---\n\n".join(
            f"**Line {f['line']}** — `{f['rule']}`\n{f['issue']}"
            + (f"\n\n> Suggestion: {f['suggestion']}" if f.get("suggestion") else "")
            for f in items
        )
        return f"## {emoji} {label} ({len(items)})\n\n{rows}\n\n"

    summary = (
        f"## IRI Standards Review — `{file_path}`\n\n"
        f"| Severity | Count |\n"
        f"|----------|-------|\n"
        f"| Critical | {len(critical)} |\n"
        f"| Moderate | {len(moderate)} |\n"
        f"| Minor    | {len(minor)} |\n\n"
    )

    return (
        summary
        + render_group("Critical", "🔴", critical)
        + render_group("Moderate", "🟡", moderate)
        + render_group("Minor", "🔵", minor)
    ).rstrip()


# ---------------------------------------------------------------------------
# GitHub helpers
# ---------------------------------------------------------------------------

def gh_session(token: str) -> requests.Session:
    s = requests.Session()
    s.headers.update(
        {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
    )
    return s


def get_file_content(
    session: requests.Session, owner: str, repo: str, path: str, ref: str
) -> str:
    r = session.get(
        f"https://api.github.com/repos/{owner}/{repo}/contents/{path}",
        params={"ref": ref},
    )
    r.raise_for_status()
    data = r.json()
    if isinstance(data, list):
        raise ValueError(f"{path} is a directory, not a file")
    return base64.b64decode(data["content"]).decode("utf-8")


def get_pr_info(
    session: requests.Session, owner: str, repo: str, pr_number: int
) -> dict:
    r = session.get(f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}")
    r.raise_for_status()
    return r.json()


def get_pr_file_patch(
    session: requests.Session, owner: str, repo: str, pr_number: int, file_path: str
) -> str | None:
    r = session.get(f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/files")
    r.raise_for_status()
    for f in r.json():
        if f["filename"] == file_path:
            return f.get("patch")  # None for binary or very large diffs
    return None


def post_pr_review(
    session: requests.Session,
    owner: str,
    repo: str,
    pr_number: int,
    commit_sha: str,
    body: str,
    comments: list[dict],
) -> None:
    r = session.post(
        f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/reviews",
        json={
            "commit_id": commit_sha,
            "body": body,
            "event": "COMMENT",
            "comments": comments,
        },
    )
    r.raise_for_status()


def post_comment(
    session: requests.Session, owner: str, repo: str, issue_number: int, body: str
) -> None:
    r = session.post(
        f"https://api.github.com/repos/{owner}/{repo}/issues/{issue_number}/comments",
        json={"body": body},
    )
    r.raise_for_status()


# ---------------------------------------------------------------------------
# Local mode
# ---------------------------------------------------------------------------

def run_local(args: argparse.Namespace) -> None:
    file_path = Path(args.file)
    output_dir = Path(args.output)

    yaml_content = file_path.read_text(encoding="utf-8")
    print(f"Reviewing {file_path}...")

    findings = call_azure_ai(yaml_content)
    md = findings_to_markdown(findings, str(file_path))

    output_dir.mkdir(parents=True, exist_ok=True)
    md_out = output_dir / f"{file_path.stem}-findings.md"
    md_out.write_text(md, encoding="utf-8")

    print(f"Findings written to: {md_out}")

    def count(s: str) -> int:
        return sum(1 for f in findings if f["severity"] == s)

    print(
        f"\nSummary: {count('critical')} critical, "
        f"{count('moderate')} moderate, {count('minor')} minor"
    )


# ---------------------------------------------------------------------------
# GitHub Actions mode
# ---------------------------------------------------------------------------

def run_actions() -> None:
    token = os.environ["GITHUB_TOKEN"]
    repository = os.environ["GITHUB_REPOSITORY"]
    comment_body = os.environ["COMMENT_BODY"].strip()
    issue_number = int(os.environ["ISSUE_NUMBER"])
    is_pr = os.environ.get("IS_PR", "false") == "true"

    match = re.match(r"^/review\s+(\S+\.ya?ml)$", comment_body, re.IGNORECASE)
    if not match:
        print("Comment does not match /review <file.yaml> — skipping.")
        return

    file_path = match.group(1)
    owner, repo = repository.split("/", 1)
    session = gh_session(token)

    if not is_pr:
        # Triggered from an issue — no diff, post a plain findings comment
        r = session.get(f"https://api.github.com/repos/{owner}/{repo}")
        r.raise_for_status()
        default_branch = r.json()["default_branch"]

        try:
            yaml_content = get_file_content(session, owner, repo, file_path, default_branch)
        except Exception:
            post_comment(
                session, owner, repo, issue_number,
                f"❌ Could not find `{file_path}` on `{default_branch}`. "
                "Please check the path and try again.",
            )
            return

        print(f"Reviewing {file_path} (issue mode, no diff)...")
        findings = call_azure_ai(yaml_content)
        post_comment(session, owner, repo, issue_number, findings_to_markdown(findings, file_path))
        return

    # PR mode — post a review with inline comments where possible
    pr = get_pr_info(session, owner, repo, issue_number)
    head_branch = pr["head"]["ref"]
    head_sha = pr["head"]["sha"]

    try:
        yaml_content = get_file_content(session, owner, repo, file_path, head_branch)
    except Exception:
        post_comment(
            session, owner, repo, issue_number,
            f"❌ Could not find `{file_path}` on branch `{head_branch}`. "
            "Please check the path and try again.",
        )
        return

    print(f"Reviewing {file_path} on branch {head_branch}...")
    findings = call_azure_ai(yaml_content)

    if not findings:
        post_comment(
            session, owner, repo, issue_number,
            f"✅ No IRI standards violations found in `{file_path}`.",
        )
        return

    # Determine which lines are available for inline comments
    patch = get_pr_file_patch(session, owner, repo, issue_number, file_path)
    available_lines: set[int] = parse_diff_lines(patch) if patch else set()

    # If patch is None the file may be too large for GitHub to diff — treat all lines as unavailable
    # For brand-new files, parse_diff_lines returns all lines, so inline works for everything

    inline_comments: list[dict] = []
    fallback_findings: list[Finding] = []

    for f in findings:
        line = f.get("line")
        end_line = f.get("end_line")

        # A finding is inline-eligible if its line (and end_line if set) are in the diff
        in_diff = (
            line is not None
            and line in available_lines
            and (end_line is None or end_line in available_lines)
        )

        if in_diff:
            comment: dict[str, Any] = {
                "path": file_path,
                "line": end_line if end_line else line,
                "side": "RIGHT",
                "body": build_inline_body(f),
            }
            if end_line and end_line != line:
                comment["start_line"] = line
                comment["start_side"] = "RIGHT"
            inline_comments.append(comment)
        else:
            fallback_findings.append(f)

    # Build the review body: summary table + any findings that couldn't be placed inline
    def count(s: str) -> int:
        return sum(1 for f in findings if f["severity"] == s)

    review_body = (
        f"## IRI Standards Review — `{file_path}`\n\n"
        f"| Severity | Count |\n"
        f"|----------|-------|\n"
        f"| 🔴 Critical | {count('critical')} |\n"
        f"| 🟡 Moderate | {count('moderate')} |\n"
        f"| 🔵 Minor    | {count('minor')} |\n"
    )

    if fallback_findings:
        review_body += (
            "\n\n---\n\n"
            "_The following findings are on lines not included in this PR's diff "
            "and could not be posted as inline comments:_\n\n"
        )
        review_body += findings_to_markdown(fallback_findings, file_path)

    post_pr_review(session, owner, repo, issue_number, head_sha, review_body, inline_comments)
    print(
        f"Done. Posted review with {len(inline_comments)} inline comment(s) "
        f"and {len(fallback_findings)} in review body."
    )


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="IRI Standards Reviewer")
    parser.add_argument("--local", action="store_true", help="Run in local mode (no GitHub)")
    parser.add_argument("--file", help="Path to YAML file (local mode)")
    parser.add_argument("--output", default=".", help="Output directory (local mode)")
    args = parser.parse_args()

    if args.local:
        if not args.file:
            parser.error("--local requires --file <path>")
        run_local(args)
    else:
        run_actions()


if __name__ == "__main__":
    main()
