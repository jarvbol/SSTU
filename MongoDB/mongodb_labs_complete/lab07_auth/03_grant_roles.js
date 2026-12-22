// Выполнять под root ТОЛЬКО в изолированном контейнере.
const admin = db.getSiblingDB("admin");
admin.updateUser("userDB", {
  roles: [
    {role: "readWrite", db: "lab07_house"},
    {role: "readWrite", db: "lab07_other"}
  ]
});
admin.changeUserPassword("userDB", "lab_user_write_456!");
// Безопасная демонстрация пользовательской роли вместо удаления системных system.views.
// Роль разрешает только dropCollection для коллекции labScratch в любой БД.
if (!admin.getRole("dropLabScratchAnyDB")) {
  admin.createRole({
    role: "dropLabScratchAnyDB",
    privileges: [{resource: {db: "", collection: "labScratch"}, actions: ["dropCollection"]}],
    roles: []
  });
}
if (!admin.getUser("udalyatorT1000")) {
  admin.createUser({user: "udalyatorT1000", pwd: "lab_dropper_123",
    roles: [{role: "dropLabScratchAnyDB", db: "admin"}, {role: "readWrite", db: "lab07_other"}]});
}
print("ЛР7: роли и пароль userDB обновлены, создана роль dropLabScratchAnyDB");
printjson(admin.getUser("userDB"));
printjson(admin.getUser("udalyatorT1000"));
