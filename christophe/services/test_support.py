import importlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from christophe.common import ADMIN, ANALYST, AUDITOR, EMPLOYEE, PREFIX
from joey.common import create_token, db, now


@pytest.fixture
def client(request, tmp_path, monkeypatch):
    monkeypatch.setenv('DATABASE_PATH', str(tmp_path / 'service.db'))
    monkeypatch.setenv('AUTH_SECRET', 'test-auth-secret-with-at-least-32-characters')
    monkeypatch.setenv('SERVICE_AUTH_SECRET', 'test-service-secret-with-at-least-32-characters')
    monkeypatch.setenv('AUDIT_SERVICE_AUTH_SECRET', 'test-audit-secret-with-at-least-32-characters')
    monkeypatch.setattr('christophe.common.deliver_pending', lambda: None)
    module = importlib.import_module('christophe.' + Path(str(request.node.path)).parents[1].name)
    with TestClient(module.app, raise_server_exceptions=False) as connection:
        yield connection


@pytest.fixture
def people(client):
    result = {}
    with db() as conn:
        for id, (name, role) in enumerate((('admin', ADMIN), ('analyst', ANALYST), ('auditor', AUDITOR),
                                          ('employee', EMPLOYEE), ('other_analyst', ANALYST)), 1):
            conn.execute('INSERT INTO users(id,full_name,username,email,password_hash,department,role,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)',
                         (id, 'Christophe ElChabab ' + name, name, name + '@example.test', 'not-used', 'SOC', role, 'Active', now()))
            result[name] = {'id': id, 'role': role, 'username': name,
                            'headers': {'Authorization': 'Bearer ' + create_token(id)}}
        conn.execute("INSERT INTO assets(id,name,type,ip_address,department,owner_id,location,criticality,status,created_at,updated_at) VALUES(1,'Gateway','Server','192.0.2.1','SOC',1,'Lab','High','Active',?,?)", (now(), now()))
    return result


@pytest.fixture
def payload(request):
    service = Path(str(request.node.path)).parents[1].name
    return {
        'threats': dict(type='Domain', value='EXAMPLE.TEST.', description='Christophe ElChabab indicator', severity='High', source='SOC'),
        'vulnerabilities': dict(title='Christophe ElChabab finding', description='Missing update', cve_id='CVE-2026-12345', cvss_score=8.1, severity='High', asset_id=1, source='Scanner'),
        'incidents': dict(title='Christophe ElChabab incident', description='Suspicious message', category='Phishing', severity='High', reporter_id=4, asset_id=1),
    }[service]


def create(client, people, payload, service):
    response = client.post(f'{PREFIX}/{service}', headers=people['admin']['headers'], json=payload)
    assert response.status_code == 201, response.text
    return response.json()
