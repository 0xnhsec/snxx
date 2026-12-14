"""Each web capability picks its own route: the user's own key or the Nous Tool Gateway.

"Use for Extract" on the Nous Subscription row must send extract through the gateway while search
keeps the user's own Firecrawl key, and the toolset-level Nous pick must take both back. Before the
fix the managed pick wrote "firecrawl", which reads as the BYOK key, so the gateway was unreachable
per capability (#100513).
"""

import types

import pytest


@pytest.fixture()
def client(monkeypatch, _isolate_snxx_home):
    starlette = pytest.importorskip("starlette.testclient")
    import snxx_state
    from snxx_constants import get_snxx_home
    from snxx_cli.web_server import _SESSION_HEADER_NAME, _SESSION_TOKEN, app

    monkeypatch.setattr(snxx_state, "DEFAULT_DB_PATH", get_snxx_home() / "state.db")
    test_client = starlette.TestClient(app)
    test_client.headers[_SESSION_HEADER_NAME] = _SESSION_TOKEN
    return test_client


