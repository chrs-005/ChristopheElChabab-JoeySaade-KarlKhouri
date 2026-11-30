import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from christophe.common import PREFIX
from christophe.services.test_support import create
from christophe.threats import ThreatCreate, indicator


@pytest.mark.parametrize('kind,value,expected', [('Domain', 'EXAMPLE.TEST.', 'example.test'),
    ('IP Address', '2001:db8:0:0::1', '2001:db8::1'), ('File Hash', 'A' * 64, 'a' * 64)])
def test_indicator_normalization(kind, value, expected):
    assert indicator(kind, value) == expected


@pytest.mark.parametrize('kind,value', [('Domain', 'example..'), ('IP Address', '999.1.2.3'), ('File Hash', 'bad')])
def test_indicator_rejects_invalid_values(kind, value):
    with pytest.raises(ValueError):
        indicator(kind, value)


def test_model_rejects_missing_fields():
    with pytest.raises(ValidationError):
        ThreatCreate(type='Domain')


def test_crud_search_duplicate_and_audit_contract(client, people, payload):
    item = create(client, people, payload, 'threats')
    path = PREFIX + '/threats'
    assert item['value'] == 'example.test'
    assert client.post(path, json=payload, headers=people['admin']['headers']).status_code == 409
    for role in ('admin', 'auditor', 'analyst'):
        rows = client.get(path, headers=people[role]['headers']).json()
        assert isinstance(rows, list) and rows[0]['type'] == 'Domain'
        assert 'created_at' in rows[0]
    assert client.get(path + '/search', params={'source': 'absent'}, headers=people['auditor']['headers']).json() == []
    assert client.get(path + '/search', params={'value': "' OR 1=1 --"}, headers=people['admin']['headers']).json() == []
    assert client.put(path + f'/{item["id"]}', json={'severity': 'Critical'}, headers=people['admin']['headers']).status_code == 200
    assert client.delete(path + f'/{item["id"]}', headers=people['admin']['headers']).status_code == 200
    assert client.get(path + f'/{item["id"]}', headers=people['auditor']['headers']).status_code == 404
    import json
    from joey.common import db
    with db() as conn:
        events = conn.execute("SELECT payload_json FROM outbox WHERE destination='audit'").fetchall()
    allowed = {'event_id', 'actor_user_id', 'actor_label', 'action', 'description', 'occurred_at', 'severity', 'related_service', 'subject_id'}
    assert events and all(set(json.loads(event[0])) <= allowed for event in events)


@pytest.mark.parametrize('role', ['analyst', 'auditor', 'employee'])
def test_only_admin_creates(client, people, payload, role):
    assert client.post(PREFIX + '/threats', json=payload, headers=people[role]['headers']).status_code == 403


def test_missing_authentication(client):
    assert client.get(PREFIX + '/threats').status_code == 401
