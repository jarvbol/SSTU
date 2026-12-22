// ЛР 3. Результаты по трём базам; можно выполнить --file и --eval.
for (const name of ["lab03_current", "lab03_existing", "lab03_new"]) {
  const target = db.getSiblingDB(name);
  print("=== " + name + " ===");
  printjson(target.databasesTypes.find({}, {_id: 0}).sort({name: 1}).toArray());
  if (target.databasesTypes.countDocuments({}) !== 3) throw new Error("Недостаточно документов: " + name);
}
