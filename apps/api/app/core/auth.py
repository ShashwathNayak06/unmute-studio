from typing import Annotated
from uuid import UUID

import jwt
from app.core.config import settings
from app.db.session import database
from app.models.platform import User
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

DB = Annotated[Session, Depends(database)]
keys = (
    jwt.PyJWKClient(str(settings.supabase_jwks_url), timeout=4)
    if settings.supabase_jwks_url
    else None
)


def current_user(
    db: DB,
    auth: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
) -> User:
    if not auth:
        raise HTTPException(401, "invalid_session")
    if not keys:
        raise HTTPException(503, "auth_unconfigured")
    try:
        token = auth.credentials
        signing = keys.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing.key,
            algorithms=["ES256", "RS256"],
            audience=settings.supabase_jwt_audience,
            issuer=settings.supabase_jwt_issuer,
            options={"require": ["exp", "sub", "aud", "iss"]},
        )
        uid = UUID(claims["sub"])
        if claims.get("role") != "authenticated" or claims.get("is_anonymous"):
            raise ValueError
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(503, "auth_unavailable") from None
    except jwt.PyJWTError, ValueError, TypeError:
        raise HTTPException(401, "invalid_session") from None
    identity = insert(User).values(id=uid, email=claims.get("email"))
    db.execute(
        identity.on_conflict_do_update(
            index_elements=[User.id],
            set_={"email": identity.excluded.email},
            where=User.email.is_distinct_from(identity.excluded.email) & User.disabled_at.is_(None),
        )
    )
    db.commit()
    user = db.get(User, uid)
    if not user or user.disabled_at:
        raise HTTPException(403, "disabled")
    return user


Owner = Annotated[User, Depends(current_user)]
