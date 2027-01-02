from __future__ import annotations

import json
from unittest.mock import AsyncMock
from unittest.mock import Mock

import aiohttp
import pytest

from vdirsyncer import exceptions
from vdirsyncer.http import UsageLimitReached
from vdirsyncer.http import prepare_retry
from vdirsyncer.http import request
from vdirsyncer.storage.dav import DAVSession
from vdirsyncer.storage.http import HttpStorage


async def _create_mock_response(status: int, body: str | dict):
    raw_body = body
    text_body = json.dumps(body) if isinstance(body, dict) else body

    mock_response = AsyncMock()
    mock_response.status = status
    mock_response.ok = 200 <= status < 300
    mock_response.reason = "OK" if mock_response.ok else "Forbidden"
    mock_response.headers = (
        {"Content-Type": "application/json"}
        if isinstance(raw_body, dict)
        else {"Content-Type": "text/plain"}
    )
    mock_response.text.return_value = text_body
    if isinstance(raw_body, dict):
        mock_response.json.return_value = raw_body
    else:
        mock_response.json.side_effect = ValueError("Not JSON")
    mock_response.raise_for_status = Mock(
        side_effect=(
            aiohttp.ClientResponseError(
                request_info=AsyncMock(),
                history=(),
                status=status,
                message=mock_response.reason,
                headers=mock_response.headers,
            )
            if not mock_response.ok
            else None
        )
    )

    return mock_response


@pytest.mark.asyncio
async def test_request_retry_on_usage_limit():
    url = "http://example.com/api"
    max_retries = 5  # The default number of attempts

    mock_session = AsyncMock()

    # Simulate (max_retries - 1) 403 errors and then a 200 OK
    mock_session.request.side_effect = [
        await _create_mock_response(
            403,
            {
                "error": {
                    "errors": [{"domain": "usageLimits", "reason": "quotaExceeded"}]
                }
            },
        )
        for _ in range(max_retries - 1)
    ] + [await _create_mock_response(200, "OK")]

    async with (
        aiohttp.ClientSession()
    ):  # Dummy session. Will be replaced by mock_session at call
        response = await request("GET", url, mock_session)

        assert response.status == 200
        assert mock_session.request.call_count == max_retries


@pytest.mark.asyncio
async def test_request_retry_exceeds_max_attempts():
    url = "http://example.com/api"
    max_retries = 5  # The default number of attempts

    mock_session = AsyncMock()
    # Simulate max_retries 403 errors and then a 200 OK
    mock_session.request.side_effect = [
        await _create_mock_response(
            403,
            {
                "error": {
                    "errors": [{"domain": "usageLimits", "reason": "quotaExceeded"}]
                }
            },
        )
        for _ in range(max_retries)
    ]

    async with (
        aiohttp.ClientSession()
    ):  # Dummy session. Will be replaced by mock_session at call
        with pytest.raises(UsageLimitReached):
            await request("GET", url, mock_session)
        assert mock_session.request.call_count == max_retries


@pytest.mark.asyncio
async def test_request_no_retry_on_generic_403_json():
    url = "http://example.com/api"

    mock_session = AsyncMock()
    # Generic non-Google 403 error payload (e.g., GitHub-style)
    mock_session.request.side_effect = [
        await _create_mock_response(403, {"message": "API rate limit exceeded"})
    ]

    async with aiohttp.ClientSession():
        with pytest.raises(aiohttp.ClientResponseError):
            await request("GET", url, mock_session)
        # Should not retry because it's not the Google quotaExceeded shape
        assert mock_session.request.call_count == 1


@pytest.mark.asyncio
async def test_request_no_retry_on_generic_403_text():
    url = "http://example.com/api"

    mock_session = AsyncMock()
    # Plain-text 403 body mentioning rate limits, but not structured as Google error
    mock_session.request.side_effect = [
        await _create_mock_response(403, "Rate limit exceeded")
    ]

    async with aiohttp.ClientSession():
        with pytest.raises(aiohttp.ClientResponseError):
            await request("GET", url, mock_session)
        # Should not retry because the JSON shape is not Google quotaExceeded
        assert mock_session.request.call_count == 1


@pytest.fixture
def no_backoff(monkeypatch):
    """Drop the exponential backoff so that tests don't sleep for seconds."""
    from tenacity import wait_fixed

    monkeypatch.setattr(
        "vdirsyncer.http.wait_exponential", lambda **kwargs: wait_fixed(0)
    )


async def _quota_limited_response():
    return await _create_mock_response(
        403,
        {"error": {"errors": [{"domain": "usageLimits", "reason": "quotaExceeded"}]}},
    )


@pytest.mark.asyncio
async def test_request_retry_custom_attempts(no_backoff):
    url = "http://example.com/api"

    mock_session = AsyncMock()
    # 5 quota errors followed by a 200: the default 5 attempts are exhausted
    # on the errors, but retry=6 gets the 200 on the sixth attempt.
    mock_session.request.side_effect = [
        await _quota_limited_response() for _ in range(5)
    ] + [await _create_mock_response(200, "OK")]

    response = await request("GET", url, mock_session, retry=6)

    assert response.status == 200
    assert mock_session.request.call_count == 6


@pytest.mark.asyncio
async def test_request_retry_custom_attempts_exhausted(no_backoff):
    url = "http://example.com/api"

    mock_session = AsyncMock()
    mock_session.request.side_effect = [
        await _quota_limited_response() for _ in range(10)
    ]

    with pytest.raises(UsageLimitReached):
        await request("GET", url, mock_session, retry=2)
    assert mock_session.request.call_count == 2


@pytest.mark.asyncio
async def test_request_retry_disabled(no_backoff):
    url = "http://example.com/api"

    mock_session = AsyncMock()
    mock_session.request.side_effect = [
        await _quota_limited_response() for _ in range(10)
    ]

    with pytest.raises(UsageLimitReached):
        await request("GET", url, mock_session, retry=1)
    assert mock_session.request.call_count == 1


@pytest.mark.parametrize("value", ["5", 0, -1, True, 2.5, None])
def test_prepare_retry_invalid_values(value):
    with pytest.raises(exceptions.UserError):
        prepare_retry(value)


@pytest.mark.parametrize("value", [1, 2, 10])
def test_prepare_retry_valid_values(value):
    assert prepare_retry(value) == value


@pytest.mark.asyncio
async def test_dav_session_passes_retry_to_settings(aio_connector):
    default_session = DAVSession("http://example.com/", connector=aio_connector)
    assert default_session._settings["retry"] == 5

    custom_session = DAVSession("http://example.com/", retry=3, connector=aio_connector)
    assert custom_session._settings["retry"] == 3

    with pytest.raises(exceptions.UserError):
        DAVSession("http://example.com/", retry=0, connector=aio_connector)


@pytest.mark.asyncio
async def test_http_storage_passes_retry_to_settings(aio_connector):
    default_storage = HttpStorage(
        "http://example.com/calendar.ics", connector=aio_connector
    )
    assert default_storage._settings["retry"] == 5

    custom_storage = HttpStorage(
        "http://example.com/calendar.ics", retry=3, connector=aio_connector
    )
    assert custom_storage._settings["retry"] == 3

    with pytest.raises(exceptions.UserError):
        HttpStorage("http://example.com/calendar.ics", retry=0, connector=aio_connector)
