import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from huntscout.core.db import set_org_context
from huntscout.core.errors import AppError, forbidden, not_found
from huntscout.modules.identity.deps import Actor, OrgActor
from huntscout.modules.identity.models import (
    AuditLog,
    Invitation,
    Membership,
    Organization,
    User,
)
from huntscout.modules.identity.policy import Role, at_least, can_manage

INVITE_LIFETIME = timedelta(days=7)


def audit(
    session: Session,
    org_id: UUID,
    actor_id: UUID,
    action: str,
    target: str,
    details: dict[str, Any] | None = None,
) -> None:
    session.add(
        AuditLog(
            org_id=org_id, actor_id=actor_id, action=action, target=target, details=details or {}
        )
    )


def member_actor(session: Session, org_id: UUID, user_id: UUID) -> OrgActor | None:
    """The member as an actor for work done on their behalf, or None if they have left.

    The session must already be set to the workspace.
    """
    user = session.get(User, user_id)
    role = session.scalar(
        select(Membership.role).where(Membership.org_id == org_id, Membership.user_id == user_id)
    )
    if user is None or role is None:
        return None
    return OrgActor(session, user, org_id, Role(role))


def create_organization(actor: Actor, name: str) -> Organization:
    org = Organization(id=uuid4(), name=name)
    set_org_context(actor.session, org.id)
    actor.session.add(org)
    actor.session.flush()
    actor.session.add(Membership(org_id=org.id, user_id=actor.user.id, role=Role.owner))
    audit(actor.session, org.id, actor.user.id, "organization.created", str(org.id))
    actor.session.flush()
    return org


def _lock_org(actor: OrgActor, minimum: Role) -> Role:
    """Serialise membership changes per organisation and re-read the actor's role."""
    actor.session.execute(
        select(Organization.id).where(Organization.id == actor.org_id).with_for_update()
    )
    role = actor.session.scalar(
        select(Membership.role).where(
            Membership.org_id == actor.org_id, Membership.user_id == actor.user.id
        )
    )
    if role is None:
        raise not_found()
    if not at_least(Role(role), minimum):
        raise forbidden()
    return Role(role)


def _membership(actor: OrgActor, user_id: UUID) -> Membership:
    membership = actor.session.get(Membership, (actor.org_id, user_id), populate_existing=True)
    if membership is None:
        raise not_found()
    return membership


def _ensure_another_owner(actor: OrgActor) -> None:
    owners = actor.session.scalar(
        select(func.count())
        .select_from(Membership)
        .where(Membership.org_id == actor.org_id, Membership.role == Role.owner)
    )
    if (owners or 0) <= 1:
        raise AppError(409, "last_owner", "A workspace needs at least one owner.")


def change_role(actor: OrgActor, user_id: UUID, new_role: Role) -> Membership:
    actor_role = _lock_org(actor, Role.admin)
    target = _membership(actor, user_id)
    old_role = Role(target.role)
    if not can_manage(actor_role, old_role, new_role):
        raise forbidden()
    if old_role == Role.owner and new_role != Role.owner:
        _ensure_another_owner(actor)
    target.role = new_role
    audit(
        actor.session,
        actor.org_id,
        actor.user.id,
        "member.role_changed",
        str(user_id),
        {"from": old_role, "to": new_role},
    )
    return target


def remove_member(actor: OrgActor, user_id: UUID) -> None:
    leaving = user_id == actor.user.id
    actor_role = _lock_org(actor, Role.viewer)
    target = _membership(actor, user_id)
    target_role = Role(target.role)
    if not leaving and not can_manage(actor_role, target_role):
        raise forbidden()
    if target_role == Role.owner:
        _ensure_another_owner(actor)
    audit(actor.session, actor.org_id, actor.user.id, "member.removed", str(user_id))
    actor.session.delete(target)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def invite(actor: OrgActor, email: str, role: Role) -> tuple[Invitation, str]:
    actor_role = _lock_org(actor, Role.admin)
    if not can_manage(actor_role, role):
        raise forbidden()
    email = email.lower()
    member = actor.session.scalar(
        select(Membership.user_id)
        .join(User, User.id == Membership.user_id)
        .where(Membership.org_id == actor.org_id, User.email == email)
    )
    if member is not None:
        raise AppError(409, "already_member", "That person is already a member.")
    token = secrets.token_urlsafe(32)
    invitation = Invitation(
        org_id=actor.org_id,
        email=email,
        role=role,
        token_hash=_hash_token(token),
        invited_by=actor.user.id,
        expires_at=datetime.now(UTC) + INVITE_LIFETIME,
    )
    actor.session.add(invitation)
    actor.session.flush()
    audit(
        actor.session,
        actor.org_id,
        actor.user.id,
        "invitation.created",
        str(invitation.id),
        {"role": role},
    )
    return invitation, token


def revoke_invitation(actor: OrgActor, invitation_id: UUID) -> None:
    actor_role = _lock_org(actor, Role.admin)
    invitation = actor.session.scalar(
        select(Invitation)
        .where(Invitation.id == invitation_id, Invitation.org_id == actor.org_id)
        .with_for_update()
    )
    if invitation is None or invitation.accepted_at or invitation.revoked_at:
        raise not_found()
    if not can_manage(actor_role, Role(invitation.role)):
        raise forbidden()
    invitation.revoked_at = datetime.now(UTC)
    audit(actor.session, actor.org_id, actor.user.id, "invitation.revoked", str(invitation_id))


def accept_invitation(actor: Actor, org_id: UUID, token: str) -> UUID:
    # Knowing the secret token is what authorises setting this organisation context.
    set_org_context(actor.session, org_id)
    invitation = actor.session.scalar(
        select(Invitation)
        .where(Invitation.org_id == org_id, Invitation.token_hash == _hash_token(token))
        .with_for_update()
    )
    usable = (
        invitation is not None
        and invitation.accepted_at is None
        and invitation.revoked_at is None
        and invitation.expires_at > datetime.now(UTC)
        and actor.principal.email_verified
        and invitation.email == actor.principal.email
    )
    if invitation is None or not usable:
        raise AppError(404, "invitation_invalid", "This invitation is not valid for your account.")
    if actor.session.get(Membership, (org_id, actor.user.id)) is not None:
        raise AppError(409, "already_member", "You are already a member.")
    actor.session.add(Membership(org_id=org_id, user_id=actor.user.id, role=invitation.role))
    invitation.accepted_at = datetime.now(UTC)
    audit(actor.session, org_id, actor.user.id, "invitation.accepted", str(invitation.id))
    return org_id
