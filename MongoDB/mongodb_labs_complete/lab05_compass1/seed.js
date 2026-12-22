// ЛР 5. Подготовка данных для работы через графический интерфейс Compass.
const d = db.getSiblingDB("lab05_compass");
d.students.drop();
d.createCollection("students");
d.students.insertMany([
  {name: "Anna", age: 20, group: "IS-101", score: 95, subjects: ["MongoDB", "C#"]},
  {name: "Boris", age: 21, group: "IS-101", score: 78, subjects: ["MongoDB", "Python"]},
  {name: "Fedor", age: 22, group: "IS-102", score: 88, subjects: ["SQL", "C#"]},
  {name: "Olga", age: 20, group: "IS-102", score: 91, subjects: ["MongoDB", "SQL"]},
  {name: "Maria", age: 23, group: "IS-101", score: 72, subjects: ["Python", "SQL"]}
]);
print("ЛР5: lab05_compass.students =", d.students.countDocuments({}), "документов");
