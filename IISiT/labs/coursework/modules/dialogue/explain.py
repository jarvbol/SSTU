VALUES = {"yes": "да", "no": "нет", "unknown": "неизвестно"}


def summary(data, result):
    alt = {x["id"]: x["name"] for x in data["alternatives"]}
    names = {x["id"]: x["name"] for x in data["variables"]}
    rows = ["\nРЕЗУЛЬТАТ ДИАГНОСТИКИ"]
    if result["status"] == "inconsistent":
        rows.append("Противоречивые данные; повторите проверки:")
        rows.extend(f"  {a} ({names[a]}) = нет, {b} ({names[b]}) = да" for a, b in result["conflicts"])
        return "\n".join(rows)
    for a in result["recommendations"]:
        rows.append(f"{a}: {alt[a]}")
        for t in result["trace"]:
            if t["kind"] == "recommend" and t["target"] == a:
                rows.append(f"  {t['id']}: {t['action']}")
    if result["tie"]:
        rows.append("Несколько направлений одного приоритета: уточните порядок проверки.")
    if result["excluded"]:
        rows.append("Отложены: " + ", ".join(f"{a} {alt[a]}" for a in result["excluded"]))
    for v in result["clarify"]:
        rows.append(f"Уточнить {v}: {names[v]}")
        rows.extend(f"  {t['id']}: {t['action']}" for t in result["trace"] if t["kind"] == "clarify" and t["target"] == v)
    if result["no_issue"]:
        rows.append("В рамках выполненных проверок признаки неисправности не обнаружены.")
    elif result["status"] == "insufficient":
        rows.append("Недостаточно данных для обоснованной рекомендации.")
        rows.extend(f"  Повторить/выполнить {v}: {names[v]}" for v in result["missing"])
    elif result["status"] == "uncovered":
        rows.append("Ни одно допустимое решение не доказано. Комбинация не покрыта правилами.")
    return "\n".join(rows)


def why(data, result):
    names = {x["id"]: x["name"] for x in data["variables"] + data["derived"]}
    trace = {x["id"]: x for x in result["trace"]}
    rows = ["\nПОЧЕМУ?"]
    if not trace:
        rows.append("Ни одно правило не сработало." if not result["conflicts"] else "Вывод остановлен из-за противоречия входных фактов.")
        return "\n".join(rows)

    def proof(t, indent, stack):
        ident = t["id"]
        if ident in stack:
            return
        prefix = "  " * indent
        rows.append(f"{prefix}{ident} (приоритет {t['priority']}): {t['action']}")
        for a in t["conditions"]:
            v, value = a["variable"], a["value"]
            producer = result["producers"].get(v)
            origin = f"из {producer}" if producer else "ответ пользователя"
            rows.append(f"{prefix}  {v} ({names[v]}) = {VALUES[value]} [{origin}]")
            if producer:
                proof(trace[producer], indent+2, stack | {ident})
        target = ", ".join(t["target"]) if isinstance(t["target"], list) else t["target"]
        if t["kind"] == "derive":
            rows.append(f"{prefix}  => {target} = да")
        elif t["kind"] == "recommend":
            state = "отложена ограничением" if ident in result["suppressed"] else "принята"
            rows.append(f"{prefix}  => рекомендация {target} ({state})")
        elif t["kind"] == "exclude":
            rows.append(f"{prefix}  => отложить {target}")
        elif t["kind"] == "clarify":
            rows.append(f"{prefix}  => уточнить {target}")
        else:
            rows.append(f"{prefix}  => отсутствие признаков (итог: {'принято' if result['no_issue'] else 'не принято'})")
    for t in result["trace"]:
        if t["kind"] != "derive":
            proof(t, 0, set())

    used = {a["variable"] for t in result["trace"] for a in t["conditions"]}
    for t in result["trace"]:
        if t["kind"] == "derive" and t["target"] not in used:
            proof(t, 0, set())
    rows.append("Сработали: " + ", ".join(result["fired"]))
    return "\n".join(rows)
