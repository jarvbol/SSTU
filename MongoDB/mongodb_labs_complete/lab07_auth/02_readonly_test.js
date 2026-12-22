const house = db.getSiblingDB("lab07_house");
if (house.people.countDocuments({}) !== 2) throw new Error("Пользователь не может читать!");
let denied = false;
try { house.people.insertOne({name: "ShouldNotExist"}); }
catch (e) { denied = e.code === 13 || e.codeName === "Unauthorized"; print("Запись под read заблокирована:", e.codeName); }
if (!denied) throw new Error("Ожидался отказ Unauthorized для read-пользователя");
print("ЛР7: read-пользователь может только читать (тест OK)");
