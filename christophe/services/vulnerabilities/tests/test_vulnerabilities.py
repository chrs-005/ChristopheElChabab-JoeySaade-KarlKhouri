import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from christophe.common import PREFIX, transition
from christophe.services.test_support import create
from christophe.vulnerabilities import STATES, VulnerabilityCreate


@pytest.mark.parametrize('value', [-0.01, 10.01, True, float('inf')])
def test_cvss_boundaries_rejected(value):
    with pytest.raises(ValidationError):
        VulnerabilityCreate(title='Finding', description='Update', cve_id='CVE-2026-12345', cvss_score=value, severity='High', asset_id=1, source='SOC')


@pytest.mark.parametrize('value', [0, 10])
def test_cvss_boundaries_allowed(value):
    assert VulnerabilityCreate(title='Finding', description='Update', cve_id='CVE-2026-12345', cvss_score=value, severity='High', asset_id=1, source='SOC').cvss_score == value


def test_lifecycle_exception():
    with pytest.raises(HTTPException) as exc:
        transition('Open', 'Closed', STATES)
    assert exc.value.status_code == 409


def test_crud_lifecycle_and_report_contract(client, people, payload):
    item = create(client, people, payload, 'vulnerabilities')
    path = PREFIX + '/vulnerabilities'
    for role in ('admin', 'auditor'):
        rows = client.get(path, headers=people[role]['headers']).json()
        assert isinstance(rows, list) and rows[0]['cvss_score'] == 8.1 and rows[0]['status'] == 'Open'
    for state in STATES[1:]:
        response = client.put(path + f'/{item["id"]}', json={'status': state}, headers=people['analyst']['headers'])
        assert response.status_code == 200, response.text
    assert response.json()['resolution_date']
    assert client.get(path + '/search', params={'status': 'Closed', 'asset_id': 1}, headers=people['auditor']['headers']).json()[0]['id'] == item['id']
    assert client.delete(path + f'/{item["id"]}', headers=people['analyst']['headers']).status_code == 403
    assert client.delete(path + f'/{item["id"]}', headers=people['admin']['headers']).status_code == 200
    assert client.get(path + f'/{item["id"]}', headers=people['admin']['headers']).status_code == 404


def test_missing_authentication(client):
    assert client.get(PREFIX + '/vulnerabilities').status_code == 401

def test_cve_query_uses_new_index(client, people, payload):
    from joey.common import db
    create(client, people, payload, 'vulnerabilities')
    with db() as conn:
        plans = conn.execute('EXPLAIN QUERY PLAN SELECT * FROM vulnerabilities WHERE cve_id=? ORDER BY id', (payload['cve_id'],)).fetchall()
    assert any('vulnerabilities_cve' in row[3] for row in plans)