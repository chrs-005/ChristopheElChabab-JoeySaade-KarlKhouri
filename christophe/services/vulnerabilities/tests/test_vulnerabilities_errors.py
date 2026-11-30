import pytest
from christophe.common import PREFIX


def test_bad_request(client, people):
    service = client.app.title.split(' ')[-1]
    path = next(route.path for route in client.app.routes if 'POST' in getattr(route, 'methods', set()) and route.path.startswith(PREFIX))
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
    assert result.json() == {'status': 'error', 'message': 'Database temporarily unavailable'}