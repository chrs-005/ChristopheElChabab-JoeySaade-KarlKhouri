import httpx
import pytest

from christophe.common import PREFIX
from joey.common import db


def provider(monkeypatch, document=None, failure=None, status=200):
    original = httpx.Client
    monkeypatch.setenv('THREAT_FEED_URL', 'http://feed.example.test/')
    def handler(request):
        if failure:
            raise failure
        return httpx.Response(status, json=document)
    monkeypatch.setattr('christophe.feed.httpx.Client', lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))


def test_normalized_import_attribution_and_duplicate_retry(client, people, monkeypatch):
    provider(monkeypatch, {'source': 'Christophe ElChabab feed', 'indicators': [
        {'type': 'Domain', 'value': 'FEED.EXAMPLE.TEST.', 'severity': 'High', 'description': 'Feed indicator'}]})
    path = PREFIX + '/threats/feed/import'
    result = client.post(path, headers=people['admin']['headers'])
    assert result.status_code == 200 and result.json()['imported'] == 1
    again = client.post(path, headers=people['admin']['headers'])
    assert again.json()['skipped'] == 1
    row = client.get(PREFIX + '/threats', headers=people['auditor']['headers']).json()[0]
    assert row['value'] == 'feed.example.test' and row['source'] == 'Christophe ElChabab feed'
    assert client.post(path, headers=people['analyst']['headers']).status_code == 403


def test_invalid_feed_is_atomic(client, people, monkeypatch):
    provider(monkeypatch, {'source': 'Feed', 'indicators': [
        {'type': 'Domain', 'value': 'valid.example.test', 'severity': 'High', 'description': 'Valid'},
        {'type': 'IP Address', 'value': '999.1.1.1', 'severity': 'High', 'description': 'Invalid'}]})
    assert client.post(PREFIX + '/threats/feed/import', headers=people['admin']['headers']).status_code == 503
    with db() as conn:
        assert conn.execute('SELECT COUNT(*) FROM threats').fetchone()[0] == 0


@pytest.mark.parametrize('failure', [httpx.ReadTimeout('timeout'), httpx.ConnectError('connection refused')])
def test_upstream_failures(client, people, monkeypatch, failure):
    provider(monkeypatch, failure=failure)
    result = client.post(PREFIX + '/threats/feed/import', headers=people['admin']['headers'])
    assert result.status_code == 503 and result.json()['status'] == 'error'


def test_missing_configuration(client, people, monkeypatch):
    monkeypatch.delenv('THREAT_FEED_URL', raising=False)
    assert client.post(PREFIX + '/threats/feed/import', headers=people['admin']['headers']).status_code == 503


@pytest.mark.parametrize('document', [
    {'source': 'Feed', 'indicators': [{}] * 1001},
    {'source': 'Feed', 'indicators': [{'description': 'x' * 1_100_000}]},
    {'source': 'Feed', 'indicators': ['not an indicator object']},
    {'source': ' ', 'indicators': []},
])
def test_external_data_limits(client, people, monkeypatch, document):
    provider(monkeypatch, document)
    assert client.post(PREFIX + '/threats/feed/import', headers=people['admin']['headers']).status_code == 503
    with db() as conn:
        assert conn.execute('SELECT COUNT(*) FROM threats').fetchone()[0] == 0


def test_provider_http_failure(client, people, monkeypatch):
    provider(monkeypatch, {}, status=503)
    assert client.post(PREFIX + '/threats/feed/import', headers=people['admin']['headers']).status_code == 503
