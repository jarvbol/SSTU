// Этот пользователь может удалять только "labScratch" где угодно,
// и отдельно имеет право readWrite для lab07_other.
const house = db.getSiblingDB("lab07_house");
let denied = false;
try { house.people.drop(); }
catch (e) { denied = e.code === 13 || e.codeName === "Unauthorized"; print("Удаление people запрещено:", e.codeName); }
if (!denied) throw new Error("Роль слишком широкая: people.drop() оказался разрешён");
if (!house.labScratch.drop()) throw new Error("Не удалось удалить labScratch");
print("ЛР7: удалена только разрешенная пользовательской ролью коллекция labScratch");
