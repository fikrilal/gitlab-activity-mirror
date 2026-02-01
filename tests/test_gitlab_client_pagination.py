from __future__ import annotations

import pytest

from gitlab_sync.adapters.gitlab_client import GitLabClient, GitLabClientConfig


class _FakeResponse:
    def __init__(self, *, status_code: int, payload, headers=None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self.text = text

    def json(self):
        return self._payload


def test_get_paginated_follows_x_next_page(monkeypatch: pytest.MonkeyPatch) -> None:
    responses = [
        _FakeResponse(status_code=200, payload=[{"id": 1}], headers={"X-Next-Page": "2"}),
        _FakeResponse(status_code=200, payload=[{"id": 2}], headers={"X-Next-Page": ""}),
    ]

    client = GitLabClient("token", config=GitLabClientConfig(max_pages=5))

    def fake_get(url, params=None, timeout=None):  # noqa: ANN001
        return responses.pop(0)

    monkeypatch.setattr(client._session, "get", fake_get)

    items = client.get_paginated("/users", params={"username": "x"})
    assert [i["id"] for i in items] == [1, 2]


def test_get_paginated_stops_on_non_200(monkeypatch: pytest.MonkeyPatch) -> None:
    client = GitLabClient("token", config=GitLabClientConfig(max_pages=5))

    def fake_get(url, params=None, timeout=None):  # noqa: ANN001
        return _FakeResponse(status_code=500, payload=[], headers={}, text="boom")

    monkeypatch.setattr(client._session, "get", fake_get)
    assert client.get_paginated("/users", params={"username": "x"}) == []
