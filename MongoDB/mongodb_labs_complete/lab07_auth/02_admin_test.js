// userAdminAnyDatabase управляет пользователями, но не читает обычные данные.
const admin = db.getSiblingDB("admin");
print("admin privileges:"); printjson(admin.getUser("labAdmin"));
let denied = false;
try { db.getSiblingDB("lab07_house").people.findOne({}); }
catch (e) { denied = e.code === 13 || e.codeName === "Unauthorized"; print("Чтение как labAdmin заблокировано:", e.codeName); }
if (!denied) throw new Error("userAdminAnyDatabase неожиданно получил право читать данные");
print("ЛР7: административная роль отделена от read-доступа");
