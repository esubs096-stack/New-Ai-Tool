"""Tests for SI unit conversion, provenance vocabulary, and RBAC (TC-T0-08, TC-T0-10b)."""

import pytest

from a64.ontology.schemas import DataProvenance, Role, Unit, to_meters
from a64.security.rbac import (
    AuthenticationError,
    AuthorizationError,
    Permission,
    issue_signed_token,
    require_permission,
    verify_signed_token,
)


def test_unit_conversion_precision() -> None:
    assert abs(to_meters(10.0, Unit.FT) - 3.048) <= 1e-9
    assert abs(to_meters(250.0, Unit.MM) - 0.25) <= 1e-9
    assert abs(to_meters(150.0, Unit.CM) - 1.5) <= 1e-9
    assert abs(to_meters(12.0, Unit.IN) - 0.3048) <= 1e-9
    with pytest.raises(ValueError):
        to_meters(-1.0, Unit.M)


def test_provenance_vocabulary_has_exact_11_labels() -> None:
    assert len(list(DataProvenance)) == 11


def test_hmac_token_verification_and_tamper_rejection() -> None:
    secret = "test-secret-key"
    tok = issue_signed_token("alice", Role.EDITOR, secret)
    actor = verify_signed_token(tok, secret)
    assert actor.user_id == "alice"
    assert actor.role == Role.EDITOR

    tampered = tok.replace('"editor"', '"admin"')
    with pytest.raises(AuthenticationError):
        verify_signed_token(tampered, secret)


def test_rbac_enforcement() -> None:
    secret = "test-secret-key"
    viewer = verify_signed_token(issue_signed_token("bob", Role.VIEWER, secret), secret)
    require_permission(viewer, Permission.VIEW)
    with pytest.raises(AuthorizationError):
        require_permission(viewer, Permission.EDIT)
    with pytest.raises(AuthorizationError):
        require_permission(viewer, Permission.APPROVE)
