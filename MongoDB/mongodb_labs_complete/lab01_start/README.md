# ЛР 1. MongoDB: быстрый старт

**Цель:** знакомство с `mongosh`, базами, коллекциями, BSON-документами и базовыми CRUD-операциями.

```bash
MONGO_CONTAINER=mongo ./run_lab.sh 1  # из корня комплекта
```

В работе выполняются `getSiblingDB`, `createCollection`, `getCollectionNames`, `insertOne/insertMany`, `find`, `$in`, `$gt`, `$lte`, `$nin`, `sort`, `projection`, `updateOne/updateMany`, `$set/$unset`, `aggregate`, `deleteOne/deleteMany`, `drop`, `dropDatabase`.

Чтобы увидеть созданное: `docker exec -it mongo mongosh`, затем `use lab01_start; db.new_collection.find()`.

**Ожидается:** 5 документов после удаления Ivan; у Anna возраст 23, у Petr поле age удалено. Удаление БД показано **отдельно** на `lab01_delete_demo`: остальные учебные БД сохраняются.
