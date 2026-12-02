import os
from pathlib import Path
os.environ['FGM_DB_PATH'] = str(Path(__file__).parent / 'test.db')
from fastapi.testclient import TestClient
from server import app
client = TestClient(app)

def test_end_to_end():
    assert client.get('/api/health').json()['ok']
    assert client.get('/').status_code == 200
    client.delete('/api/data')
    item = client.post('/api/subscriptions',json={'service':'Test Plan','amount':12,'billing_cycle':'monthly'}).json()
    assert item['service']=='Test Plan'
    assert client.get('/api/summary').json()['monthly_estimate']==12
    assert client.patch(f"/api/subscriptions/{item['id']}/status?status=end").status_code==200
    assert client.get('/api/summary').json()['monthly_estimate']==0
    assert 'Test Plan' in client.get('/api/export.csv').text
    assert client.delete(f"/api/subscriptions/{item['id']}").status_code==200
    assert client.get('/api/subscriptions').json()==[]

def test_receipt():
    response=client.post('/api/receipt/preview',json={'text':'Example Music\n$9.99 monthly\nRenews: 2026-12-01'})
    assert response.status_code==200
    assert response.json()['amount']==9.99
    assert response.json()['renewal_date']=='2026-12-01'
