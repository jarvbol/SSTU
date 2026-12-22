#!/usr/bin/env python3
"""HTTP-проверка: 3 роли, обе коллекции, 6 отчётов, индексы, управление схемой.
Использует только стандартную библиотеку Python; запускается при работающем API.
"""
from __future__ import annotations
import json
import os
import sys
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPCookieProcessor, Request, build_opener

BASE = os.getenv('APP_URL', 'http://127.0.0.1:5010')
ROOT = Path(__file__).resolve().parents[1]

def settings():
    file = ROOT / '.env'
    if not file.exists():
        raise RuntimeError('Не найден .env, сначала выполните ./start.sh или cp .env.example .env')
    return dict(line.split('=', 1) for line in file.read_text().splitlines()
                if line and not line.lstrip().startswith('#') and '=' in line)

def check(actual, expected, name):
    if actual != expected:
        raise AssertionError(f'{name}: ожидался HTTP {expected}, получен {actual}')
    print(f'[OK] {name}: HTTP {actual}')

def session():
    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))
    def request(path, method='GET', data=None):
        payload = None if data is None else json.dumps(data, ensure_ascii=False).encode('utf-8')
        req = Request(BASE + path, data=payload, method=method,
                      headers={'Content-Type':'application/json'})
        try:
            with opener.open(req, timeout=8) as response:
                text = response.read().decode('utf-8')
                return response.status, json.loads(text) if text else None
        except HTTPError as e:
            text = e.read().decode('utf-8')
            return e.code, json.loads(text) if text else None
    return request

def login(call, username, password, status=200):
    code, result = call('/api/login','POST', {'username':username, 'password':password})
    check(code, status, f'Вход {username}')
    return result

def main():
    passwords = settings()
    sample_book = {'title':'Экзамен: тестовая книга', 'author':'Тест',
                   'genre':'Проверка','year':2020,'copies':2}

    bad = session()
    login(bad, 'reader', 'bad-password', 401)
    code,_ = bad('/api/books')
    check(code, 401, 'Без сессии')

    reader = session()
    login(reader,'reader',passwords['READER_PASSWORD'])
    code,book_list = reader('/api/books')
    check(code, 200, 'reader читает books')
    assert len(book_list) >= 6
    code,_ = reader('/api/books','POST',sample_book)
    check(code, 403, 'reader не может создавать')
    code,_ = reader('/api/indexes')
    check(code, 200, 'reader просматривает индексы')
    code,_ = reader('/api/admin/validation','POST')
    check(code, 403, 'reader не может collMod')

    editor = session()
    login(editor,'editor',passwords['EDITOR_PASSWORD'])
    code,_ = editor('/api/admin/validation','POST')
    check(code, 403, 'editor не может collMod')

    # Проверяются реальные операции MongoDB, после чего записи удаляются.
    code, book = editor('/api/books','POST',sample_book)
    check(code, 201, 'editor создаёт книгу')
    book_id = book['id']
    try:
        code,_ = editor('/api/books/'+book_id,'PUT', {**sample_book, 'copies':3})
        check(code, 200, 'editor изменяет книгу')
        loan_data = {'bookId':book_id,'reader':'Тестовый читатель','returned':False}
        code,loan = editor('/api/loans','POST',loan_data)
        check(code, 201, 'editor создаёт выдачу')
        loan_id=loan['id']
        try:
            code,_=editor('/api/loans/'+loan_id,'PUT',{**loan_data,'returned':True})
            check(code, 200, 'editor изменяет выдачу')
            code,_=editor('/api/books/'+book_id,'DELETE')
            check(code, 409, 'Нельзя удалить книгу с выдачами')
        finally:
            code,_=editor('/api/loans/'+loan_id,'DELETE')
            check(code, 200, 'editor удаляет выдачу')
    finally:
        code,_=editor('/api/books/'+book_id,'DELETE')
        check(code, 200, 'editor удаляет книгу')

    for kind in ['by-title','by-genre','by-reader','genre-stats','status-stats','reader-stats']:
        code,rows=reader('/api/reports/'+kind)
        check(code, 200, 'Отчёт '+kind)
        assert isinstance(rows, list)

    owner=session()
    login(owner,'owner',passwords['OWNER_PASSWORD'])
    code,indexes=owner('/api/indexes')
    check(code, 200, 'owner: список индексов')
    names={x['name'] for x in indexes}
    for name in ['idx_books_title','idx_books_genre_year',
                 'idx_loans_reader_date','idx_loans_book_id']:
        assert name in names, f'Не найден индекс {name}'
    print('[OK] Четыре индекса присутствуют')
    code,_=owner('/api/admin/validation','POST')
    check(code, 200, 'owner выполняет collMod')
    print('\nУСПЕХ: 3 роли, CRUD, 4 индекса, 6 отчётов и валидация проверены')

if __name__=='__main__':
    try: main()
    except (AssertionError, RuntimeError, URLError, KeyError, ValueError) as e:
        print('ОШИБКА:', e, file=sys.stderr)
        raise SystemExit(1)
