import argparse
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from kb import BASE, edit, load, save, validate
from inference import CHECK_ORDER, infer
from explain import summary, why

ALIASES = {"д": "yes", "да": "yes", "y": "yes", "yes": "yes", "1": "yes",
           "н": "no", "нет": "no", "n": "no", "no": "no", "0": "no",
           "?": "unknown", "": "unknown", "неизвестно": "unknown", "unknown": "unknown"}


def parse_answer(text):
    key = text.strip().lower()
    if key not in ALIASES:
        raise ValueError("Допустимые ответы: да, нет, ? (не проверено).")
    return ALIASES[key]


def ask(var, read=input, write=print):
    while True:
        try:
            return parse_answer(read(f"{var['id']}. {var['question']} [да/нет/?]: "))
        except ValueError as exc:
            write(str(exc))


def session(data):
    variables = {v["id"]: v for v in data["variables"]}
    answers = {}
    print("\nОдин контроллер, один сеанс диагностики. Если проверка не выполнена, введите ?.")
    print("Серверные проверки независимы от доступности контроллера.")
    for v in CHECK_ORDER + sorted(variables.keys() - set(CHECK_ORDER)):
        if v not in variables:
            continue
        if v == "V05" and not (answers.get("V04") == "yes" and answers.get("V06") == "no"):
            continue
        answers[v] = ask(variables[v])
    result = infer(data, answers)
    print(summary(data, result))
    while True:
        mode = input("\n1. Почему?  2. Изменить ответ  0. Завершить сеанс: ").strip()
        if mode == "0":
            return
        if mode == "1" or mode.lower() in {"почему", "почему?"}:
            print(why(data, result))
        elif mode == "2":
            v = input("ID признака: ").strip().upper()
            if v not in variables:
                print("Неизвестный ID.")
                continue
            answers[v] = ask(variables[v])
            if answers.get("V04") == "yes" and answers.get("V06") == "no" and "V05" not in answers:
                answers["V05"] = ask(variables["V05"])
            result = infer(data, answers)
            print(summary(data, result))
        else:
            print("Введите 0, 1 или 2.")


def editor(data, path):
    while True:
        print("\nРЕДАКТОР БЗ: 1. Список  2. Добавить  3. Изменить  4. Удалить  0. Назад")
        mode = input("Выбор: ").strip()
        if mode == "0":
            return data
        if mode == "1":
            for r in data["rules"]:
                cond = " ИЛИ ".join("(" + " И ".join(f"{a['variable']}={a['value']}" for a in g["all"]) + ")" for g in r["conditions"])
                print(f"{r['id']} [{r['priority']}] ЕСЛИ {cond}, ТО {r['kind']} {r['target']}: {r['action']}")
            continue
        if mode not in {"2", "3", "4"}:
            print("Неизвестная команда.")
            continue
        try:
            ident = input("ID правила: ").strip().upper()
            if mode == "3":
                old = next((r for r in data["rules"] if r["id"] == ident), None)
                if old is None:
                    raise ValueError("Правило не найдено")
                print("Текущее правило:\n" + json.dumps(old, ensure_ascii=False))
            rule = None if mode == "4" else json.loads(input("Полный JSON-объект правила одной строкой: "))
            if mode == "4" and input("Удалить? [да/нет]: ").strip().lower() != "да":
                continue
            updated = edit(data, {"2": "add", "3": "replace", "4": "delete"}[mode], ident, rule)
            save(updated, path)
            data = load(path)
            print(f"БЗ сохранена. Правил: {len(data['rules'])}.")
        except (ValueError, OSError) as exc:
            print("Изменение отклонено: " + str(exc))


