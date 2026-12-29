"""Principal registry and canonical local-owner resolution.

The storage worker owns the authoritative rows and scope enforcement. This
module is the only identity-service API; policy principals are projections and
never reconstruct gateway identity.
"""

from __future__ import annotations

import hashlib
import json

from bloodclaw.policy.engine import Principal as PolicyPrincipal
from bloodclaw.storage.worker import (
    IdentityError,
    PrincipalRef,
    SessionRecord,
    Storage,
    validate_identity_component,
)
from bloodclaw.storage.worker import (
    make_owner_scope as _make_owner_scope,
)
from bloodclaw.storage.worker import (
    validate_owner_scope as _validate_owner_scope,
)

__all__ = ["IdentityError", "PrincipalRef", "PrincipalRegistry"]


class PrincipalRegistry:
    """Create, resolve, revoke, and authorize persistent principals."""

    def __init__(self, storage: Storage) -> None:
        self._storage = storage

    @staticmethod
    def make_owner_scope(owner: str, agent: str) -> str:
        """Delegate to the single canonical scope implementation."""
        return _make_owner_scope(owner, agent)

    @staticmethod
    def validate_owner_scope(value: str) -> tuple[str, str]:
        """Delegate to the single canonical scope validator."""
        return _validate_owner_scope(value)

    @staticmethod
    def to_policy_principal(ref: PrincipalRef) -> PolicyPrincipal:
        """Project only subject, role, and channel into the policy leaf type."""
        return PolicyPrincipal(subject=ref.subject, role=ref.role, channel=ref.channel)

    @staticmethod
    def _owner_id(subject: str, channel: str, owner_scope: str) -> str:
        payload = json.dumps(
            [subject, channel, owner_scope],
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        return "principal-" + hashlib.sha256(payload).hexdigest()

    def ensure_owner(
        self, subject: str, channel: str, owner_scope: str, created_at: int
    ) -> PrincipalRef:
        """Create one owner; exact duplicates are rejected, never adopted."""
        owner, _ = self.validate_owner_scope(owner_scope)
        validate_identity_component(subject)
        validate_identity_component(channel)
        if subject != owner:
            raise IdentityError("scope_denied")
        principal = PrincipalRef(
            principal_id=self._owner_id(subject, channel, owner_scope),
            subject=subject,
            role="owner",
            channel=channel,
            owner_scope=owner_scope,
        )
        self._storage.insert_principal(principal, created_at)
        return principal

    def _resolve_local_owner(
        self,
        uid: int,
        created_at: int | None,
        *,
        agent: str,
        channel: str,
    ) -> PrincipalRef:
        if not isinstance(uid, int) or isinstance(uid, bool) or uid < 0:
            raise IdentityError("scope_denied")
        subject = f"uid:{uid}"
        validate_identity_component(subject)
        validate_identity_component(channel)
        owner_scope = self.make_owner_scope(subject, agent)
        existing = self._storage.find_principal(subject, channel, owner_scope)
        count = self._storage.count_local_owners(channel)
        if count == 0:
            if existing is not None:
                raise IdentityError("scope_denied")
            if created_at is None:
                raise IdentityError("uninitialized")
            return self.ensure_owner(subject, channel, owner_scope, created_at)
        if count > 1:
            raise IdentityError("ambiguous_principal")
        if existing is None or existing.role != "owner":
            raise IdentityError("scope_denied")
        return existing

    def resolve_local_owner(
        self,
        uid: int,
        *,
        agent: str = "local",
        channel: str = "cli",
    ) -> PrincipalRef:
        """Look up one exact local owner; never create or adopt an identity."""
        return self._resolve_local_owner(uid, None, agent=agent, channel=channel)

    def initialize_local_owner(
        self,
        uid: int,
        created_at: int,
        *,
        agent: str = "local",
        channel: str = "cli",
    ) -> PrincipalRef:
        """Explicitly create the first local owner or reuse the exact binding."""
        return self._resolve_local_owner(uid, created_at, agent=agent, channel=channel)

    def get(self, principal_id: str) -> PrincipalRef:
        """Return one authoritative principal or fail closed."""
        return self._storage.require_principal(principal_id)

    def revoke(self, principal_id: str, revoked_at: int) -> None:
        """Revoke one existing, currently active principal."""
        self._storage.require_principal(principal_id)
        self._storage.revoke_principal(principal_id, revoked_at)

    def authorize_scope(self, principal: PrincipalRef, session: SessionRecord) -> None:
        """Delegate to the storage's canonical scope enforcement."""
        self._storage.authorize_scope(principal, session)
