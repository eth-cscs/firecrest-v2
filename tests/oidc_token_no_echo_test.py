# Copyright (c) 2025, ETH Zurich. All rights reserved.
#
# Please, refer to the LICENSE file in the root directory.
# SPDX-License-Identifier: BSD-3-Clause

# A rejected access token must never be echoed back to the client (issue #268):
# the rejection carries an RFC 6750 `WWW-Authenticate` challenge instead.

import base64
from time import time

import pytest
from fastapi import HTTPException, Request
from fastapi.security.utils import get_authorization_scheme_param
from jose import jwt
from jose.jwk import construct as jwk_construct

from firecrest.dependencies import APIAuthDependency
from lib.auth.authN.OIDC_token_auth import OIDCTokenAuth
from lib.helpers.api_auth_helper import ApiAuthHelper
from lib.models import ApiAuthModel

KID = "no-echo-test-key"
SECRET = "no-echo-test-secret-0123456789abcdef"
AUDIENCE = "https://firecrest.example.com"
CHALLENGE = 'Bearer error="invalid_token"'


def _token(secret=SECRET, kid=KID, **claims) -> str:
    payload = {
        "preferred_username": "test-user",
        "aud": AUDIENCE,
        "exp": int(time()) + 3600,
        **claims,
    }
    # A claim passed as None is left out of the token.
    payload = {k: v for k, v in payload.items() if v is not None}
    return jwt.encode(payload, secret, algorithm="HS256", headers={"kid": kid})


@pytest.fixture
def oidc_auth():
    auth = OIDCTokenAuth(
        public_certs=[],
        username_claim="preferred_username",
        audience=[AUDIENCE],
    )
    jwk = {
        "kty": "oct",
        "kid": KID,
        "alg": "HS256",
        "k": base64.urlsafe_b64encode(SECRET.encode()).rstrip(b"=").decode(),
    }
    # `public_keys` is shared by all instances: remove the test key afterwards.
    auth.public_keys[KID] = jwk_construct(jwk, algorithm="HS256")
    yield auth
    auth.public_keys.pop(KID, None)


REJECTED_TOKENS = {
    "wrong audience": lambda: _token(aud="https://elsewhere.example.com"),
    "missing audience": lambda: _token(aud=None),
    "expired": lambda: _token(exp=int(time()) - 60),
    "expires too soon": lambda: _token(exp=int(time()) + 1),
    "bad signature": lambda: _token(secret="not-the-right-secret-0123456789abcd"),
    "unknown key": lambda: _token(kid="unknown-kid"),
    "missing username claim": lambda: _token(preferred_username=None),
    "malformed": lambda: "not-a-jwt",
}


async def test_valid_token_is_accepted(oidc_auth):
    auth = await oidc_auth.authenticate(_token())
    assert auth.username == "test-user"


@pytest.mark.parametrize("case", REJECTED_TOKENS.keys())
async def test_rejected_token_is_not_echoed(oidc_auth, case):
    token = REJECTED_TOKENS[case]()
    with pytest.raises(HTTPException) as exc_info:
        await oidc_auth.authenticate(token)

    exc = exc_info.value
    assert exc.status_code == 401
    assert exc.headers == {"WWW-Authenticate": CHALLENGE}
    assert token not in str(exc.detail)


async def test_inactive_user_token_is_not_echoed(oidc_auth, monkeypatch):
    # The token itself is valid; it is rejected after decoding because the
    # authenticated user is inactive. Tokens always build an active user,
    # so the inactive state has to be forced.
    monkeypatch.setattr(ApiAuthModel, "is_active", lambda self: False)
    token = _token()
    with pytest.raises(HTTPException) as exc_info:
        await oidc_auth.authenticate(token)

    exc = exc_info.value
    assert exc.status_code == 401
    assert exc.detail == "Inactive authentication"
    assert exc.headers == {"WWW-Authenticate": CHALLENGE}
    assert token not in str(exc.detail)


class _RealOIDCAuth:
    """Stands in for the test suite's auth override with real token checks."""

    def __init__(self, oidc_auth: OIDCTokenAuth):
        self.oidc_auth = oidc_auth

    async def __call__(self, request: Request):
        _, token = get_authorization_scheme_param(request.headers["Authorization"])
        auth = await self.oidc_auth.authenticate(token)
        ApiAuthHelper.set_auth(auth=auth)
        return auth


@pytest.fixture
def real_auth(app, oidc_auth):
    override = app.dependency_overrides[APIAuthDependency()]
    app.dependency_overrides[APIAuthDependency()] = _RealOIDCAuth(oidc_auth)
    yield
    app.dependency_overrides[APIAuthDependency()] = override


def test_rejection_response_carries_challenge_not_token(client, real_auth):
    token = _token(aud="https://elsewhere.example.com")
    response = client.get(
        "/status/systems", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == CHALLENGE
    assert "auth-token" not in response.headers
    for value in response.headers.values():
        assert token not in value
    assert token not in response.text