def test_suite(data):
    results = []
    for t in data["tests"]:
        actual = infer(data, t["facts"])
        ok = all(actual.get(k) == v for k, v in t["expected"].items())
        observed = {k: actual.get(k) for k in t["expected"]}
        results.append((t["id"], t["description"], ok, observed))
    def check(tid, desc, fn):
        try:
            ok, info = fn()
        except Exception as exc:
            ok, info = False, str(exc)
        results.append((tid, desc, bool(ok), info))
    def invalid_answer():
        answers = iter(["123", "да"])
        messages = []
        actual = ask(data["variables"][0], read=lambda _: next(answers), write=messages.append)
        return actual == "yes" and len(messages) == 1, {"answer": actual, "errors": messages}
    def trace_chain():
        r = infer(data, {"V06": "yes", "V07": "no"})
        phrase = why(data, r)
        ok = r["producers"].get("D01") == "R21" and r["fired"].index("R21") < r["fired"].index("R10") and all(x in phrase for x in ("V06", "V07", "D01", "R21", "R10"))
        return ok, r["fired"]
    def editor_reload():
        with TemporaryDirectory() as folder:
            path = Path(folder)/"knowledge.json"
            save(data, path)
            original = load(path)
            facts = {"V01": "no"}
            before = infer(original, facts)["recommendations"]
            rule = deepcopy(next(r for r in original["rules"] if r["id"] == "R04"))
            rule.update(id="R99", target="A04", priority=60)
            changed = edit(original, "add", "R99", rule)
            save(changed, path)
            added = infer(load(path), facts)["recommendations"]
            rule["target"] = "A05"
            save(edit(load(path), "replace", "R99", rule), path)
            replaced = infer(load(path), facts)["recommendations"]
            save(edit(load(path), "delete", "R99"), path)
            removed = infer(load(path), facts)["recommendations"]
            ok = before == ["A01"] and added == ["A04", "A01"] and replaced == ["A05", "A01"] and removed == before
            return ok, {"до":before, "добавление":added, "изменение":replaced, "удаление":removed}
    def cycle():
        d = deepcopy(data)
        d["derived"].append({"id":"D99","name":"Циклический тест","values":["yes"]})
        model=deepcopy(next(r for r in data["rules"] if r["id"]=="R21"))
        model.update(id="R98", target="D99", conditions=[{"all":[{"variable":"D01","value":"yes"}]}])
        d=edit(d,"add","R98",model)
        model=deepcopy(model)
        model.update(id="R99",target="D01",conditions=[{"all":[{"variable":"D99","value":"yes"}]}])
        d=edit(d,"add","R99",model)
        r=infer(d,{"V06":"yes","V07":"no"})
        return len(r["fired"]) == len(set(r["fired"])) and len(r["fired"]) <= len(d["rules"]) and set(["R98","R99"]).issubset(r["fired"]),r["fired"]
    def bad_rule():
        rule=deepcopy(data["rules"][0])
        rule["conditions"]=[{"all":[{"variable":"V99","value":"yes"}]}]
        try:
            edit(data,"replace",rule["id"],rule)
        except ValueError as exc:
            return "неизвестный факт" in str(exc), str(exc)
        return False,"Ошибочная БЗ принята"
    def suppression():
        rule=deepcopy(next(r for r in data["rules"] if r["id"]=="R04"))
        rule.update(id="R99",target="A02",priority=150)
        d=edit(data,"add","R99",rule)
        r=infer(d,{"V01":"no"})
        return r["recommendations"]==["A01"] and "R99" in r["suppressed"], {"recommendations":r["recommendations"],"suppressed":r["suppressed"]}
    def uncovered():
        d=edit(data,"delete","R20")
        facts={v["id"]:"yes" for v in d["variables"]}
        r=infer(d,facts)
        return r["status"]=="uncovered" and not r["recommendations"], r["status"]
    def repeat():
        facts={"V06":"yes","V07":"no"}
        before=infer(data,facts)
        after=infer(data,{"V06":"yes","V07":"yes"})
        return "D01" in before["facts"] and "D01" not in after["facts"] and "R10" not in after["fired"], {"before":before["fired"],"after":after["fired"]}
    check("T23","Некорректный ввод и повтор вопроса",invalid_answer)
    check("T24","Многошаговое объяснение",trace_chain)
    check("T25","Редактор: добавление, изменение, удаление и повторная загрузка",editor_reload)
    check("T26","Остановка при цикле продукций",cycle)
    check("T27","Отклонение некорректного правила",bad_rule)
    check("T28","Конфликт рекомендации и ограничения",suppression)
    check("T29","Нет решения при полностью заданных фактах и неполной БЗ",uncovered)
    check("T30","Повторный сеанс без устаревших промежуточных фактов",repeat)
    for ident, desc, ok, info in results:
        print(f"{ident} {'OK' if ok else 'FAIL'}: {desc}")
        print("  " + json.dumps(info, ensure_ascii=False))
    print(f"Пройдено: {sum(t[2] for t in results)}/{len(results)}")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kb", type=Path, default=BASE, help="Путь к БЗ JSON")
    parser.add_argument("--test", action="store_true", help="Запуск тестовых сценариев")
    parser.add_argument("--facts", help="JSON-объект входных фактов; вывести результат и объяснение")
    args = parser.parse_args()
    data = load(args.kb)
    if args.test:
        return 0 if all(t[2] for t in test_suite(data)) else 1
    if args.facts is not None:
        result = infer(data, json.loads(args.facts))
        print(summary(data, result))
        print(why(data, result))
        return 0
    while True:
        print(f"\nЭКСПЕРТНАЯ СИСТЕМА JARV ({len(data['rules'])} правил)")
        print("1. Диагностика  2. Редактор БЗ  3. Тесты  0. Выход")
        mode = input("Выбор: ").strip()
        if mode == "0":
            return 0
        if mode == "1":
            session(data)
        elif mode == "2":
            data = editor(data, args.kb)
        elif mode == "3":
            test_suite(data)
        else:
            print("Введите 0, 1, 2 или 3.")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as exc:
        print(f"Ошибка: {exc}")
        raise SystemExit(1)
    except (EOFError, KeyboardInterrupt):
        print("\nСеанс завершён.")
