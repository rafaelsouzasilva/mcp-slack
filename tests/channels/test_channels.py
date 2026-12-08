from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from slack_mcp_server.auth.token_store import Installation, TokenStore
from slack_mcp_server.config import ServerConfig


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def setup_workspace(token_store: TokenStore) -> TokenStore:
    await token_store.save_installation(
        Installation(user_id="U1", team_id="T1", user_token="xoxp-test")
    )
    await token_store.set_default_workspace("U1", "T1")
    return token_store


async def test_list_channels(setup_workspace: TokenStore, config: ServerConfig) -> None:
    from slack_sdk.web.async_client import AsyncWebClient

    mock_response = AsyncMock(
        return_value={
            "ok": True,
            "channels": [
                {
                    "id": "C001",
                    "name": "general",
                    "is_private": False,
                    "num_members": 42,
                    "purpose": {"value": "Company-wide announcements"},
                },
                {
                    "id": "C002",
                    "name": "random",
                    "is_private": False,
                    "num_members": 38,
                    "purpose": {"value": ""},
                },
            ],
            "response_metadata": {"next_cursor": ""},
        }
    )

    with patch.object(AsyncWebClient, "conversations_list", mock_response):
        from slack_mcp_server.slack_client import SlackClientManager

        manager = SlackClientManager(setup_workspace, config)
        client = await manager.get_client()
        result = await client.conversations_list(limit=100, types="public_channel")
        assert result["ok"] is True
        assert len(result["channels"]) == 2


async def test_get_channel_history(setup_workspace: TokenStore, config: ServerConfig) -> None:
    from slack_sdk.web.async_client import AsyncWebClient

    mock_response = AsyncMock(
        return_value={
            "ok": True,
            "messages": [
                {"user": "U1", "text": "Hello world", "ts": "100.001"},
                {
                    "user": "U2",
                    "text": "Thread starter",
                    "ts": "100.002",
                    "reply_count": 3,
                },
            ],
        }
    )

    with patch.object(AsyncWebClient, "conversations_history", mock_response):
        from slack_mcp_server.slack_client import SlackClientManager

        manager = SlackClientManager(setup_workspace, config)
        client = await manager.get_client()
        result = await client.conversations_history(channel="C001", limit=20)
        assert result["ok"] is True
        assert len(result["messages"]) == 2


def _tool(name: str):
    from mcp.server.fastmcp import FastMCP

    from slack_mcp_server.channels.tools import register_channel_tools

    mcp = FastMCP("test")
    register_channel_tools(mcp)
    return mcp._tool_manager.get_tool(name).fn


def _ctx(token_store: TokenStore, config: ServerConfig):
    from types import SimpleNamespace

    lifespan = {"token_store": token_store, "config": config}
    return SimpleNamespace(request_context=SimpleNamespace(lifespan_context=lifespan))


def _missing_scope(needed: str):
    from slack_sdk.errors import SlackApiError

    return SlackApiError(
        "missing_scope", {"ok": False, "error": "missing_scope", "needed": needed}
    )


async def test_channel_history_explains_missing_scope(
    setup_workspace: TokenStore, config: ServerConfig
) -> None:
    from slack_sdk.web.async_client import AsyncWebClient

    error = AsyncMock(side_effect=_missing_scope("im:history"))
    with patch.object(AsyncWebClient, "conversations_history", error):
        result = await _tool("get_channel_history")(
            _ctx(setup_workspace, config), channel="D0A2KT42E68"
        )

    assert "D0A2KT42E68" in result
    assert "im:history" in result
    assert "slack_authenticate" in result


async def test_thread_replies_explains_missing_scope(
    setup_workspace: TokenStore, config: ServerConfig
) -> None:
    from slack_sdk.web.async_client import AsyncWebClient

    error = AsyncMock(side_effect=_missing_scope("mpim:history"))
    with patch.object(AsyncWebClient, "conversations_replies", error):
        result = await _tool("get_thread_replies")(
            _ctx(setup_workspace, config), channel="G0123", thread_ts="100.001"
        )

    assert "mpim:history" in result
    assert "slack_authenticate" in result


async def test_channel_history_reraises_other_errors(
    setup_workspace: TokenStore, config: ServerConfig
) -> None:
    from slack_sdk.errors import SlackApiError
    from slack_sdk.web.async_client import AsyncWebClient

    error = SlackApiError("channel_not_found", {"ok": False, "error": "channel_not_found"})
    with patch.object(AsyncWebClient, "conversations_history", AsyncMock(side_effect=error)):
        with pytest.raises(SlackApiError):
            await _tool("get_channel_history")(_ctx(setup_workspace, config), channel="C404")
