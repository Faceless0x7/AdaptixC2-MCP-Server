"""Tests for AdaptixClient response unwrapping and JWT parsing.

Uses httpx.Response objects directly — no network, no live teamserver.
"""
import base64
import json

import httpx
import pytest

from client.adaptix_client import AdaptixAPIError, AdaptixClient


def _resp(status=200, json_body="__default__", content=b"", content_type="application/json",
          path="/endpoint/agent/list"):
    if content_type == "application/json" and json_body == "__default__":
        content = b"null"  # how Go marshals a nil slice
    elif json_body != "__default__":
        content = json.dumps(json_body).encode()
    headers = {"content-type": content_type} if content_type else {}
    request = httpx.Request("POST", f"https://ts{path}")
    return httpx.Response(
        status, headers=headers, content=content, request=request,
    )


class TestUnwrap:
    def test_ok_false_raises_api_error(self):
        with pytest.raises(AdaptixAPIError, match="agent not found"):
            AdaptixClient._unwrap(_resp(json_body={"ok": False, "message": "agent not found"}))

    def test_html_error_page_becomes_readable_auth_error(self):
        resp = _resp(status=404, content=b"<html>404</html>",
                     content_type="text/html")
        with pytest.raises(AdaptixAPIError, match="authentication failed"):
            AdaptixClient._unwrap(resp)
    def test_login_html_page_mentions_credentials(self):
        resp = _resp(status=404, content=b"<html>404</html>",
                     content_type="text/html", path="/endpoint/login")
        with pytest.raises(AdaptixAPIError, match="ADAPTIX_USERNAME"):
            AdaptixClient._unwrap(resp)

    def test_non_json_200_raises(self):
        resp = _resp(content=b"garbage", content_type="text/plain")
        with pytest.raises(AdaptixAPIError, match="non-JSON"):
            AdaptixClient._unwrap(resp)

    def test_bare_array_passes_through(self):
        data = AdaptixClient._unwrap(_resp(json_body=[1, 2, 3]))
        assert data == [1, 2, 3]

    def test_null_passes_through(self):
        data = AdaptixClient._unwrap(_resp(json_body=None))
        assert data is None


class TestParseJwtExp:
    def _token(self, exp):
        header = base64.urlsafe_b64encode(b'{"alg":"HS256"}').rstrip(b"=")
        payload = base64.urlsafe_b64encode(
            json.dumps({"exp": exp}).encode()
        ).rstrip(b"=")
        sig = base64.urlsafe_b64encode(b"fakesig").rstrip(b"=")
        return b".".join([header, payload, sig]).decode()

    def test_extracts_exp(self):
        assert AdaptixClient._parse_jwt_exp(self._token(1700000000)) == 1700000000

    def test_garbage_returns_none(self):
        assert AdaptixClient._parse_jwt_exp("not.a.jwt") is None
        assert AdaptixClient._parse_jwt_exp("") is None
