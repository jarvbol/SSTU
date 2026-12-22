# Лабораторная работа №6. MongoDB Compass, часть 2

**Задание методички:** 100 квартир (`aptNum`, `aptSq`, `aptRoom`, `aptTax`); последняя цифра 6/7/8 — 60 кв. м, 2 комнаты, 900; 9/0 — 90 кв. м, 3 комнаты, 1100; остальные — 40 кв. м, 1 комната, 600; индексы, агрегация, проверка схемы.

1. Выполни `./run_lab.sh 6`; открой MongoDB Compass → `lab06_house` → `cmnInfo` → `Documents`.
2. В `Filter` вбей `{ "aptRoom": 2 }` → 30 записей; `{ "aptRoom": 3 }` → 20; `{ "aptRoom": 1 }` → 50.
3. Примеры проверки корректности: `{ "aptNum": 16 }` выдаёт 60/2/900; `{ "aptNum": 100 }` выдаёт 90/3/1100; `{ "aptNum": 11 }` выдаёт 40/1/600.
4. `Indexes`: `aptNum_unique`, `aptNum_aptSq_compound`, `aptRoom_partial`, `optional_sparse`, `address_wildcard`, `city_ru_collation`, `_id_`. В `places` должен быть `location_2dsphere`, в `news` — `title_text`, в `ephemeral_demo` — `expireAt_ttl`.
5. `Aggregations`: вставь пайплайн:

```javascript
[
  { $group: { _id: "$aptRoom", count: { $sum: 1 }, avgTax: { $avg: "$aptTax" }, numbers: { $push: "$aptNum" } } },
  { $sort: { _id: 1 } }
]
```

Ожидаемо: `1 → 50, avgTax=600`; `2 → 30, avgTax=900`; `3 → 20, avgTax=1100`.

6. Во вкладке `Validation` проверь `$jsonSchema`, заданный скриптом. Попробуй вставить `{ "aptNum": 101, "aptSq": 20, "aptRoom": 9, "aptTax": -5 }` — сервер должен отказать с `Document failed validation`.
7. Для иллюстрации TTL открой `ephemeral_demo`. Запись `auto-expire` должна исчезнуть примерно через 5 минут после запуска (TTL-монитор работает асинхронно).

**Итог:** 100 записей; индексы; запросы `$text` и `2dsphere`; конвейеры `$group`, `$bucket`, `$addFields`; строгая схема. Для отчёта нужны реальные скриншоты Compass после выполнения на своём компьютере.
