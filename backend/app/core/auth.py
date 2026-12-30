"""
DentalAI - Authentication
Every /api/v1 request carries a Supabase Auth access token (Authorization: Bearer <jwt>).
The token is verified locally against the project's public signing keys (JWKS, cached), so no
call to Supabase is made per request. The dentist's id (the token's `sub`) is what every write is
stamped with and what every read is scoped to (see app/services/access.py).
"""

from functools import lru_cache
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.core.config import settings

_bearer = HTTPBearer(auto_error=False)


DEVELOPER_ROLE = "developer"
# Our clock may run slightly behind Supabase's; without this a token used right after sign-in looks
# "issued in the future" and is refused.
CLOCK_SKEW_SECONDS = 10


class AuthenticatedDentist(BaseModel):
    id: UUID
    email: str | None = None
    full_name: str | None = None
    # From app_metadata, which only the service-role key can set (scripts/set_developer.py), never
    # the user. Developers see the cross-clinic training dashboard; dentists never do.
    is_developer: bool = False


class InvalidToken(Exception):
    pass


class TokenVerifier:
    """Verifies Supabase access tokens: signature, expiry, audience and issuer."""

    def __init__(self, issuer: str, jwt_secret: str = ""):
        self.issuer = issuer
        self.jwt_secret = jwt_secret
        self._jwks = jwt.PyJWKClient(
            f"{issuer}/.well-known/jwks.json", cache_keys=True, lifespan=3600
        )

    def verify(self, token: str) -> AuthenticatedDentist:
        try:
            alg = jwt.get_unverified_header(token).get("alg")
            if alg == "HS256":
                if not self.jwt_secret:
                    raise InvalidToken("HS256 tokens need SUPABASE_JWT_SECRET")
                key = self.jwt_secret
            else:
                key = self._jwks.get_signing_key_from_jwt(token).key
            claims = jwt.decode(
                token,
                key,
                algorithms=["ES256", "RS256", "HS256"],
                audience="authenticated",
                issuer=self.issuer,
                leeway=CLOCK_SKEW_SECONDS,
            )
        except InvalidToken:
            raise
        except jwt.PyJWTError as exc:
            raise InvalidToken(str(exc)) from exc
        if claims.get("role") != "authenticated" or not claims.get("sub"):
            raise InvalidToken("Not an authenticated user token")
        meta = claims.get("user_metadata") or {}
        app_meta = claims.get("app_metadata") or {}
        return AuthenticatedDentist(
            id=claims["sub"],
            email=claims.get("email"),
            full_name=meta.get("full_name"),
            is_developer=app_meta.get("role") == DEVELOPER_ROLE,
        )


@lru_cache
def get_token_verifier() -> TokenVerifier:
    return TokenVerifier(settings.auth_issuer, settings.SUPABASE_JWT_SECRET)


def get_current_dentist(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    verifier: TokenVerifier = Depends(get_token_verifier),
) -> AuthenticatedDentist:
    """FastAPI dependency (sync, so the first JWKS fetch runs in the threadpool). 401 when missing or invalid."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Sign in required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return verifier.verify(credentials.credentials)
    except InvalidToken as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Session expired or invalid; sign in again",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_developer(
    dentist: AuthenticatedDentist = Depends(get_current_dentist),
) -> AuthenticatedDentist:
    """FastAPI dependency for developer-only routes. 403 for everyone else."""
    if not dentist.is_developer:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Developers only")
    return dentist
