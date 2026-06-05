"""
GitHub Webhook 适配器 — PR 审查集成。
"""

from __future__ import annotations

import hashlib
import hmac
import logging

from ..config import settings

logger = logging.getLogger(__name__)


def verify_signature(payload: bytes, signature: str, secret: str) -> bool:
    """验证 GitHub Webhook 签名。"""
    if not secret:
        logger.warning("GITHUB_WEBHOOK_SECRET 未配置，跳过签名验证")
        return True
    if not signature.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


class GitHubClient:
    """GitHub API 客户端，用于发布 PR Check 和 Comment。"""

    def __init__(self, token: str | None = None):
        self.token = token or settings.GITHUB_TOKEN
        self.headers = {
            "Authorization": f"token {self.token}",
            "Accept": "application/vnd.github.v3+json",
        }

    def create_check_run(self, owner: str, repo: str, sha: str, name: str = "Code Review Agent",
                         conclusion: str = "neutral", output: dict | None = None) -> dict:
        import httpx
        url = f"https://api.github.com/repos/{owner}/{repo}/check-runs"
        payload = {
            "name": name,
            "head_sha": sha,
            "status": "completed",
            "conclusion": conclusion,
            "output": output or {"title": "代码审查结果", "summary": "审查完成"},
        }
        try:
            resp = httpx.post(url, headers=self.headers, json=payload, timeout=30)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error("创建 check-run 失败: %s", e)
            return {}

    def post_pr_comment(self, owner: str, repo: str, pr_number: int, body: str) -> dict:
        import httpx
        url = f"https://api.github.com/repos/{owner}/{repo}/issues/{pr_number}/comments"
        try:
            resp = httpx.post(url, headers=self.headers, json={"body": body}, timeout=30)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error("发布 PR comment 失败: %s", e)
            return {}

    def get_pr_files(self, owner: str, repo: str, pr_number: int) -> list[dict]:
        import httpx
        url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/files"
        try:
            resp = httpx.get(url, headers=self.headers, timeout=30)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error("获取 PR files 失败: %s", e)
            return []


def parse_webhook_payload(payload: dict) -> dict | None:
    """解析 GitHub PR Webhook payload。"""
    action = payload.get("action", "")
    if action not in ("opened", "synchronize", "reopened"):
        return None
    pr = payload.get("pull_request", {})
    repo = payload.get("repository", {})
    return {
        "action": action,
        "owner": repo.get("owner", {}).get("login", ""),
        "repo": repo.get("name", ""),
        "pr_number": pr.get("number", 0),
        "sha": pr.get("head", {}).get("sha", ""),
        "branch": pr.get("head", {}).get("ref", ""),
        "files_url": pr.get("url", "") + "/files",
    }


def format_review_comment(result: dict) -> str:
    """将审查结果格式化为 PR Comment Markdown。"""
    severity = result.get("overall_severity", "info")
    issue_count = len(result.get("issue_findings", []))
    suggestion_count = len(result.get("suggestions", []))
    lines = [
        "## 🤖 Code Review Agent 审查报告",
        "",
        f"**总体等级:** `{severity.upper()}`",
        f"**发现问题:** {issue_count} 个",
        f"**重构建议:** {suggestion_count} 条",
        "",
    ]
    if issue_count > 0:
        lines.append("### 🔍 安全问题")
        for f in result.get("issue_findings", [])[:10]:
            lines.append(f"- **[{f.get('severity', 'N/A')}]** `{f.get('issue_type', '')}` — {f.get('description', '')[:100]}")
        lines.append("")
    if suggestion_count > 0:
        lines.append("### 💡 重构建议")
        for s in result.get("suggestions", [])[:5]:
            lines.append(f"- **[{s.get('priority', 'medium')}]** {s.get('reason', '')[:100]}")
        lines.append("")
    lines.append("---")
    lines.append("*由多Agent智能代码审查系统自动生成*")
    return "\n".join(lines)
