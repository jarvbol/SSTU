// ЛР 2. Поиск по массивам, вложенные документы, курсоры и постраничная выдача.
const d = db.getSiblingDB("lab02_search");
d.products.drop(); d.cursor_demo.drop();
d.products.insertMany([
  {name: "MongoDB guide", tags: ["NoSQL", "database", "JavaScript", "backend", "document"],
   numbers: [10, 20, 30, 40, 50, 60],
   author: {name: "Anna", address: {city: "Saratov", zip: "410000"}},
   editions: [{year: 2024, language: "ru"}, {year: 2025, language: "en"}]},
  {name: "SQL handbook", tags: ["SQL", "database", "relational"], numbers: [1, 2, 3],
   author: {name: "Boris", address: {city: "Moscow", zip: "101000"}}},
  {name: "Modern databases", tags: ["NewSQL", "database", "backend"], numbers: [4, 5, 6],
   author: {name: "Fedor", address: {city: "Kazan", zip: "420000"}}}
]);
const p = d.products;
print("1. Массив содержит NoSQL:"); printjson(p.find({tags: "NoSQL"}, {_id: 0, name: 1}).toArray());
print("2. $all (порядок элементов не имеет значения):");
printjson(p.find({tags: {$all: ["backend", "NoSQL"]}}, {_id: 0, name: 1}).toArray());
print("3. Массив по позиции (строгий порядок):");
printjson(p.find({"tags.0": "NoSQL"}, {_id: 0, name: 1}).toArray());
printjson(p.find({tags: {$all: ["NewSQL", "database"]}}, {_id: 0, name: 1}).toArray());
print("4. $slice: первые 5, последние 2, от 1-го индекса 4 элемента:");
printjson(p.find({name: "MongoDB guide"}, {_id: 0, numbers: {$slice: 5}}).toArray());
printjson(p.find({name: "MongoDB guide"}, {_id: 0, numbers: {$slice: -2}}).toArray());
printjson(p.find({name: "MongoDB guide"}, {_id: 0, numbers: {$slice: [1, 4]}}).toArray());
print("5. Вложенный документ — строгое совпадение:");
printjson(p.find({author: {name: "Anna", address: {city: "Saratov", zip: "410000"}}}, {_id: 0, name: 1}).toArray());
print("6. Dot notation / несколько уровней:");
printjson(p.find({"author.address.city": "Saratov"}, {_id: 0, name: 1}).toArray());
print("7. $elemMatch для массива вложенных документов:");
printjson(p.find({editions: {$elemMatch: {year: 2025, language: "en"}}}, {_id: 0, name: 1}).toArray());
const c = d.cursor_demo;
c.insertMany(Array.from({length: 100}, (_, i) => ({var1: i})));
print("8. while + hasNext/next с курсором:");
let cursor = c.find({});
while (cursor.hasNext()) {
  const obj = cursor.next();
  c.updateOne({_id: obj._id}, {$set: {var2: obj.var1 + 1000}});
}
print("9. forEach с НОВЫМ курсором:");
c.find({}).forEach(obj => c.updateOne({_id: obj._id}, {$set: {var3: obj.var1 + 10000}}));
print("10. sort+skip+limit — страницы 1/3/9:");
for (const skip of [0, 20, 80]) {
  const rows = c.find({}, {_id: 0}).sort({var1: 1}).skip(skip).limit(10).toArray();
  print("skip=", skip, "count=", rows.length, "first=", rows[0].var1);
}
if (c.countDocuments({}) !== 100 || c.countDocuments({var2: {$exists: true}, var3: {$exists: true}}) !== 100)
  throw new Error("ЛР2: ошибка курсоров");
print("ЛР2 пройдена: 3 товара, 100 записей курсора с var2/var3");
