import pytest
from fastapi import HTTPException

from christophe.common import PREFIX
from christophe.incidents import access
from christophe.services.test_support import create


def test_analyst_cannot_access_other_assignment():
    with pytest.raises(HTTPException) as exc:
        access({'id': 2, 'role': 'Security Analyst'}, {'assigned_to': 5})
    assert exc.value.status_code == 403


def test_scoped_lists_notes_and_lifecycle(client, people, payload):
    first = create(client, people, payload, 'incidents')
    second = create(client, people, dict(payload, reporter_id=1), 'incidents')
    path = PREFIX + '/incidents'
    assert client.put(path + f'/{first["id"]}/assign', json={'analyst_id': 2}, headers=people['admin']['headers']).status_code == 200
    for role in ('admin', 'auditor'):
        rows = client.get(path, headers=people[role]['headers']).json()
        assert isinstance(rows, list) and len(rows) == 2
        assert {'assigned_to', 'status', 'severity', 'created_at'} <= rows[0].keys()
    for role, expected in [('analyst', [first['id']]), ('other_analyst', []), ('employee', [first['id']])]:
        rows = client.get(path, params={'user_id': 1, 'role': 'Security Administrator'}, headers=people[role]['headers']).json()
        assert [row['id'] for row in rows] == expected
    assert client.post(path + f'/{first["id"]}/notes', json={'content': 'Investigated'}, headers=people['analyst']['headers']).status_code == 201
    assert client.get(path + f'/{first["id"]}', headers=people['employee']['headers']).json()['notes'] == []
    assert client.get(path + f'/{second["id"]}', headers=people['employee']['headers']).status_code == 403
    assert client.put(path + f'/{first["id"]}/status', json={'status': 'Closed'}, headers=people['analyst']['headers']).status_code == 409
    for state in ('Under Investigation', 'Mitigated', 'Resolved', 'Closed'):
        response = client.put(path + f'/{first["id"]}/status', json={'status': state}, headers=people['analyst']['headers'])
        assert response.status_code == 200, response.text
    assert response.json()['resolution_date']
    assert client.get(path + '/99999', headers=people['admin']['headers']).status_code == 404


def test_missing_authentication(client):
    assert client.get(PREFIX + '/incidents').status_code == 401
