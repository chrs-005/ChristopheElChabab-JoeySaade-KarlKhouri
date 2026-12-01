from christophe.common import PREFIX
from christophe.services.test_support import create
from joey.common import db


def test_save_list_remove_and_duplicate(client, people, payload):
    item = create(client, people, payload, 'incidents')
    path = PREFIX + f'/incidents/{item["id"]}'
    assert client.put(path + '/assign', json={'analyst_id': 2}, headers=people['admin']['headers']).status_code == 200
    headers = people['analyst']['headers']
    assert client.post(path + '/saved', headers=headers).status_code == 201
    assert client.post(path + '/saved', headers=headers).status_code == 409
    rows = client.get(PREFIX + '/incidents/saved', params={'user_id': 5}, headers=headers).json()
    assert len(rows) == 1 and rows[0]['incident']['id'] == item['id'] and rows[0]['saved_at']
    assert client.get(PREFIX + '/incidents/saved', headers=people['other_analyst']['headers']).json() == []
    assert client.delete(path + '/saved', headers=people['other_analyst']['headers']).status_code == 404
    assert client.delete(path + '/saved', headers=headers).status_code == 200
    assert client.get(PREFIX + '/incidents/saved', headers=headers).json() == []


def test_access_and_reassignment(client, people, payload):
    item = create(client, people, payload, 'incidents')
    path = PREFIX + f'/incidents/{item["id"]}'
    headers = people['analyst']['headers']
    assert client.post(path + '/saved', headers=headers).status_code == 403
    assert client.post(path + '/saved', headers=people['employee']['headers']).status_code == 403
    assert client.get(PREFIX + '/incidents/saved', headers=people['auditor']['headers']).status_code == 403
    client.put(path + '/assign', json={'analyst_id': 2}, headers=people['admin']['headers'])
    assert client.post(path + '/saved', headers=headers).status_code == 201
    client.put(path + '/assign', json={'analyst_id': 5}, headers=people['admin']['headers'])
    assert client.get(PREFIX + '/incidents/saved', headers=headers).json() == []
    assert client.delete(path + '/saved', headers=headers).status_code == 200
    assert client.post(PREFIX + '/incidents/99999/saved', headers=headers).status_code == 404
