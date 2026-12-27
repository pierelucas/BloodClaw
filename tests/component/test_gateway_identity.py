"""Component tests for persistent principals and canonical owner scopes."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from bloodclaw.gateway.identity import IdentityError, PrincipalRegistry
from bloodclaw.policy.engine import Principal as PolicyPrincipal
from bloodclaw.storage.worker import (
    PrincipalRef,
    SessionKey,
    SessionRecord,
    Storage,
    StorageError,
)


class PrincipalRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.storage = Storage(Path(self._tmp.name) / "identity.sqlite")
        self.storage.open()
        self.addCleanup(self.storage.close)
        self.registry = PrincipalRegistry(self.storage)

    def _ensure_owner(self, subject: str = "owner-a") -> str:
        owner_scope = self.registry.make_owner_scope(subject, "local")
        return self.registry.ensure_owner(
            subject, "cli", owner_scope, created_at=1
        ).principal_id

    def test_owner_scope_canonical_json_and_collision_resistance(self) -> None:
        first = self.registry.make_owner_scope("a:b", "c")
        second = self.registry.make_owner_scope("a", "b:c")

        self.assertEqual(first, 'v1:["a:b","c"]')
        self.assertNotEqual(first, second)
        self.assertEqual(self.registry.validate_owner_scope(first), ("a:b", "c"))
        self.assertEqual(self.registry.validate_owner_scope(second), ("a", "b:c"))
        unicode_scope = self.registry.make_owner_scope("ä", "agent")
        self.assertIn("ä", unicode_scope)
        self.assertEqual(
            self.registry.validate_owner_scope(unicode_scope), ("ä", "agent")
        )

    def test_invalid_owner_scope_rejected(self) -> None:
        long_value = "x" * 129
        invalid_values = [
            "owner:agent",
            "v1:not-json",
            "v1:[]",
            'v1:["a"]',
            'v1:["a","b","c"]',
            'v1:["a", "b"]',
            'v1:["\\u0061","b"]',
            'v1:["","b"]',
            'v1:["a",""]',
            'v1:["a",1]',
            f'v1:["{long_value}","b"]',
            'v1:["a\\n","b"]',
            'v1:[" a","b"]',
            'v1:["a ","b"]',
            'v1:["a\\u200b","b"]',
        ]
        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaises(IdentityError) as ctx:
                    self.registry.validate_owner_scope(value)
                self.assertEqual(str(ctx.exception), "invalid_owner_scope")

        for owner, agent in [
            ("", "agent"),
            (" ", "agent"),
            (long_value, "agent"),
            (" owner", "agent"),
            ("owner ", "agent"),
            ("own\u200ber", "agent"),
        ]:
            with self.subTest(owner=owner, agent=agent):
                with self.assertRaises(IdentityError) as ctx:
                    self.registry.make_owner_scope(owner, agent)
                self.assertEqual(str(ctx.exception), "invalid_owner_scope")

    def test_ensure_get_duplicate_and_policy_projection(self) -> None:
        owner_scope = self.registry.make_owner_scope("owner-a", "local")
        principal = self.registry.ensure_owner(
            "owner-a", "cli", owner_scope, created_at=1
        )

        self.assertEqual(self.registry.get(principal.principal_id), principal)
        projected = self.registry.to_policy_principal(principal)
        self.assertEqual(
            projected,
            PolicyPrincipal(subject="owner-a", role="owner", channel="cli"),
        )
        self.assertFalse(hasattr(projected, "principal_id"))
        self.assertFalse(hasattr(projected, "owner_scope"))

        with self.assertRaises(IdentityError) as ctx:
            self.registry.ensure_owner("owner-a", "cli", owner_scope, created_at=2)
        self.assertEqual(str(ctx.exception), "duplicate_principal")
        self.assertEqual(self.storage.count_principals("cli"), 1)

    def test_subject_must_match_scope_owner(self) -> None:
        owner_scope = self.registry.make_owner_scope("owner-a", "local")
        with self.assertRaises(IdentityError) as ctx:
            self.registry.ensure_owner("owner-b", "cli", owner_scope, created_at=1)
        self.assertEqual(str(ctx.exception), "scope_denied")
        self.assertEqual(self.storage.count_principals("cli"), 0)

    def test_unknown_and_revoked_principal_rejected(self) -> None:
        with self.assertRaises(IdentityError) as unknown_ctx:
            self.registry.get("missing")
        self.assertEqual(str(unknown_ctx.exception), "unknown_principal")

        principal_id = self._ensure_owner()
        self.registry.revoke(principal_id, revoked_at=2)
        with self.assertRaises(IdentityError) as revoked_ctx:
            self.registry.get(principal_id)
        self.assertEqual(str(revoked_ctx.exception), "principal_revoked")
        with self.assertRaises(IdentityError) as repeat_ctx:
            self.registry.revoke(principal_id, revoked_at=3)
        self.assertEqual(str(repeat_ctx.exception), "principal_revoked")

    def test_scope_mismatch_denied(self) -> None:
        owner_a_id = self._ensure_owner("owner-a")
        owner_b_id = self._ensure_owner("owner-b")
        owner_a = self.registry.get(owner_a_id)
        owner_b = self.registry.get(owner_b_id)
        key = SessionKey(account="a", channel="cli", conversation="c")
        session = self.storage.ensure_session(key, owner_a, created_at=1)

        self.registry.authorize_scope(owner_a, session)
        with self.assertRaises(IdentityError) as ctx:
            self.registry.authorize_scope(owner_b, session)
        self.assertEqual(str(ctx.exception), "scope_denied")
        forged = SessionRecord(
            session_id="sess-forged",
            key=key,
            session_type=session.session_type,
            parent_session_id=session.parent_session_id,
            provenance=session.provenance,
            owner_principal=session.owner_principal,
            created_at=session.created_at,
            updated_at=session.updated_at,
        )
        with self.assertRaises(StorageError) as forged_ctx:
            self.registry.authorize_scope(owner_a, forged)
        self.assertEqual(str(forged_ctx.exception), "invalid_session")
        altered = SessionRecord(
            session_id=session.session_id,
            key=SessionKey(account="altered", channel="cli", conversation="c"),
            session_type=session.session_type,
            parent_session_id=session.parent_session_id,
            provenance=session.provenance,
            owner_principal=session.owner_principal,
            created_at=session.created_at,
            updated_at=session.updated_at,
        )
        with self.assertRaises(IdentityError) as altered_ctx:
            self.registry.authorize_scope(owner_a, altered)
        self.assertEqual(str(altered_ctx.exception), "scope_denied")

    def test_local_owner_restart_reuse_and_foreign_uid_denied(self) -> None:
        first = self.registry.initialize_local_owner(uid=1000, created_at=1)
        restarted = self.registry.resolve_local_owner(uid=1000)

        self.assertEqual(restarted, first)
        self.assertEqual(self.storage.count_principals("cli"), 1)
        with self.assertRaises(IdentityError) as foreign_ctx:
            self.registry.resolve_local_owner(uid=1001)
        self.assertEqual(str(foreign_ctx.exception), "scope_denied")
        self.assertEqual(self.storage.count_principals("cli"), 1)

    def test_lookup_without_initialization_creates_nothing(self) -> None:
        with self.assertRaises(IdentityError) as ctx:
            self.registry.resolve_local_owner(uid=1000)
        self.assertEqual(str(ctx.exception), "uninitialized")
        self.assertEqual(self.storage.count_principals("cli"), 0)

        created = self.registry.initialize_local_owner(uid=1000, created_at=1)
        self.assertEqual(self.registry.resolve_local_owner(uid=1000), created)
        self.assertEqual(self.storage.count_principals("cli"), 1)

    def test_revoked_local_owner_blocks_start(self) -> None:
        principal = self.registry.initialize_local_owner(uid=1000, created_at=1)
        self.registry.revoke(principal.principal_id, revoked_at=2)

        with self.assertRaises(IdentityError) as ctx:
            self.registry.resolve_local_owner(uid=1000)
        self.assertEqual(str(ctx.exception), "principal_revoked")
        self.assertEqual(self.storage.count_principals("cli"), 1)

    def test_ambiguous_local_registry_blocks_start(self) -> None:
        self.registry.initialize_local_owner(uid=1000, created_at=1)
        self._ensure_owner("another-owner")

        with self.assertRaises(IdentityError) as ctx:
            self.registry.resolve_local_owner(uid=1000)
        self.assertEqual(str(ctx.exception), "ambiguous_principal")
        self.assertEqual(self.storage.count_principals("cli"), 2)

    def test_non_owner_binding_is_not_reused(self) -> None:
        owner_scope = self.registry.make_owner_scope("uid:1000", "local")
        self.storage.insert_principal(
            PrincipalRef(
                principal_id="agent-local",
                subject="uid:1000",
                role="agent",
                channel="cli",
                owner_scope=owner_scope,
            ),
            created_at=1,
        )
        with self.assertRaises(IdentityError) as lookup_ctx:
            self.registry.resolve_local_owner(uid=1000)
        self.assertEqual(str(lookup_ctx.exception), "scope_denied")
        with self.assertRaises(IdentityError) as init_ctx:
            self.registry.initialize_local_owner(uid=1000, created_at=2)
        self.assertEqual(str(init_ctx.exception), "scope_denied")
        self.assertEqual(self.storage.count_principals("cli"), 1)

    def test_unrelated_agent_does_not_block_owner_initialization(self) -> None:
        owner_scope = self.registry.make_owner_scope("uid:1000", "local")
        self.storage.insert_principal(
            PrincipalRef(
                principal_id="agent-1",
                subject="agent-1",
                role="agent",
                channel="cli",
                owner_scope=owner_scope,
            ),
            created_at=1,
        )
        owner = self.registry.initialize_local_owner(uid=1000, created_at=2)
        self.assertEqual(owner.role, "owner")
        self.assertEqual(self.storage.count_local_owners("cli"), 1)
        self.assertEqual(self.storage.count_principals("cli"), 2)

    def test_invalid_principal_role_is_not_a_duplicate(self) -> None:
        owner_scope = self.registry.make_owner_scope("owner-a", "local")
        with self.assertRaises(IdentityError) as ctx:
            self.storage.insert_principal(
                PrincipalRef(
                    principal_id="invalid-role",
                    subject="owner-a",
                    role="superuser",
                    channel="cli",
                    owner_scope=owner_scope,
                ),
                created_at=1,
            )
        self.assertEqual(str(ctx.exception), "invalid_principal")
        self.assertEqual(self.storage.count_principals("cli"), 0)

    def test_channel_principal_role_is_accepted(self) -> None:
        owner_scope = self.registry.make_owner_scope("owner-a", "local")
        principal = PrincipalRef(
            principal_id="channel-1",
            subject="channel-1",
            role="channel",
            channel="cli",
            owner_scope=owner_scope,
        )
        self.storage.insert_principal(principal, created_at=1)
        self.assertEqual(self.registry.get(principal.principal_id), principal)

    def test_invalid_uid_rejected_without_insert(self) -> None:
        for uid in (-1, True):
            with self.subTest(uid=uid):
                with self.assertRaises(IdentityError) as ctx:
                    self.registry.initialize_local_owner(uid=uid, created_at=1)
                self.assertEqual(str(ctx.exception), "scope_denied")
        self.assertEqual(self.storage.count_principals("cli"), 0)


if __name__ == "__main__":
    unittest.main()
