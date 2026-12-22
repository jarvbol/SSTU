// ЛР 4. Регулярные выражения и варианты $regex / flags.
const d = db.getSiblingDB("lab04_regex");
d.employee.drop();
const c = d.employee;
c.insertMany([
  {name: "Timur", position: "Backend developer", age: 32},
  {name: "Boris", position: "frontend developer", age: "25"},
  {name: "Nickolay", position: "HR Manager", age: "53"},
  {name: "Stepan", position: "Data Analist", age: 32},
  {name: "Bogdan", position: "Senior Software Engineer", age: 30},
  {name: "Petr", position: "Junior software engineer", age: 22}
]);
function query(label, filter, expected) {
  const result = c.find(filter, {_id: 0, name: 1, position: 1}).toArray();
  print(label + " -> " + result.length); printjson(result);
  if (result.length !== expected) throw new Error(label + ": ожидалось " + expected);
}
query("Разработчики (developer)", {position: {$regex: "developer"}}, 2);
query("Software engineer, без флага i", {position: {$regex: "software engineer"}}, 1);
query("Software engineer, с флагом i", {position: {$regex: "software engineer", $options: "i"}}, 2);
query("Имя начинается на B", {name: /^B/}, 2);
query("Имя заканчивается на n", {name: /n$/}, 2);
query("Имя из 5 символов", {name: /^.{5}$/}, 2); // Timur, Boris
query("Любые слова со словом engineer", {position: /\bengineer\b/i}, 2);
print("ЛР4 пройдена: 6 сотрудников и 7 проверенных regex-запросов");
