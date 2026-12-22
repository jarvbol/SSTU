// ЛР 3. Запуск через --file или load().
// Текущая БД должна задаваться URI: .../lab03_current
const currentDb = db.getSiblingDB("lab03_current");
// Для демонстрации "существующей" БД предварительно создаём её явно.
const existingDb = db.getSiblingDB("lab03_existing");
existingDb.markers.updateOne({_id: "created_before_script"}, {$set: {source: "bootstrap"}}, {upsert: true});
// lab03_new пока не существует (на чистом запуске), появится при первой вставке.
const newDb = db.getSiblingDB("lab03_new");
const records = [
  {_id: "Oracle", name: "Oracle", type: "relational", theoremCAP: ["consistency", "availability"]},
  {_id: "MongoDB", name: "MongoDB", type: "document-oriented", theoremCAP: ["consistency", "partition tolerance"]},
  {_id: "CouchDB", name: "CouchDB", type: "document-oriented", theoremCAP: ["availability", "partition tolerance"]}
];
for (const target of [currentDb, existingDb, newDb]) {
  for (const record of records) target.databasesTypes.replaceOne({_id: record._id}, record, {upsert: true});
  print(target.getName(), "->", target.databasesTypes.countDocuments({}), "documents");
}
print("ЛР3: одна JS-программа обработала текущую, существующую и новую БД");
