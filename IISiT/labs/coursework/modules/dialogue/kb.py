import json
from pathlib import Path
from copy import deepcopy
from tempfile import NamedTemporaryFile

BASE = Path(__file__).with_name("knowledge.json")


def index(records, section):
    if not isinstance(records, list):
        raise ValueError(f"{section}: ожидался список")
    result = {}
    for rec in records:
        if not isinstance(rec, dict):
            raise ValueError(f"{section}: ожидался объект")
        ident = rec.get("id")
        if not isinstance(ident, str) or not ident or ident in result:
            raise ValueError(f"{section}: пустой или повторный ID {ident!r}")
        result[ident] = rec
    return result


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("Корень БЗ должен быть объектом JSON")
    inputs = index(data.get("variables"), "variables")
    derived = index(data.get("derived"), "derived")
    alternatives = index(data.get("alternatives"), "alternatives")
    rules = index(data.get("rules"), "rules")
    knowledge = index(data.get("knowledge"), "knowledge")
    sources = index(data.get("sources"), "sources")
    if inputs.keys() & derived.keys():
        raise ValueError("Входные и промежуточные факты имеют общие ID")
    variables = inputs | derived
    for ident, var in variables.items():
        required = ["yes", "no", "unknown"] if ident in inputs else ["yes"]
        if var.get("values") != required or not isinstance(var.get("name"), str):
            raise ValueError(f"{ident}: некорректный паспорт факта")
        if ident in inputs and not isinstance(var.get("question"), str):
            raise ValueError(f"{ident}: отсутствует вопрос")
    for ident, alt in alternatives.items():
        if not isinstance(alt.get("name"), str):
            raise ValueError(f"{ident}: нет названия альтернативы")
    for ident, k in knowledge.items():
        refs = k.get("source_ids")
        if not isinstance(refs, list) or not refs or any(not isinstance(s, str) or s not in sources for s in refs):
            raise ValueError(f"{ident}: неверная ссылка на источник")
    for ident, r in rules.items():
        priority, kind, target = r.get("priority"), r.get("kind"), r.get("target")
        if type(priority) is not int or not isinstance(r.get("action"), str) or not r["action"].strip():
            raise ValueError(f"{ident}: некорректный приоритет или действие")
        if kind == "derive":
            valid = isinstance(target, str) and target in derived
        elif kind == "recommend":
            valid = isinstance(target, str) and target in alternatives
        elif kind == "exclude":
            valid = isinstance(target, list) and bool(target) and all(isinstance(t, str) and t in alternatives for t in target)
        elif kind == "clarify":
            valid = isinstance(target, str) and target in inputs
        elif kind == "no_issue":
            valid = target is None
        else:
            valid = False
        if not valid:
            raise ValueError(f"{ident}: недопустимый вид или цель правила")
        groups = r.get("conditions")
        if not isinstance(groups, list) or not groups:
            raise ValueError(f"{ident}: отсутствуют группы условий")
        for group in groups:
            atoms = group.get("all") if isinstance(group, dict) else None
            if not isinstance(atoms, list) or not atoms:
                raise ValueError(f"{ident}: пустая группа И")
            seen = set()
            for a in atoms:
                v, value = (a.get("variable"), a.get("value")) if isinstance(a, dict) else (None, None)
                if not isinstance(v, str) or v not in variables or value not in variables[v]["values"]:
                    raise ValueError(f"{ident}: неизвестный факт или значение {v}={value}")
                if v in seen:
                    raise ValueError(f"{ident}: повтор переменной в группе И: {v}")
                seen.add(v)
        refs = r.get("knowledge")
        if not isinstance(refs, list) or not refs or any(not isinstance(k, str) or k not in knowledge for k in refs):
            raise ValueError(f"{ident}: неизвестный паспорт знания")
    return data


def load(path=BASE):
    return validate(json.loads(Path(path).read_text(encoding="utf-8")))


def edit(data, operation, rule_id, rule=None):
    """Правим копию; исходная БЗ сохраняется при ошибке."""
    updated = deepcopy(data)
    rules = updated["rules"]
    found = next((i for i, row in enumerate(rules) if row["id"] == rule_id), None)
    if operation == "add":
        if found is not None:
            raise ValueError("Правило с таким ID существует")
        if not isinstance(rule, dict) or rule.get("id") != rule_id:
            raise ValueError("ID нового правила не совпадает")
        rules.append(rule)
    elif operation == "replace":
        if found is None or not isinstance(rule, dict) or rule.get("id") != rule_id:
            raise ValueError("Правило не найдено или изменён ID")
        rules[found] = rule
    elif operation == "delete":
        if found is None:
            raise ValueError("Правило не найдено")
        del rules[found]
    else:
        raise ValueError("Неизвестная операция")
    return validate(updated)


def save(data, path=BASE):
    validate(data)
    path = Path(path)

    tmp = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        tmp.replace(path)
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()
