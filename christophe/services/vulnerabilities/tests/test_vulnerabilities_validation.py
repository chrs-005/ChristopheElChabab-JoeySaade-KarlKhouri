import pytest

from christophe.common import PREFIX
from christophe.services.test_support import create


@pytest.mark.parametrize('change', [dict(cve_id='invalid'), dict(asset_id=99999), dict(asset_id=True),
    dict(title=' '), dict(severity='Extreme'), dict(cvss_score=True)])
def test_invalid_creation(client, people, payload, change):
    result = client.post(PREFIX + '/vulnerabilities', json=dict(payload, **change), headers=people['admin']['headers'])
    assert result.status_code == 400


@pytest.mark.parametrize('change', [{}, dict(description=None), dict(status='Closed'),
    dict(resolution_date='2000-01-01T00:00:00Z'), dict(resolution_date='2999-01-01T00:00:00Z')])
def test_invalid_updates_and_resolution(client, people, payload, change):
    item = create(client, people, payload, 'vulnerabilities')
    result = client.put(PREFIX + f'/vulnerabilities/{item["id"]}', json=change, headers=people['analyst']['headers'])
    assert result.status_code == (409 if change.get('status') == 'Closed' else 400)
