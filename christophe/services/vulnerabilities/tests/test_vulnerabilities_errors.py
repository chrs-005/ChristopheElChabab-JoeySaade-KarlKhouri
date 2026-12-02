import sqlite3

import pytest
from christophe.common import PREFIX


def test_bad_request(client, people, request):
    service = request.node.path.parents[1].name
    path = f'{PREFIX}/{service}'
    result = client.post(path, json={}, headers=people['admin']['headers'])
    assert result.status_code == 400
    assert result.json()['status'] == 'error'


def test_missing_resource(client, people, request):
    service = request.node.path.parents[1].name
    assert client.get(f'{PREFIX}/{service}/99999', headers=people['admin']['headers']).status_code == 404


def test_unexpected_error_is_safe(client, people, monkeypatch, request):
    def fail(*args, **kwargs):
        raise RuntimeError('private diagnostic detail')
    monkeypatch.setattr('christophe.common.shared_current_user', fail)
    result = client.get(f'{PREFIX}/{request.node.path.parents[1].name}', headers=people['admin']['headers'])
    assert result.status_code == 500
    assert result.json() == {'status': 'error', 'message': 'Internal server error'}
    assert 'private diagnostic detail' not in result.text


def test_database_unavailable(client, people, monkeypatch, tmp_path, request):
    monkeypatch.setenv('DATABASE_PATH', str(tmp_path / 'missing-directory' / 'unavailable.db'))
    result = client.get(f'{PREFIX}/{request.node.path.parents[1].name}', headers=people['admin']['headers'])
    assert result.status_code == 503
    assert result.json() == {'status': 'error', 'message': 'Service temporarily unavailable, please retry later'}
    assert result.headers['Retry-After'] == '5'

def test_openapi_matches_validation_status(client):
    for path in client.app.openapi()['paths'].values():
        for operation in path.values():
            assert '400' in operation['responses']
            assert '422' not in operation['responses']

@pytest.mark.parametrize('message', [
    'database is locked', 'database is busy', 'disk I/O error',
    'attempt to write a readonly database',
])
def test_temporary_database_failures_have_retry_header(client, people, monkeypatch, request, message):
    def fail(*args, **kwargs):
        raise sqlite3.OperationalError(message)
    monkeypatch.setattr('christophe.common.shared_current_user', fail)
    result = client.get(f'{PREFIX}/{request.node.path.parents[1].name}', headers=people['admin']['headers'])
    assert result.status_code == 503
    assert result.headers['Retry-After'] == '5'
    assert result.json() == {'status': 'error', 'message': 'Service temporarily unavailable, please retry later'}


def test_schema_fault_is_500_not_temporary(client, people, monkeypatch, request):
    def fail(*args, **kwargs):
        raise sqlite3.OperationalError('no such table: private_schema')
    monkeypatch.setattr('christophe.common.shared_current_user', fail)
    result = client.get(f'{PREFIX}/{request.node.path.parents[1].name}', headers=people['admin']['headers'])
    assert result.status_code == 500
    assert result.json() == {'status': 'error', 'message': 'Internal server error'}
    assert 'Retry-After' not in result.headers
