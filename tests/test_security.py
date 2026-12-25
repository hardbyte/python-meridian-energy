"""Regression tests for the ways account data or a session could escape."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from pydantic import ValidationError
from rich.console import Console

from meridian_energy.auth import MeridianEnergyAuth, TokenSet
from meridian_energy.cli import _safe
from meridian_energy.const import SECURE_TOKEN_URL
from meridian_energy.models import parse_accounts


def test_validation_error_does_not_quote_the_response() -> None:
    with pytest.raises(ValidationError) as excinfo:
        parse_accounts(
            [
                {
                    "number": None,
                    "billingName": "Vic Tim",
                    "properties": [{"address": ["1 Private Street"]}],
                }
            ]
        )

    message = str(excinfo.value)
    assert "Private Street" not in message
    assert "Vic Tim" not in message
    assert "address" in message


@pytest.mark.parametrize("status", [429, 500, 503])
@respx.mock
async def test_transient_refresh_failure_keeps_the_session(status: int) -> None:
    respx.post(url__regex=rf"{SECURE_TOKEN_URL}.*").respond(status)
    tokens = TokenSet("id", "refresh", datetime.now(UTC) - timedelta(hours=1))
    auth = MeridianEnergyAuth(tokens=tokens)

    async with httpx.AsyncClient() as client:
        with pytest.raises(httpx.HTTPStatusError):
            await auth.refresh(client)

    assert auth.tokens is tokens


def test_console_text_cannot_inject_markup_or_escapes() -> None:
    console = Console(force_terminal=True, color_system=None)
    hostile = "[/oops] [link=x]y \x1b]0;owned\x07"
    with console.capture() as capture:
        console.print(f"[red]error:[/] {_safe(hostile)}")

    out = capture.get()
    assert "[/oops] [link=x]y" in out
    assert "\x1b" not in out
