// Проверка всех JS-работ 1–6 после ./run_lab.sh all.
function eq(value, expected, description) {
  if (value !== expected) throw new Error(description + ": ожидалось " + expected + ", получено " + value);
  print("[OK]", description, value);
}
let d = db.getSiblingDB("lab01_start");
eq(d.new_collection.countDocuments({}), 5, "ЛР1 документы");
eq(d.new_collection.findOne({name: "Anna"}).age, 23, "ЛР1 updateOne");
eq(d.new_collection.findOne({name: "Petr"}).age, undefined, "ЛР1 unset");
d = db.getSiblingDB("lab02_search");
eq(d.products.countDocuments({}), 3, "ЛР2 товары");
eq(d.cursor_demo.countDocuments({}), 100, "ЛР2 курсор");
eq(d.cursor_demo.countDocuments({var2: {$exists: true}, var3: {$exists: true}}), 100, "ЛР2 модификации курсором");
for (const name of ["lab03_current", "lab03_existing", "lab03_new"]) {
  d = db.getSiblingDB(name);
  eq(d.databasesTypes.countDocuments({}), 3, "ЛР3 " + name);
}
d = db.getSiblingDB("lab04_regex");
eq(d.employee.countDocuments({}), 6, "ЛР4 сотрудники");
eq(d.employee.countDocuments({position: /software engineer/i}), 2, "ЛР4 regex case-insensitive");
d = db.getSiblingDB("lab05_compass");
eq(d.students.countDocuments({}), 5, "ЛР5 документы Compass");
d = db.getSiblingDB("lab06_house");
eq(d.cmnInfo.countDocuments({}), 100, "ЛР6 все квартиры");
for (const [room, total, sq, tax] of [[1, 50, 40, 600], [2, 30, 60, 900], [3, 20, 90, 1100]]) {
  eq(d.cmnInfo.countDocuments({aptRoom: room, aptSq: sq, aptTax: tax}), total,
     "ЛР6 квартиры " + room + " комнат");
}
eq(d.cmnInfo.findOne({aptNum: 100}).aptRoom, 3, "ЛР6 квартира №100");
let rejected = false;
try { d.cmnInfo.insertOne({aptNum: 999, aptSq: 10, aptRoom: 9, aptTax: -1}); }
catch (e) { rejected = e.code === 121 || e.codeName === "DocumentValidationFailure"; }
eq(rejected, true, "ЛР6 валидация (reject)");
print("ВСЕ АВТОПРОВЕРКИ ЛР1–6 ПРОЙДЕНЫ");
