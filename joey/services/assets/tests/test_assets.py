"""Joey Saade | Asset Management | Sprint II pytest suite.

Unit tests check the asset validation rules and request models in isolation. API tests drive the FastAPI app
through TestClient against a disposable database (see conftest.py) to check business rules, the role matrix,
history records, audit events, error codes and edge cases.
"""
import json
import sqlite3

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

import joey_testkit as testkit
from joey import assets
from joey.common import PREFIX, db


def url(path):
    return f"{PREFIX}{path}"


def audit_actions():
    with db() as conn:
        return [json.loads(row[0])["action"] for row in conn.execute("SELECT payload_json FROM outbox WHERE destination='audit' ORDER BY id")]


def history_rows(asset_id):
    with db() as conn:
        return conn.execute("SELECT * FROM asset_history WHERE original_asset_id=? ORDER BY id", (asset_id,)).fetchall()


# ---------------------------------------------------------------- unit tests: validation rules

@pytest.mark.parametrize("ip", ["10.0.0.1", "0.0.0.0", "255.255.255.255", "::1", "2001:db8::10"])
def test_validate_accepts_ipv4_and_ipv6(database, ip):
    with TestClient(assets.app):
        with db() as conn:
            assets.validate({"ip_address": ip}, conn)


@pytest.mark.parametrize("fields, message", [
    ({"ip_address": "256.0.0.1"}, "Invalid IP address"),
    ({"ip_address": "10.0.0"}, "Invalid IP address"),
    ({"ip_address": "server-01"}, "Invalid IP address"),
    ({"type": "Printer"}, "Invalid asset type"),
    ({"type": "server"}, "Invalid asset type"),          # values are case-sensitive
    ({"criticality": "Severe"}, "Invalid criticality"),
    ({"status": "Retired"}, "Invalid asset status"),
    ({"owner_id": 999}, "Owner does not exist"),
])
def test_validate_rejects_invalid_fields(database, fields, message):
    with TestClient(assets.app):
        with db() as conn, pytest.raises(HTTPException) as caught:
            assets.validate(fields, conn)
    assert caught.value.status_code == 400 and caught.value.detail == message


@pytest.mark.parametrize("value", assets.ASSET_TYPES)
def test_every_documented_asset_type_is_accepted(database, value):
    with TestClient(assets.app):
        with db() as conn:
            assets.validate({"type": value}, conn)


@pytest.mark.parametrize("field, value", [("name", ""), ("name", "x" * 201), ("department", ""), ("location", "x" * 201)])
def test_create_model_length_limits(asset_body, field, value):
    with pytest.raises(ValidationError):
        assets.AssetCreate(**{**asset_body, field: value})


def test_create_model_defaults_and_forbids_extra_fields(asset_body):
    assert assets.AssetCreate(**asset_body).status == "Active"
    assert assets.AssetCreate(**{**asset_body, "name": "x" * 200}).name == "x" * 200
    with pytest.raises(ValidationError):
        assets.AssetCreate(**asset_body, serial_number="ABC")
    with pytest.raises(ValidationError):
        assets.AssetUpdate(id=5)


# ---------------------------------------------------------------- create

def test_administrator_creates_asset_with_history_and_audit(client, people, asset_body):
    response = client.post(url("/assets"), headers=people["admin"]["headers"], json=asset_body)
    assert response.status_code == 201, response.text
    asset = response.json()
    assert asset["status"] == "Active" and asset["created_at"] == asset["updated_at"]
    assert {k: asset[k] for k in asset_body} == asset_body
    [row] = history_rows(asset["id"])
    assert row["action"] == "create" and row["before_json"] == "null" and row["changed_by"] == people["admin"]["id"]
    assert audit_actions() == ["asset_created"]


@pytest.mark.parametrize("role", ["analyst", "auditor", "employee"])
def test_only_administrators_create_assets(client, people, asset_body, role):
    assert client.post(url("/assets"), headers=people[role]["headers"], json=asset_body).status_code == 403
    assert testkit.count("SELECT COUNT(*) FROM assets") == 0


