from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints
from sqlalchemy import select

from huntscout.modules.identity import service
from huntscout.modules.identity.deps import Actor, OrgActor, current_actor, require_role
from huntscout.modules.identity.models import (
    AuditLog,
    Invitation,
    Membership,
    Organization,
    User,
)
from huntscout.modules.identity.policy import Role

router = APIRouter(prefix="/api/v1")

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class OrganizationOut(Out):
    id: UUID
    name: str


class MembershipOut(BaseModel):
    organization: OrganizationOut
    role: Role


class MeOut(BaseModel):
    id: UUID
    email: str
    name: str
    memberships: list[MembershipOut]


class OrganizationIn(BaseModel):
    name: Name


class MemberOut(BaseModel):
    user_id: UUID
    email: str
    name: str
    role: Role


class RoleIn(BaseModel):
    role: Role


class InvitationIn(BaseModel):
    email: EmailStr
    role: Role


class InvitationOut(Out):
    id: UUID
    email: str
    role: Role
    expires_at: datetime


class InvitationCreated(InvitationOut):
    token: str


class AcceptIn(BaseModel):
    org_id: UUID
    token: str


class AuditOut(Out):
    id: UUID
    actor_id: UUID
    action: str
    target: str
    details: dict[str, Any]
    created_at: datetime


@router.get("/me", response_model=MeOut)
def me(actor: Actor = Depends(current_actor)) -> MeOut:
    rows = actor.session.execute(
        select(Organization, Membership.role)
        .join(Membership, Membership.org_id == Organization.id)
        .where(Membership.user_id == actor.user.id)
        .order_by(Organization.name)
    ).all()
    return MeOut(
        id=actor.user.id,
        email=actor.user.email,
        name=actor.user.name,
        memberships=[
            MembershipOut(organization=OrganizationOut.model_validate(org), role=Role(role))
            for org, role in rows
        ],
    )


@router.post("/organizations", response_model=OrganizationOut, status_code=201)
def create_organization(body: OrganizationIn, actor: Actor = Depends(current_actor)) -> Any:
    return service.create_organization(actor, body.name)


@router.get("/organization", response_model=OrganizationOut)
def get_organization(actor: OrgActor = Depends(require_role(Role.viewer))) -> Any:
    return actor.session.get(Organization, actor.org_id)


@router.patch("/organization", response_model=OrganizationOut)
def rename_organization(
    body: OrganizationIn, actor: OrgActor = Depends(require_role(Role.admin))
) -> Any:
    org = actor.session.get_one(Organization, actor.org_id)
    org.name = body.name
    service.audit(
        actor.session, actor.org_id, actor.user.id, "organization.renamed", str(actor.org_id)
    )
    return org


@router.get("/members", response_model=list[MemberOut])
def list_members(actor: OrgActor = Depends(require_role(Role.viewer))) -> list[MemberOut]:
    rows = actor.session.execute(
        select(User, Membership.role)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.org_id == actor.org_id)
        .order_by(User.email)
    ).all()
    return [
        MemberOut(user_id=u.id, email=u.email, name=u.name, role=Role(role)) for u, role in rows
    ]


@router.patch("/members/{user_id}", status_code=204)
def change_role(
    user_id: UUID, body: RoleIn, actor: OrgActor = Depends(require_role(Role.admin))
) -> Response:
    service.change_role(actor, user_id, body.role)
    return Response(status_code=204)


@router.delete("/members/{user_id}", status_code=204)
def remove_member(user_id: UUID, actor: OrgActor = Depends(require_role(Role.viewer))) -> Response:
    service.remove_member(actor, user_id)
    return Response(status_code=204)


@router.get("/invitations", response_model=list[InvitationOut])
def list_invitations(actor: OrgActor = Depends(require_role(Role.admin))) -> Any:
    return actor.session.scalars(
        select(Invitation)
        .where(
            Invitation.org_id == actor.org_id,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > datetime.now(UTC),
        )
        .order_by(Invitation.created_at.desc())
    ).all()


@router.post("/invitations", response_model=InvitationCreated, status_code=201)
def create_invitation(
    body: InvitationIn, actor: OrgActor = Depends(require_role(Role.admin))
) -> InvitationCreated:
    invitation, token = service.invite(actor, body.email, body.role)
    return InvitationCreated(
        id=invitation.id,
        email=invitation.email,
        role=Role(invitation.role),
        expires_at=invitation.expires_at,
        token=token,
    )


@router.delete("/invitations/{invitation_id}", status_code=204)
def revoke_invitation(
    invitation_id: UUID, actor: OrgActor = Depends(require_role(Role.admin))
) -> Response:
    service.revoke_invitation(actor, invitation_id)
    return Response(status_code=204)


@router.post("/invitations/accept", response_model=OrganizationOut)
def accept_invitation(body: AcceptIn, actor: Actor = Depends(current_actor)) -> Any:
    org_id = service.accept_invitation(actor, body.org_id, body.token)
    actor.session.flush()
    return actor.session.get(Organization, org_id)


@router.get("/audit-log", response_model=list[AuditOut])
def audit_log(
    limit: int = Query(50, ge=1, le=200),
    actor: OrgActor = Depends(require_role(Role.admin)),
) -> Any:
    return actor.session.scalars(
        select(AuditLog)
        .where(AuditLog.org_id == actor.org_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    ).all()
