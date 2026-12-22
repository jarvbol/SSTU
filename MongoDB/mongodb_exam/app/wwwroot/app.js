'use strict';
const $ = id => document.getElementById(id);
let books = [];
let loans = [];
const reportTypes = {
  'by-title': 'Начало названия',
  'by-genre': 'Жанр',
  'by-reader': 'Имя читателя',
  'genre-stats': '',
  'status-stats': '',
  'reader-stats': ''
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: 'same-origin',
    ...options,
    headers: {'Content-Type': 'application/json', ...options.headers}
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error(data?.error ?? (response.status === 401 ? 'Сначала войдите в систему' : 'Ошибка HTTP'));
    error.status = response.status;
    throw error;
  }
  if (data === null && response.status !== 204) {
    const error = new Error('Сервер вернул пустой ответ вместо JSON. Проверьте версию Program.cs');
    error.status = response.status;
    throw error;
  }
  return data;
}
function notify(text, error = false) {
  $('message').textContent = text;
  $('message').className = 'message' + (error ? ' error' : '');
  $('message').hidden = false;
}
async function action(work, success) {
  try {
    const result = await work();
    notify(success);
    return result;
  } catch (e) {
    notify(`HTTP ${e.status ?? '—'}: ${e.message}`, true);
    return null;
  }
}
function enter(username) {
  $('loginPanel').hidden = true;
  $('workspace').hidden = false;
  $('currentUser').hidden = false;
  $('usernameText').textContent = `Пользователь: ${username}`;
  $('password').value = '';
}
function exit() {
  $('loginPanel').hidden = false;
  $('workspace').hidden = true;
  $('currentUser').hidden = true;
  books = [];
  loans = [];
}
function cell(row, value) {
  const td = document.createElement('td');
  td.textContent = String(value ?? '');
  row.appendChild(td);
  return td;
}
function command(row, label, handler, danger = false) {
  const btn = document.createElement('button');
  btn.textContent = label;
  btn.type = 'button';
  btn.className = danger ? 'danger' : 'subtle';
  btn.addEventListener('click', handler);
  row.appendChild(btn);
  return btn;
}
function bookTitle(id) {return books.find(b => b.id === id)?.title ?? '(удалённая книга)';}
function resetBook() {
  $('bookForm').reset(); $('bookId').value = ''; $('bookSubmit').textContent = 'Добавить книгу';
}
function resetLoan() {
  $('loanForm').reset(); $('loanId').value = ''; $('loanSubmit').textContent = 'Добавить выдачу';
}
function renderBooks() {
  const body = $('booksTable').querySelector('tbody');
  body.replaceChildren();
  books.forEach(book => {
    const row = document.createElement('tr');
    for (const key of ['title','author','genre','year','copies']) cell(row, book[key]);
    const controls = document.createElement('td');
    command(controls, 'Изменить', () => {
      $('bookId').value = book.id;
      for (const [key, element] of [['title','bookTitle'],['author','bookAuthor'],['genre','bookGenre'],['year','bookYear'],['copies','bookCopies']]) {
        $(element).value = book[key];
      }
      $('bookSubmit').textContent = 'Сохранить';
      $('bookForm').scrollIntoView({behavior:'smooth'});
    });
    command(controls, 'Удалить', async () => {
      if (!confirm(`Удалить книгу «${book.title}»?`)) return;
      const result = await action(() => api(`/api/books/${book.id}`, {method:'DELETE'}), 'Удаление выполнено');
      if (result) {resetBook(); await loadAll();}
    }, true);
    row.appendChild(controls); body.appendChild(row);
  });
  const select = $('loanBook');
  const selected = select.value;
  select.replaceChildren();
  books.forEach(book => {
    const opt = document.createElement('option');
    opt.value = book.id; opt.textContent = book.title;
    select.appendChild(opt);
  });
  if (books.some(x => x.id === selected)) select.value = selected;
}
function renderLoans() {
  const body = $('loansTable').querySelector('tbody');
  body.replaceChildren();
  loans.forEach(loan => {
    const row = document.createElement('tr');
    cell(row, bookTitle(loan.bookId));
    cell(row, loan.reader);
    cell(row, new Date(loan.loanDate).toLocaleDateString('ru-RU'));
    cell(row, loan.returned ? 'Возвращена' : 'На руках');
    const controls = document.createElement('td');
    command(controls, 'Изменить', () => {
      $('loanId').value = loan.id;
      $('loanBook').value = loan.bookId;
      $('loanReader').value = loan.reader;
      $('loanReturned').checked = loan.returned;
      $('loanSubmit').textContent = 'Сохранить';
      document.querySelector('[data-tab="loans"]').click();
      $('loanForm').scrollIntoView({behavior:'smooth'});
    });
    command(controls, 'Удалить', async () => {
      if (!confirm(`Удалить выдачу читателя «${loan.reader}»?`)) return;
      const result = await action(() => api(`/api/loans/${loan.id}`, {method:'DELETE'}), 'Удаление выполнено');
      if (result) {resetLoan(); await loadAll();}
    }, true);
    row.appendChild(controls); body.appendChild(row);
  });
}
async function loadAll() {
  try {
    const loadedBooks = await api('/api/books');
    const loadedLoans = await api('/api/loans');
    if (!Array.isArray(loadedBooks) || !Array.isArray(loadedLoans)) {
      throw new Error('API должен вернуть массивы книг и выдач');
    }
    books = loadedBooks; loans = loadedLoans;
    renderBooks(); renderLoans();
  } catch(e) { notify(`HTTP ${e.status ?? '—'}: ${e.message}`, true); }
}
function updateReportControls() {
  const kind = $('reportKind').value;
  const grouped = kind.endsWith('-stats');
  $('searchLabel').hidden = grouped;
  $('reportQuery').placeholder = reportTypes[kind];
}
const headings = {
  title:'Название', author:'Автор', genre:'Жанр', year:'Год', copies:'Экз.',
  bookId:'Книга ID', reader:'Читатель', loanDate:'Дата', returned:'Возвращена',
  count:'Количество', totalCopies:'Всего экземпляров', avgYear:'Средний год',
  status:'Статус', totalLoans:'Всего выдач', activeLoans:'На руках'
};
function drawReport(rows) {
  const host = $('reportResult'); host.replaceChildren();
  if (!rows.length) {const p = document.createElement('p');p.className='muted';p.textContent='Записей нет';host.appendChild(p);return;}
  const keys = Object.keys(rows[0]).filter(k=>k!=='id');
  const table = document.createElement('table');
  const thead = document.createElement('thead'); const tr = document.createElement('tr');
  keys.forEach(k => {const th=document.createElement('th');th.textContent=headings[k]??k;tr.appendChild(th);});
  thead.appendChild(tr);table.appendChild(thead);
  const tbody = document.createElement('tbody');
  rows.forEach(r=>{const line=document.createElement('tr');keys.forEach(k=>{
    let value = r[k];
    if (k==='bookId') value = bookTitle(value);
    if (k==='returned') value = value ? 'Да' : 'Нет';
    if (k==='loanDate') value = new Date(value).toLocaleDateString('ru-RU');
    cell(line,value);
  });tbody.appendChild(line);});
  table.appendChild(tbody);host.appendChild(table);
}

