from enum import StrEnum


class Role(StrEnum):
    owner = "owner"
    admin = "admin"
    researcher = "researcher"
    viewer = "viewer"


_RANK = {Role.viewer: 0, Role.researcher: 1, Role.admin: 2, Role.owner: 3}


def at_least(role: Role, minimum: Role) -> bool:
    return _RANK[role] >= _RANK[minimum]


def can_manage(actor: Role, *roles: Role) -> bool:
    """Owners manage everyone. Admins manage only researchers and viewers."""
    if actor == Role.owner:
        return True
    return actor == Role.admin and all(r in (Role.researcher, Role.viewer) for r in roles)
