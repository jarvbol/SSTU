// ЛР 6. 100 квартир, индексы, агрегации, JSON Schema-валидация.
const d = db.getSiblingDB("lab06_house");
for (const name of ["cmnInfo", "places", "news", "ephemeral_demo"]) d.getCollection(name).drop();
const flats = d.cmnInfo;
flats.insertMany(Array.from({length: 100}, (_, i) => ({
  aptNum: i + 1, aptSq: 40, aptRoom: 1, aptTax: 600,
  address: {city: "Saratov", street: "Lenina", postalCode: "410000"}
})));
for (const suffix of [6, 7, 8]) {
  const nums = Array.from({length: 10}, (_, i) => i * 10 + suffix);
  flats.updateMany({aptNum: {$in: nums}}, {$set: {aptSq: 60, aptRoom: 2, aptTax: 900}});
}
for (const suffix of [9, 0]) {
  const nums = Array.from({length: 10}, (_, i) => i * 10 + (suffix || 10));
  flats.updateMany({aptNum: {$in: nums}}, {$set: {aptSq: 90, aptRoom: 3, aptTax: 1100}});
}
print("1. Распределение квартир:");
const distribution = flats.aggregate([{$group: {_id: "$aptRoom", count: {$sum: 1}}}, {$sort: {_id: 1}}]).toArray();
printjson(distribution);
if (JSON.stringify(distribution.map(r => r.count)) !== JSON.stringify([50, 30, 20]))
  throw new Error("ЛР6: распределение 50/30/20 не соблюдено");
print("2. Простой и составной индексы; уникальность номера:");
flats.createIndex({aptNum: 1}, {name: "aptNum_unique", unique: true});
flats.createIndex({aptNum: 1, aptSq: -1}, {name: "aptNum_aptSq_compound"});
print("3. Частичный, разреженный, wildcard индексы:");
flats.createIndex({aptRoom: 1}, {name: "aptRoom_partial", partialFilterExpression: {aptRoom: {$gt: 1}}});
flats.createIndex({optionalLabel: 1}, {name: "optional_sparse", sparse: true});
flats.createIndex({"address.$**": 1}, {name: "address_wildcard"});
print("4. Геопространственный и текстовый индексы (отдельные коллекции):");
d.places.insertMany([
  {name: "Museum", location: {type: "Point", coordinates: [46.0342, 51.5331]}},
  {name: "Park", location: {type: "Point", coordinates: [46.0247, 51.5402]}}
]);
d.places.createIndex({location: "2dsphere"}, {name: "location_2dsphere"});
d.news.insertMany([{title: "MongoDB indexes and aggregation"}, {title: "Using MongoDB Compass"}]);
d.news.createIndex({title: "text"}, {name: "title_text"});
printjson(d.news.find({$text: {$search: "aggregation"}}, {_id: 0, title: 1}).toArray());
print("5. TTL отдельной коллекции (истечёт примерно через 5 минут):");
d.ephemeral_demo.insertOne({name: "auto-expire", expireAt: new Date(Date.now() + 300000)});
d.ephemeral_demo.createIndex({expireAt: 1}, {name: "expireAt_ttl", expireAfterSeconds: 0});
print("6. Collation индекс (отдельное строковое поле):");
flats.createIndex({"address.city": 1}, {name: "city_ru_collation", collation: {locale: "ru", strength: 2}});
print("7. $addFields, $bucket, $group, $sort и $limit:");
printjson(flats.aggregate([
  {$addFields: {annualTax: {$multiply: ["$aptTax", 12]}}},
  {$group: {_id: "$aptRoom", count: {$sum: 1}, avgAnnualTax: {$avg: "$annualTax"}, totalTax: {$sum: "$aptTax"}}},
  {$sort: {_id: 1}}
]).toArray());
printjson(flats.aggregate([
  {$bucket: {groupBy: "$aptRoom", boundaries: [1, 2, 3, 4], output: {count: {$sum: 1}, aptNums: {$push: "$aptNum"}}}},
  {$project: {count: 1, sampleAptNums: {$slice: ["$aptNums", 5]}}}, {$sort: {_id: 1}}
]).toArray());
printjson(flats.aggregate([{$sort: {aptTax: -1, aptNum: 1}}, {$skip: 2}, {$limit: 3}, {$project: {_id: 0, aptNum: 1, aptTax: 1}}]).toArray());
print("8. JSON Schema-валидация: только целые числа, диапазоны и обязательные поля:");
d.runCommand({collMod: "cmnInfo", validator: {$jsonSchema: {
  bsonType: "object", required: ["aptNum", "aptSq", "aptRoom", "aptTax"],
  properties: {
    aptNum: {bsonType: "int", minimum: 1, maximum: 100},
    aptSq: {bsonType: "int", minimum: 30, maximum: 120},
    aptRoom: {bsonType: "int", enum: [1, 2, 3]},
    aptTax: {bsonType: "int", minimum: 0}
  }
}}, validationLevel: "strict", validationAction: "error"});
let invalidRejected = false;
try { flats.insertOne({aptNum: 101, aptSq: 20, aptRoom: 9, aptTax: -5}); }
catch (e) { invalidRejected = true; print("Некорректный документ отклонён:", e.code, e.codeName); }
if (!invalidRejected || flats.countDocuments({}) !== 100) throw new Error("Валидация не сработала");
print("Индексы:"); printjson(flats.getIndexes().map(x => ({name: x.name, key: x.key})));
print("ЛР6 пройдена: 100 квартир, индексы, агрегации, валидация");
