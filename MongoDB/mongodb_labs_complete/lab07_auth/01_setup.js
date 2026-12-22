// Запускать под root в ИЗОЛИРОВАННОМ mongodb-lab07-auth.
const admin = db.getSiblingDB("admin");
const house = db.getSiblingDB("lab07_house");
const other = db.getSiblingDB("lab07_other");
house.people.drop();
house.people.insertMany([{name: "Anna", age: 20}, {name: "Fedor", age: 23}]);
house.labScratch.drop(); house.labScratch.insertOne({note: "collection for least-privilege drop"});
other.notes.updateOne({_id: "welcome"}, {$set: {text: "another DB"}}, {upsert: true});
if (!admin.getUser("labAdmin")) admin.createUser({
  user: "labAdmin", pwd: "lab_admin_123",
  roles: [{role: "userAdminAnyDatabase", db: "admin"}]
});
if (!admin.getUser("userDB")) admin.createUser({
  user: "userDB", pwd: "lab_user_read_123",
  roles: [{role: "read", db: "lab07_house"}]
});
// Повторный запуск начального шага возвращает read-роль (для демонстрации).
admin.updateUser("userDB", {pwd: "lab_user_read_123", roles: [{role: "read", db: "lab07_house"}]});
print("ЛР7: admin/labAdmin и admin/userDB созданы. userDB: только read lab07_house");
printjson(admin.getUser("userDB"));
