"""Kulüp ekibi ve davetler: yetki, yalıtım, veli ↔ sporcu bağı, davetin ömrü ve kabulü."""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from performetre_api.db import get_engine
from performetre_api.models import Athlete, Guardianship, Invitation, Membership

from .conftest import PASSWORD, audit_actions, login, make_club, make_user, owner_session

NEW_PASSWORD = "Blue-Lantern-River-7"


def make_athlete(club, first="Ali", last="Demo") -> uuid.UUID:
    db = owner_session()
    try:
        a = Athlete(club_id=club.id, first_name=first, last_name=last, sex="male")
        db.add(a)
        db.commit()
        return a.id
    finally:
        db.close()


def links(user_id) -> set[uuid.UUID]:
    db = owner_session()
    try:
        return set(db.scalars(select(Guardianship.athlete_id).where(Guardianship.user_id == user_id)))
    finally:
        db.close()


@pytest.fixture
def club():
    return make_club()


@pytest.fixture
def boss(client, club) -> TestClient:
    make_user("boss@example.org", memberships=[(club, "club_admin")])
    return login(client, "boss@example.org")


@pytest.fixture
def guest(app):
    with TestClient(app, base_url="http://testserver") as c:
        yield c


def invite(boss, club, email="yeni@example.org", role="coach", **extra):
    return boss.post(f"/api/v1/clubs/{club.id}/invitations", json={"email": email, "role": role, **extra})


def register(guest, token, **extra):
    return guest.post("/api/v1/invitations/register",
                      json={"token": token, "full_name": "Derya Su", "password": NEW_PASSWORD, **extra})


# ── Yetki ──────────────────────────────────────────────────────────────────


def _endpoints(club_id):
    x = uuid.uuid4()
    base = f"/api/v1/clubs/{club_id}"
    return [("GET", f"{base}/members", None), ("PATCH", f"{base}/members/{x}", {"role": "coach"}),
            ("DELETE", f"{base}/members/{x}", None), ("GET", f"{base}/invitations", None),
            ("POST", f"{base}/invitations", {"email": "x@example.org", "role": "coach"}),
            ("POST", f"{base}/invitations/{x}/renew", None), ("DELETE", f"{base}/invitations/{x}", None)]


@pytest.mark.parametrize("role", ["coach", "parent"])
def test_only_club_admin(client, club, role):
    make_user("u@example.org", memberships=[(club, role)])
    login(client, "u@example.org")
    for method, path, body in _endpoints(club.id):
        assert client.request(method, path, json=body).status_code == 403, path


def test_admin_of_another_club_denied(boss):
    other = make_club("kulup-b", "Kulüp B")
    for method, path, body in _endpoints(other.id):
        assert boss.request(method, path, json=body).status_code == 403, path


def test_cannot_touch_other_clubs_member_or_invitation_through_own_club(boss, club, app):
    other = make_club("kulup-b", "Kulüp B")
    stranger = make_user("s@example.org", memberships=[(other, "coach")])
    make_user("b@example.org", memberships=[(other, "club_admin")])
    with TestClient(app) as c:
        login(c, "b@example.org")
        inv = invite(c, other).json()["invitation"]["id"]
    base = f"/api/v1/clubs/{club.id}"
    assert boss.patch(f"{base}/members/{stranger.id}", json={"role": "parent"}).status_code == 404
    assert boss.delete(f"{base}/members/{stranger.id}").status_code == 404
    assert boss.post(f"{base}/invitations/{inv}/renew").status_code == 404
    assert boss.delete(f"{base}/invitations/{inv}").status_code == 404
    assert [m["email"] for m in boss.get(f"{base}/members").json()] == ["boss@example.org"]


# ── Üyeler ─────────────────────────────────────────────────────────────────


def test_parent_links_replace_and_clear_with_role(boss, club):
    a, b = make_athlete(club), make_athlete(club, "Ece")
    p = make_user("p@example.org", memberships=[(club, "parent")])
    url = f"/api/v1/clubs/{club.id}/members/{p.id}"
    r = boss.patch(url, json={"athlete_ids": [str(a), str(a)]})
    assert r.status_code == 200 and [x["first_name"] for x in r.json()["athletes"]] == ["Ali"]
    boss.patch(url, json={"athlete_ids": [str(b), str(a)]})
    assert links(p.id) == {a, b}
    # Yalnız rol yok: bağlar değişmez.
    boss.patch(url, json={})
    assert links(p.id) == {a, b}
    assert boss.patch(url, json={"role": "coach", "athlete_ids": [str(a)]}).status_code == 422
    r = boss.patch(url, json={"role": "coach"})
    assert r.json()["role"] == "coach" and r.json()["athletes"] == [] and links(p.id) == set()


