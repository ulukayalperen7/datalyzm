import json
from functools import cached_property
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import UUID

import jwt
from fastapi import HTTPException


class EntraAuth:
    def __init__(self, tenant, audience, web_client):
        self.tenant = str(UUID(tenant))
        self.audience = str(UUID(audience))
        self.web_client = str(UUID(web_client))
        self.issuer = f"https://login.microsoftonline.com/{self.tenant}/v2.0"

    @cached_property
    def jwks(self):
        with urlopen(f"{self.issuer}/.well-known/openid-configuration", timeout=3) as response:
            metadata = json.load(response)
        if metadata["issuer"] != self.issuer:
            raise ValueError("Unexpected Entra metadata issuer")
        uri = urlsplit(metadata["jwks_uri"])
        tenant_keys = f"/{self.tenant}/discovery/v2.0/keys"
        if (
            uri.scheme != "https" or uri.netloc != "login.microsoftonline.com"
            or uri.path != tenant_keys
            or uri.query or uri.fragment
        ):
            raise ValueError("Unexpected Entra key endpoint")
        return jwt.PyJWKClient(uri.geturl(), timeout=3, lifespan=600)

    def owner(self, authorization):
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not token or len(token) > 8192:
            raise self._unauthorized()
        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
                raise jwt.InvalidTokenError("Invalid signature metadata")
            try:
                keys = self.jwks
            except (ValueError, KeyError, OSError, URLError):
                raise HTTPException(503, "Identity verification temporarily unavailable.") from None
            key = keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token, key, algorithms=["RS256"], audience=self.audience, issuer=self.issuer,
                options={"require": ["exp", "nbf", "iss", "aud", "tid", "oid", "ver", "scp", "azp"],
                         "strict_aud": True},
            )
            owner_id = str(UUID(str(claims["oid"])))
            if claims["ver"] != "2.0" or claims["tid"] != self.tenant:
                raise jwt.InvalidTokenError("Unexpected tenant or token version")
            if not isinstance(claims["scp"], str):
                raise jwt.InvalidTokenError("Invalid delegated scopes")
        except jwt.PyJWKClientConnectionError:
            raise HTTPException(503, "Identity verification temporarily unavailable.") from None
        except (jwt.PyJWTError, TypeError, ValueError):
            raise self._unauthorized() from None
        if claims["azp"] != self.web_client or "access_as_user" not in claims["scp"].split():
            raise HTTPException(403, "The approved client and access_as_user scope are required.")
        return f"{self.tenant}:{owner_id}"

    @staticmethod
    def _unauthorized():
        return HTTPException(401, "A valid API access token is required.", {"WWW-Authenticate": "Bearer"})