$('loginForm').addEventListener('submit', async e => {
  e.preventDefault();
  const credentials = {username:$('username').value, password:$('password').value};
  const result = await action(()=>api('/api/login',{method:'POST',body:JSON.stringify(credentials)}),'Успешное подключение');
  if (result) {enter(result.username);$('message').hidden = true;await loadAll();}
});
$('logoutBtn').addEventListener('click', async()=>{
  await api('/api/logout',{method:'POST'}).catch(()=>{});
  exit();$('message').hidden = true;
});
document.querySelectorAll('[data-tab]').forEach(button => button.addEventListener('click',()=>{
  document.querySelectorAll('[data-tab]').forEach(x=>x.classList.toggle('active',x===button));
  for (const name of ['books','loans','reports','indexes']) $('tab-'+name).hidden = name !== button.dataset.tab;
  $('message').hidden = true;
}));
$('bookCancel').addEventListener('click', resetBook);
$('loanCancel').addEventListener('click', resetLoan);
$('refreshBooks').addEventListener('click', loadAll);
$('refreshLoans').addEventListener('click', loadAll);
$('bookForm').addEventListener('submit', async e => {
  e.preventDefault();
  const id = $('bookId').value;
  const payload = {title:$('bookTitle').value,author:$('bookAuthor').value,
    genre:$('bookGenre').value,year:Number($('bookYear').value),copies:Number($('bookCopies').value)};
  const result = await action(()=>api(id?`/api/books/${id}`:'/api/books',{
    method:id?'PUT':'POST',body:JSON.stringify(payload)
  }),id?'Книга изменена':'Книга создана');
  if (result) {resetBook();await loadAll();}
});
$('loanForm').addEventListener('submit', async e => {
  e.preventDefault();
  const id = $('loanId').value;
  const payload = {bookId:$('loanBook').value,reader:$('loanReader').value,returned:$('loanReturned').checked};
  const result = await action(()=>api(id?`/api/loans/${id}`:'/api/loans',{
    method:id?'PUT':'POST',body:JSON.stringify(payload)
  }),id?'Выдача изменена':'Выдача создана');
  if (result) {resetLoan();await loadAll();}
});
$('reportKind').addEventListener('change', updateReportControls);
$('runReport').addEventListener('click', async()=>{
  const kind=$('reportKind').value;
  const q=$('reportQuery').value;
  const result=await action(()=>api(`/api/reports/${kind}?q=${encodeURIComponent(q)}`),'Отчёт сформирован');
  if(result) drawReport(result);
});
$('viewIndexes').addEventListener('click', async () => {
  const rows = await action(() => api('/api/indexes'), 'Список индексов получен');
  if (rows) $('indexResult').textContent = rows.map(x => `${x.collection}: ${x.name} — ${x.keys}`).join('\n');
});
$('setValidation').addEventListener('click', () =>
  action(() => api('/api/admin/validation', {method:'POST'}), 'Правила валидации установлены'));
updateReportControls();
api('/api/session').then(s=>{enter(s.username);loadAll();}).catch(()=>exit());
