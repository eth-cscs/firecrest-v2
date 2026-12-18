# Copyright (c) 2025, ETH Zurich. All rights reserved.
#
# Please, refer to the LICENSE file in the root directory.
# SPDX-License-Identifier: BSD-3-Clause

from time import time
from typing import List
from jose import jwt, ExpiredSignatureError, JWTError, jwk
from fastapi import HTTPException, status
import requests
from requests.adapters import HTTPAdapter, Retry
from requests_file import FileAdapter

# models
from lib.auth.authN.authentication_service import AuthenticationService
from lib.models import ApiAuthModel
from lib.models.config_model import DEFAULT_MIN_TOKEN_TTL


def _invalid_token(detail: str) -> HTTPException:
    # RFC 6750 section 3: a rejected token is answered with a
    # `WWW-Authenticate` challenge. The token itself is never echoed back:
    # one rejected here (e.g. for its audience) may still be valid elsewhere.
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": 'Bearer error="invalid_token"'},
    )


class OIDCTokenAuth(AuthenticationService):
    public_keys = {}

    def __init__(
        self,
        public_certs: List[str] = None,
        username_claim: str = None,
        jwk_algorithm: str = None,
        min_token_ttl: int = DEFAULT_MIN_TOKEN_TTL,
        audience: List[str] = None,
    ):

        self.username_claim = username_claim
        self.jwk_algorithm = jwk_algorithm
        self.min_token_ttl = min_token_ttl
        self.audience = audience

        keys = []
        s = requests.Session()
        retries = Retry(total=6, backoff_factor=0.22)
        s.mount("http://", HTTPAdapter(max_retries=retries))
        s.mount("https://", HTTPAdapter(max_retries=retries))
        s.mount("file://", FileAdapter())

        for url in public_certs:
            try:
                cert = s.get(url, timeout=2)
                keys += cert.json()["keys"]
            except Exception as e:
                print(f"Unable to fetch public keys from {url}: {e}")

        for key in keys:
            identifier = key.get("kid", None) or key.get("x5t", None)
            algorithm = key.get("alg", None)
            algo_map = {
                "RSA": "RS256",
                "oct": "HS256",
                "EC": {
                    "None": "ES256",
                    "P-256": "ES256",
                    "P-384": "ES384",
                    "P-521": "ES512",
                    "secp256k1": "ES256K",
                },
                "OKP": {"Ed25519": "EdDSA"},
            }

            if not algorithm:
                if self.jwk_algorithm:
                    algorithm = self.jwk_algorithm
                else:
                    kty = key.get("kty", "None")
                    crv = key.get("crv", "None")

                    try:
                        if isinstance(algo_map[kty], str):
                            algorithm = algo_map[kty]
                        else:
                            algorithm = algo_map[kty][crv]
                    except KeyError as e:
                        raise ValueError(
                            "Unsupported kty or crv values. Configure jwk_algorithm to skip auto-detection."
                        ) from e

            if identifier:
                self.public_keys[identifier] = jwk.construct(key, algorithm=algorithm)

    def _validate_audience(self, decoded_token: dict):
        if not self.audience:
            return

        token_aud = decoded_token.get("aud")
        if isinstance(token_aud, str):
            token_aud = [token_aud]
        elif not isinstance(token_aud, list):
            token_aud = []

        if set(self.audience).isdisjoint(token_aud):
            raise _invalid_token("Access token audience is missing or not accepted.")

    def auth_from_token(self, access_token: str):
        token_header = jwt.get_unverified_header(access_token)
        identifier = token_header.get("kid", None) or token_header.get("x5t", None)
        # Note: if kid not found throws KeyError catched by authenticate method
        public_key = self.public_keys[identifier]

        options = {"verify_signature": True, "verify_aud": False, "verify_exp": True}
        decoded_token = jwt.decode(token=access_token, key=public_key, options=options)

        self._validate_audience(decoded_token)

        exp = decoded_token.get("exp")
        if exp is not None and (exp - time()) < self.min_token_ttl:
            raise _invalid_token(
                f"Access token expires too soon (less than {self.min_token_ttl}s remaining)."
            )

        if self.username_claim not in decoded_token:
            raise _invalid_token(
                f"Authentication token '{self.username_claim}' claim is missing"
            )

        return ApiAuthModel.build_from_oidc_decoded_token(
            decoded_token=decoded_token, username_claim=self.username_claim
        )

    async def authenticate(self, access_token: str):
        try:
            auth = self.auth_from_token(access_token)
            if not auth.is_active():
                raise _invalid_token("Inactive authentication")
            return auth
        except ExpiredSignatureError as exc:
            raise _invalid_token("Access token expired") from exc
        except JWTError as exc:
            raise _invalid_token("Access token is invalid.") from exc
        except KeyError as exc:
            raise _invalid_token("Token's public key not found.") from exc
