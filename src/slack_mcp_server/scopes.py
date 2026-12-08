from __future__ import annotations

from slack_sdk.errors import SlackApiError


def missing_scope_message(exc: SlackApiError, default_scope: str | None = None) -> str | None:
    """Explain a missing_scope error, or return None for any other Slack error."""
    if exc.response.get("error") != "missing_scope":
        return None
    needed = exc.response.get("needed") or default_scope or "a required"
    return (
        f"The token is missing the {needed} scope: add it to the Slack app's "
        "User Token Scopes and re-authenticate with slack_authenticate."
    )


def missing_scopes(granted: str | None, required: str) -> list[str]:
    """Scopes in `required` that are not in `granted` (both comma-separated)."""
    have = {s.strip() for s in (granted or "").split(",") if s.strip()}
    return [s.strip() for s in required.split(",") if s.strip() and s.strip() not in have]