@pytest.mark.parametrize("change, message", [
    ({"ip_address": "not-an-ip"}, "Invalid IP address"),
    ({"type": "Toaster"}, "Invalid asset type"),
    ({"criticality": "Extreme"}, "Invalid criticality"),
    ({"status": "Lost"}, "Invalid asset status"),
    ({"owner_id": 4242}, "Owner does not exist"),
])
def test_create_rejects_invalid_values_with_400(client, people, asset_body, change, message):
    response = client.post(url("/assets"), headers=people["admin"]["headers"], json={**asset_body, **change})
    assert response.status_code == 400
    assert response.json() == {"status": "error", "message": message}
    assert testkit.count("SELECT COUNT(*) FROM assets") == 0


@pytest.mark.parametrize("missing", ["name", "type", "ip_address", "department", "owner_id", "location", "criticality"])
def test_create_missing_required_field_is_400(client, people, asset_body, missing):
    body = {k: v for k, v in asset_body.items() if k != missing}
    response = client.post(url("/assets"), headers=people["admin"]["headers"], json=body)
    assert response.status_code == 400
    assert response.json()["errors"][0]["field"] == f"body.{missing}"


def test_create_with_wrong_owner_type_is_400(client, people, asset_body):
    assert client.post(url("/assets"), headers=people["admin"]["headers"], json={**asset_body, "owner_id": "employee"}).status_code == 400


def test_create_without_token_is_401(client, asset_body):
    response = client.post(url("/assets"), json=asset_body)
    assert response.status_code == 401 and response.json()["message"] == "Missing bearer token"


def test_operating_system_is_optional(client, people, asset_body):
    body = {k: v for k, v in asset_body.items() if k != "operating_system"}
    response = client.post(url("/assets"), headers=people["admin"]["headers"], json=body)
    assert response.status_code == 201 and response.json()["operating_system"] is None


# ---------------------------------------------------------------- read and search

@pytest.mark.parametrize("role, expected", [("admin", 200), ("auditor", 200), ("analyst", 403), ("employee", 403)])
def test_list_assets_role_matrix(client, people, make_asset, role, expected):
    make_asset()
    response = client.get(url("/assets"), headers=people[role]["headers"])
    assert response.status_code == expected
    if expected == 200:
        assert isinstance(response.json(), list) and len(response.json()) == 1   # Karl's Reports reads this plain list


def test_list_assets_empty(client, people):
    assert client.get(url("/assets"), headers=people["admin"]["headers"]).json() == []


@pytest.mark.parametrize("role, expected", [("admin", 200), ("analyst", 200), ("auditor", 200), ("employee", 403)])
def test_get_asset_role_matrix(client, people, make_asset, role, expected):
    asset = make_asset()
    assert client.get(url(f"/assets/{asset['id']}"), headers=people[role]["headers"]).status_code == expected


def test_get_missing_asset_is_404(client, people):
    response = client.get(url("/assets/9999"), headers=people["admin"]["headers"])
    assert response.status_code == 404 and response.json()["message"] == "Asset not found"


def test_get_asset_with_non_numeric_id_is_400(client, people):
    assert client.get(url("/assets/abc"), headers=people["admin"]["headers"]).status_code == 400


@pytest.fixture
def inventory(make_asset):
    return [
        make_asset(name="Mail Server", type="Server", ip_address="10.0.0.10", department="IT", criticality="High"),
        make_asset(name="Payroll DB", type="Database", ip_address="10.0.0.20", department="Finance", criticality="Critical"),
        make_asset(name="Reception PC", type="Workstation", ip_address="10.0.1.5", department="Admin", criticality="Low"),
    ]


