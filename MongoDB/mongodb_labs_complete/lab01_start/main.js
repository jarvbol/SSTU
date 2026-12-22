// ЛР 1. Быстрый старт: операции строго в lab01_start и lab01_delete_demo.
const d = db.getSiblingDB("lab01_start");
d.new_collection.drop();
d.createCollection("new_collection");
const c = d.new_collection;
print("1. БД и коллекции:", d.getName(), d.getCollectionNames().join(", "));
printjson(c.insertOne({name: "Anna", age: 22}));
printjson(c.insertMany([
  {name: "Fedor", age: 24}, {name: "Petr"},
  {name: "Olga"}, {name: "Maria", age: 21}, {name: "Ivan"}
]));
print("2. Все документы:"); printjson(c.find({}, {_id: 0}).toArray());
print("3. Выборка $in [Anna,Fedor]:"); printjson(c.find({name: {$in: ["Anna", "Fedor"]}}, {_id: 0}).toArray());
print("4. $gt, $lte:"); printjson(c.find({age: {$gt: 20, $lte: 24}}, {_id: 0}).toArray());
print("5. Сортировка:"); printjson(c.find({}, {_id: 0, name: 1, age: 1}).sort({name: 1}).toArray());
print("6. Проекция:"); printjson(c.find({}, {_id: 0, name: 1}).toArray());
print("7. updateOne / updateMany:");
printjson(c.updateOne({name: "Anna"}, {$set: {age: 23}}));
printjson(c.updateMany({name: {$nin: ["Anna", "Fedor"]}}, {$set: {age: 30}}));
print("8. Агрегация по возрасту:");
printjson(c.aggregate([{$group: {_id: "$age", total: {$sum: 1}}}, {$sort: {_id: 1}}]).toArray());
print("9. unset и удаление документа:");
printjson(c.updateOne({name: "Petr"}, {$unset: {age: ""}}));
printjson(c.deleteOne({name: "Ivan"}));
print("10. deleteMany / drop / dropDatabase на отдельных демонстрационных данных:");
const temp = db.getSiblingDB("lab01_delete_demo");
temp.temp_collection.drop();
temp.temp_collection.insertMany([{x: 1}, {x: 2}, {x: 3}]);
printjson(temp.temp_collection.deleteMany({x: {$gte: 2}}));
print("drop collection:", temp.temp_collection.drop());
temp.temp_collection.insertOne({x: 4});
printjson(temp.dropDatabase());
if (c.countDocuments({}) !== 5) throw new Error("ЛР1: ожидается 5 документов");
print("ЛР1 пройдена; сохранена lab01_start.new_collection = 5 документов");