def test_cannot_link_athlete_of_another_club(boss, club):
    foreign = make_athlete(make_club("kulup-b", "Kulüp B"))
    p = make_user("p@example.org", memberships=[(club, "parent")])
    r = boss.patch(f"/api/v1/clubs/{club.id}/members/{p.id}", json={"athlete_ids": [str(foreign)]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "team.unknown_athlete"
    r = invite(boss, club, role="parent", athlete_ids=[str(foreign)])
    assert r.status_code == 422 and links(p.id) == set()


def test_linked_parent_sees_only_own_child(boss, club, guest):
    a = make_athlete(club)
    make_athlete(club, "Ece")
    p = make_user("p@example.org", memberships=[(club, "parent")])
    boss.patch(f"/api/v1/clubs/{club.id}/members/{p.id}", json={"athlete_ids": [str(a)]})
    login(guest, "p@example.org")
    r = guest.get(f"/api/v1/clubs/{club.id}/athletes")
    assert [x["id"] for x in r.json()["items"]] == [str(a)]


def test_self_protection_and_removal(boss, club, guest):
    me = next(m for m in boss.get(f"/api/v1/clubs/{club.id}/members").json() if m["is_self"])
    url = f"/api/v1/clubs/{club.id}/members/"
    assert boss.patch(url + me["user_id"], json={"role": "coach"}).status_code == 409
    assert boss.delete(url + me["user_id"]).status_code == 409
    c = make_user("c@example.org", memberships=[(club, "coach")])
    login(guest, "c@example.org")
    assert guest.get(f"/api/v1/clubs/{club.id}/athletes").status_code == 200
    assert boss.delete(url + str(c.id)).status_code == 204
    assert guest.get(f"/api/v1/clubs/{club.id}/athletes").status_code == 403
    assert guest.get("/api/v1/auth/me").status_code == 200


def test_admin_membership_change_drops_stale_links(client, club):
    a = make_athlete(club)
    p = make_user("p@example.org", memberships=[(club, "parent")])
    make_user("root@example.org", superadmin=True)
    login(client, "root@example.org")
    client.patch(f"/api/v1/clubs/{club.id}/members/{p.id}", json={"athlete_ids": [str(a)]})
    assert links(p.id) == {a}
    r = client.put(f"/api/v1/admin/users/{p.id}/memberships", json={"memberships": []})
    assert r.status_code == 200, r.text
    assert links(p.id) == set()


# ── Davet ──────────────────────────────────────────────────────────────────


def test_invite_register_full_flow(boss, club, guest):
    a = make_athlete(club)
    r = invite(boss, club, "Veli@Example.org", "parent", athlete_ids=[str(a)], locale="de")
    assert r.status_code == 201, r.text
    token, inv = r.json()["token"], r.json()["invitation"]
    assert inv["email"] == "veli@example.org" and inv["athletes"][0]["first_name"] == "Ali"
    with get_engine().connect() as con:
        stored = con.execute(text("SELECT token_hash, details::text FROM invitations, audit_events "
                                  "WHERE action = 'club.invite_create'")).one()
    assert token.encode() not in bytes(stored[0]) and token not in stored[1]

    p = guest.post("/api/v1/invitations/preview", json={"token": token}).json()
    assert p["club_name"] == club.name and p["role"] == "parent" and p["account_exists"] is False
    r = register(guest, token, preferred_locale="de")
    assert r.status_code == 201, r.text
    assert r.json()["user"]["memberships"][0]["role"] == "parent" and r.json()["token"] is None
    assert [x["id"] for x in guest.get(f"/api/v1/clubs/{club.id}/athletes").json()["items"]] == [str(a)]
    # Tek kullanımlık.
    assert register(guest, token).json()["error"]["code"] == "invitations.invalid"
    assert boss.get(f"/api/v1/clubs/{club.id}/invitations").json() == []
    assert "club.invite_accept" in audit_actions("success")


def test_register_enforces_password_policy_and_keeps_invitation(boss, club, guest):
    token = invite(boss, club).json()["token"]
    r = register(guest, token, password="short")
    assert r.status_code == 422 and r.json()["error"]["details"]["fields"][0]["field"] == "password"
    assert register(guest, token).status_code == 201


def test_existing_account_must_sign_in_as_invited_address(boss, club, guest):
    make_user("yeni@example.org")
    make_user("baska@example.org")
    token = invite(boss, club).json()["token"]
    assert guest.post("/api/v1/invitations/preview", json={"token": token}).json()["account_exists"] is True
    # Bağlantıyı bilen kişi hesabın parolasını değiştiremez, oturumsuz üyelik ekleyemez.
    assert register(guest, token).json()["error"]["code"] == "invitations.account_exists"
    assert guest.post("/api/v1/invitations/accept", json={"token": token}).status_code == 401
    login(guest, "baska@example.org")
    r = guest.post("/api/v1/invitations/accept", json={"token": token})
    assert r.status_code == 403 and r.json()["error"]["code"] == "invitations.other_account"
    guest.cookies.clear()
    login(guest, "yeni@example.org", PASSWORD)
    r = guest.post("/api/v1/invitations/accept", json={"token": token})
    assert r.status_code == 200 and r.json()["memberships"][0]["club"]["name"] == club.name


@pytest.mark.parametrize("sql", [
    "UPDATE invitations SET expires_at = now() - interval '1 second'",
    "UPDATE invitations SET revoked_at = now()",
    "UPDATE clubs SET archived_at = now()",
])
def test_dead_invitations_look_the_same(boss, club, guest, sql):
    token = invite(boss, club).json()["token"]
    with get_engine().begin() as con:
        con.execute(text(sql))
    for r in (guest.post("/api/v1/invitations/preview", json={"token": token}), register(guest, token)):
        assert r.status_code == 404 and r.json()["error"]["code"] == "invitations.invalid"


def test_duplicate_renew_revoke(boss, club, guest):
    first = invite(boss, club).json()
    assert invite(boss, club).json()["error"]["code"] == "team.already_invited"
    assert invite(boss, club, "boss@example.org").json()["error"]["code"] == "team.already_member"
    url = f"/api/v1/clubs/{club.id}/invitations/{first['invitation']['id']}"
    renewed = boss.post(f"{url}/renew").json()["token"]
    assert guest.post("/api/v1/invitations/preview", json={"token": first["token"]}).status_code == 404
    assert guest.post("/api/v1/invitations/preview", json={"token": renewed}).status_code == 200
    assert boss.delete(url).status_code == 204
    assert guest.post("/api/v1/invitations/preview", json={"token": renewed}).status_code == 404
    assert invite(boss, club).status_code == 201


def test_expired_invitation_can_be_sent_again(boss, club):
    invite(boss, club)
    with get_engine().begin() as con:
        con.execute(text("UPDATE invitations SET expires_at = now() - interval '1 day'"))
    assert boss.get(f"/api/v1/clubs/{club.id}/invitations").json()[0]["expired"] is True
    assert invite(boss, club).status_code == 201


def test_removed_admin_loses_pending_invitations(client, club, guest):
    boss2 = make_user("boss2@example.org", memberships=[(club, "club_admin")])
    make_user("root@example.org", superadmin=True)
    login(guest, "boss2@example.org")
    token = invite(guest, club, role="club_admin").json()["token"]
    login(client, "root@example.org")
    assert client.delete(f"/api/v1/clubs/{club.id}/members/{boss2.id}").status_code == 204
    assert client.post("/api/v1/invitations/preview", json={"token": token}).status_code == 404


@pytest.mark.parametrize("how", ["deactivate", "drop_membership", "demote_in_club"])
def test_former_admin_invitation_links_die(client, club, guest, how):
    boss2 = make_user("boss2@example.org", memberships=[(club, "club_admin")])
    make_user("root@example.org", superadmin=True)
    login(guest, "boss2@example.org")
    token = invite(guest, club, role="club_admin").json()["token"]
    login(client, "root@example.org")
    r = {
        "deactivate": lambda: client.patch(f"/api/v1/admin/users/{boss2.id}", json={"is_active": False}),
        "drop_membership": lambda: client.put(f"/api/v1/admin/users/{boss2.id}/memberships", json={"memberships": []}),
        "demote_in_club": lambda: client.patch(f"/api/v1/clubs/{club.id}/members/{boss2.id}", json={"role": "coach"}),
    }[how]()
    assert r.status_code == 200, r.text
    assert client.post("/api/v1/invitations/preview", json={"token": token}).status_code == 404


def test_foreign_origin_rejected(boss, club, guest):
    token = invite(boss, club).json()["token"]
    for path in ("preview", "register"):
        r = guest.post(f"/api/v1/invitations/{path}", headers={"Origin": "https://evil.example"},
                       json={"token": token, "full_name": "X Y", "password": NEW_PASSWORD}
                       if path == "register" else {"token": token})
        assert r.status_code == 403


def test_deleted_athlete_is_skipped_on_accept(boss, club, guest):
    a = make_athlete(club)
    token = invite(boss, club, role="parent", athlete_ids=[str(a)]).json()["token"]
    db = owner_session()
    db.execute(text("DELETE FROM athletes"))
    db.commit()
    db.close()
    assert register(guest, token).status_code == 201
    db = owner_session()
    assert db.scalar(select(Membership.role).where(Membership.role == "parent")) == "parent"
    assert db.scalar(select(Invitation.accepted_at)) is not None
    db.close()