@pytest.mark.parametrize("query, names", [
    ("", ["Mail Server", "Payroll DB", "Reception PC"]),
    ("?name=server", ["Mail Server"]),                        # partial, case-insensitive name match
    ("?name=R", ["Mail Server", "Payroll DB", "Reception PC"]),   # "R" matches "r" in all three names
    ("?type=Database", ["Payroll DB"]),
    ("?ip_address=10.0.1.5", ["Reception PC"]),
    ("?department=Finance", ["Payroll DB"]),
    ("?criticality=Low", ["Reception PC"]),
    ("?type=Server&department=Finance", []),                  # filters combine with AND
    ("?name=nothing-matches", []),
])
def test_search_filters(client, people, inventory, query, names):
    response = client.get(url(f"/assets/search{query}"), headers=people["analyst"]["headers"])
    assert response.status_code == 200
    assert [a["name"] for a in response.json()] == names


def test_search_name_wildcards_are_treated_as_text_by_binding(client, people, inventory):
    # The value is bound as a parameter, so SQL text in it cannot change the query.
    response = client.get(url("/assets/search"), params={"name": "' OR 1=1 --"}, headers=people["admin"]["headers"])
    assert response.status_code == 200 and response.json() == []


@pytest.mark.parametrize("role, expected", [("admin", 200), ("analyst", 200), ("auditor", 200), ("employee", 403)])
def test_search_role_matrix(client, people, role, expected):
    assert client.get(url("/assets/search"), headers=people[role]["headers"]).status_code == expected


# ---------------------------------------------------------------- update

def test_update_records_before_and_after_history(client, people, make_asset):
    asset = make_asset()
    response = client.put(url(f"/assets/{asset['id']}"), headers=people["admin"]["headers"], json={"status": "Under Maintenance", "location": "Lab 2"})
    assert response.status_code == 200
    assert response.json()["status"] == "Under Maintenance" and response.json()["location"] == "Lab 2"
    _, update = history_rows(asset["id"])
    assert update["action"] == "update"
    assert json.loads(update["before_json"])["status"] == "Active"
    assert json.loads(update["after_json"])["status"] == "Under Maintenance"
    assert audit_actions()[-1] == "asset_updated"


def test_update_can_clear_operating_system(client, people, make_asset):
    asset = make_asset()
    response = client.put(url(f"/assets/{asset['id']}"), headers=people["admin"]["headers"], json={"operating_system": None})
    assert response.status_code == 200 and response.json()["operating_system"] is None


@pytest.mark.parametrize("body", [{}, {"name": None}, {"criticality": None}, {"ip_address": "999.1.1.1"}, {"owner_id": 4242}, {"id": 7}])
def test_update_rejects_empty_null_or_invalid_fields(client, people, make_asset, body):
    asset = make_asset()
    assert client.put(url(f"/assets/{asset['id']}"), headers=people["admin"]["headers"], json=body).status_code == 400
    assert len(history_rows(asset["id"])) == 1


@pytest.mark.parametrize("role", ["analyst", "auditor", "employee"])
def test_only_administrators_update_assets(client, people, make_asset, role):
    asset = make_asset()
    assert client.put(url(f"/assets/{asset['id']}"), headers=people[role]["headers"], json={"status": "Inactive"}).status_code == 403


def test_update_missing_asset_is_404(client, people):
    assert client.put(url("/assets/9999"), headers=people["admin"]["headers"], json={"status": "Inactive"}).status_code == 404


def test_update_owner_to_another_existing_user(client, people, make_asset):
    asset = make_asset()
    response = client.put(url(f"/assets/{asset['id']}"), headers=people["admin"]["headers"], json={"owner_id": people["analyst"]["id"]})
    assert response.status_code == 200 and response.json()["owner_id"] == people["analyst"]["id"]


# ---------------------------------------------------------------- delete and history

