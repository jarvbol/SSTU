const lab = db.getSiblingDB('library_exam');

for (const [name, envName, role] of [
  ['reader', 'READER_PASSWORD', 'read'],
  ['editor', 'EDITOR_PASSWORD', 'readWrite'],
  ['owner', 'OWNER_PASSWORD', 'dbOwner']
]) {
  if (!process.env[envName]) throw new Error('Не установлен ' + envName);
  lab.createUser({ user: name, pwd: process.env[envName], roles: [{ role, db: 'library_exam' }] });
}

const books = [
  { _id: ObjectId(), title: 'Пикник на обочине', author: 'А. и Б. Стругацкие', genre: 'Фантастика', year: 1972, copies: 4 },
  { _id: ObjectId(), title: 'Солярис', author: 'Станислав Лем', genre: 'Фантастика', year: 1961, copies: 3 },
  { _id: ObjectId(), title: 'Преступление и наказание', author: 'Фёдор Достоевский', genre: 'Классика', year: 1866, copies: 5 },
  { _id: ObjectId(), title: 'Мастер и Маргарита', author: 'Михаил Булгаков', genre: 'Классика', year: 1967, copies: 2 },
  { _id: ObjectId(), title: 'Чистый код', author: 'Роберт Мартин', genre: 'IT', year: 2008, copies: 3 },
  { _id: ObjectId(), title: 'Изучаем C#', author: 'Эндрю Стиллман', genre: 'IT', year: 2021, copies: 2 }
];
lab.books.insertMany(books);
lab.loans.insertMany([
  { bookId: books[0]._id.toString(), reader: 'Анна', loanDate: ISODate('2026-10-01T12:00:00Z'), returned: false },
  { bookId: books[1]._id.toString(), reader: 'Борис', loanDate: ISODate('2026-10-03T12:00:00Z'), returned: true },
  { bookId: books[2]._id.toString(), reader: 'Анна', loanDate: ISODate('2026-10-04T12:00:00Z'), returned: true },
  { bookId: books[4]._id.toString(), reader: 'Пётр', loanDate: ISODate('2026-10-05T12:00:00Z'), returned: false }
]);


lab.books.createIndex({ title: 1 }, { name: 'idx_books_title' });
lab.books.createIndex({ genre: 1, year: -1 }, { name: 'idx_books_genre_year' });
lab.loans.createIndex({ reader: 1, loanDate: -1 }, { name: 'idx_loans_reader_date' });
lab.loans.createIndex({ bookId: 1 }, { name: 'idx_loans_book_id' });


