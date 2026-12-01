import pytest

from christophe.common import PREFIX
from christophe.services.test_support import create


@pytest.mark.parametrize('change', [dict(title=' '), dict(asset_id=99999), dict(reporter_id=99999),
    dict(reporter_id=True), dict(severity='Extreme')])
def test_invalid_creation(client, people, payload, change):
    assert client.post(PREFIX + '/incidents', json=dict(payload, **change), headers=people['admin']['headers']).status_code == 400


def test_reporter_impersonation_and_assignment_validation(client, people, payload):
    assert client.post(PREFIX + '/incidents', json=dict(payload, reporter_id=1), headers=people['employee']['headers']).status_code == 403
    item = create(client, people, payload, 'incidents')
    path = PREFIX + f'/incidents/{item["id"]}'
    for id in (1, 4, 99999, True):
        assert client.put(path + '/assign', json={'analyst_id': id}, headers=people['admin']['headers']).status_code == 400
    assert client.post(path + '/notes', json={'content': 'Not assigned'}, headers=people['analyst']['headers']).status_code == 403
    client.put(path + '/assign', json={'analyst_id': 2}, headers=people['admin']['headers'])
    assert client.post(path + '/notes', json={'content': ' '}, headers=people['analyst']['headers']).status_code == 400
