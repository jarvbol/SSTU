const house = db.getSiblingDB("lab07_house");
house.people.updateOne({name: "Anna"}, {$set: {age: 21}});
if (house.people.findOne({name: "Anna"}).age !== 21) throw new Error("Нет прав на изменение");
const other = db.getSiblingDB("lab07_other");
other.notes.updateOne({_id: "access"}, {$set: {value: "readWrite works"}}, {upsert: true});
print("ЛР7: readWrite на две БД работает");
