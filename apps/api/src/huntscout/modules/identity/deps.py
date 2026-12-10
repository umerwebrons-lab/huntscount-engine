from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from huntscout.core.config import Settings, get_settings
from huntscout.core.db import get_tx, set_org_context, set_user_context
from huntscout.core.errors import AppError, forbidden, not_found
from huntscout.core.tokens import Principal, verify_token
from huntscout.modules.identity.models import Membership, User
from huntscout.modules.identity.policy import Role, at_least

# Commit before the response is sent, so that a client never reads ahead of its own write.
Tx = Depends(get_tx, scope="function")
_bearer = HTTPBearer(auto_error=False)


@dataclass
class Actor:
    session: Session
    user: User
    principal: Principal


def current_actor(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: Session = Tx,
    settings: Settings = Depends(get_settings),
) -> Actor:
    if credentials is None:
        raise AppError(401, "unauthorized", "Sign in to continue.")
    principal = verify_token(settings, credentials.credentials)
    user = session.scalar(select(User).where(User.auth_subject == principal.subject))
    if user is None:
        session.execute(
            insert(User)
            .values(auth_subject=principal.subject, email=principal.email, name=principal.name)
            .on_conflict_do_nothing(index_elements=[User.auth_subject])
        )
        user = session.scalars(select(User).where(User.auth_subject == principal.subject)).one()
    elif user.email != principal.email:
        user.email = principal.email
    set_user_context(session, user.id)
    return Actor(session=session, user=user, principal=principal)


@dataclass
class OrgActor:
    session: Session
    user: User
    org_id: UUID
    role: Role


def require_role(minimum: Role) -> Callable[..., OrgActor]:
    def dependency(
        x_org_id: UUID = Header(),
        actor: Actor = Depends(current_actor),
    ) -> OrgActor:
        role = actor.session.scalar(
            select(Membership.role).where(
                Membership.org_id == x_org_id, Membership.user_id == actor.user.id
            )
        )
        if role is None:
            raise not_found()
        set_org_context(actor.session, x_org_id)
        if not at_least(Role(role), minimum):
            raise forbidden()
        return OrgActor(actor.session, actor.user, x_org_id, Role(role))

    return dependency
