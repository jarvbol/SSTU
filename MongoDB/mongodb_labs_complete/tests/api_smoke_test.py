#!/usr/bin/env python3
"""Проверка HTTP CRUD реального сервера ЛР10. Нужен запущенный ASP.NET; не мок."""
import json
import os
import urllib.error
import urllib.request

root = os.environ.get("LAB10_API_URL", "http://127.0.0.1:5005").rstrip("/")

def req(method, path, data=None, expect=None):
    body = json.dumps(data).encode() if data is not None else None
    request = urllib.request.Request(root+path, data=body, method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as r:
            status = r.status; payload = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        status = e.code
        payload = json.loads(e.read().decode())
    print(method, path, '=>', status)
    if expect is not None: assert status == expect, (status, payload)
    return status, payload

req('GET', '/api/users', expect=200)
_, created = req('POST', '/api/users', {'name':'LAB10_smoke_temp','age':22}, expect=201)
user_id = created['id']
try:
    assert req('GET', '/api/users/'+user_id, expect=200)[1]['age'] == 22
    assert req('PUT', '/api/users/'+user_id, {'name':'LAB10_smoke_edited','age':23}, expect=200)[1]['age'] == 23
    req('POST','/api/users', {'name':'','age':-1}, expect=400)
finally:
    req('DELETE','/api/users/'+user_id, expect=200)
req('GET','/api/users/'+user_id, expect=404)
print('ЛР10: HTTP CRUD OK')