def test_delete_keeps_history_after_the_asset_is_gone(client, people, make_asset):
    asset = make_asset()
    response = client.delete(url(f"/assets/{asset['id']}"), headers=people["admin"]["headers"])
    assert response.status_code == 200 and response.json() == {"message": "Asset deleted"}
    assert client.get(url(f"/assets/{asset['id']}"), headers=people["admin"]["headers"]).status_code == 404
    rows = history_rows(asset["id"])
    assert [r["action"] for r in rows] == ["create", "delete"]
    assert all(r["asset_id"] is None for r in rows)              # FK set to NULL, original id kept
    assert audit_actions()[-1] == "asset_deleted"


@pytest.mark.parametrize("role", ["analyst", "auditor", "employee"])
def test_only_administrators_delete_assets(client, people, make_asset, role):
    asset = make_asset()
    assert client.delete(url(f"/assets/{asset['id']}"), headers=people[role]["headers"]).status_code == 403
    assert testkit.count("SELECT COUNT(*) FROM assets") == 1


def test_delete_missing_asset_is_404(client, people):
    assert client.delete(url("/assets/9999"), headers=people["admin"]["headers"]).status_code == 404


def test_delete_referenced_asset_is_409_and_rolls_back(client, people, make_asset):
    asset = make_asset()
    with db() as conn:   # another service's table referencing the asset with a restrictive foreign key
        conn.execute("CREATE TABLE incident_refs(id INTEGER PRIMARY KEY, asset_id INTEGER REFERENCES assets(id) ON DELETE RESTRICT)")
        conn.execute("INSERT INTO incident_refs(asset_id) VALUES(?)", (asset["id"],))
    response = client.delete(url(f"/assets/{asset['id']}"), headers=people["admin"]["headers"])
    assert response.status_code == 409
    assert testkit.count("SELECT COUNT(*) FROM assets") == 1
    assert [r["action"] for r in history_rows(asset["id"])] == ["create"]   # the delete history row was rolled back


@pytest.mark.parametrize("role, expected", [("admin", 200), ("auditor", 200), ("analyst", 403), ("employee", 403)])
def test_history_role_matrix(client, people, make_asset, role, expected):
    asset = make_asset()
    assert client.get(url(f"/assets/{asset['id']}/history"), headers=people[role]["headers"]).status_code == expected


def test_history_of_unknown_asset_is_empty_list(client, people):
    assert client.get(url("/assets/9999/history"), headers=people["admin"]["headers"]).json() == []


def test_database_check_constraint_backs_up_the_api(client, people):
    with db() as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO assets(name,type,ip_address,department,owner_id,location,criticality,status,created_at,updated_at) "
                     "VALUES('X','Server','10.0.0.1','IT',?,'Lab','Severe','Active','t','t')", (people["admin"]["id"],))


# ---------------------------------------------------------------- 503 vs 500 (requirement 5)

def test_unreachable_database_gives_503_with_retry_after(database, monkeypatch, tmp_path):
    # A real failure: after startup the database path points at a directory, which SQLite cannot open.
    with TestClient(assets.app, raise_server_exceptions=False) as test_client:
        admin = testkit.add_user("admin", "Security Administrator")
        monkeypatch.setenv("DATABASE_PATH", str(tmp_path))
        response = test_client.get(url("/assets"), headers=admin["headers"])
    assert response.status_code == 503 and response.headers["retry-after"] == "5"
    assert response.json() == {"status": "error", "message": "Service temporarily unavailable, please retry later"}


def test_schema_fault_stays_a_generic_500(database, monkeypatch):
    with TestClient(assets.app, raise_server_exceptions=False) as test_client:
        admin = testkit.add_user("admin", "Security Administrator")

        def broken_db():
            raise sqlite3.OperationalError("no such column: secret_column")

        monkeypatch.setattr(assets, "db", broken_db)
        response = test_client.get(url("/assets"), headers=admin["headers"])
    assert response.status_code == 500 and "retry-after" not in response.headers
    assert response.json() == {"status": "error", "message": "Internal server error"} and "secret" not in response.text
