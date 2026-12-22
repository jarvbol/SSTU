from .kb import validate

CHECK_ORDER = ["V01", "V02", "V03", "V04", "V06", "V05", "V07", "V08", "V09", "V10", "V11", "V12"]


def infer(data, answers):
    validate(data)
    inputs = {v["id"]: v for v in data["variables"]}
    if not isinstance(answers, dict):
        raise ValueError("Факты должны быть объектом")
    for v, val in answers.items():
        if v not in inputs or val not in inputs[v]["values"]:
            raise ValueError(f"Недопустимый входной факт: {v}={val}")

    facts = dict(answers)
    trace, seen, producers = [], set(), {}
    result = {
        "recommendations": [], "clarify": [], "excluded": [], "no_issue": False,
        "tie": False, "status": "insufficient", "missing": [], "fired": [],
        "facts": facts, "answers": dict(answers), "trace": trace,
        "producers": producers, "suppressed": [], "conflicts": [],
    }

    for a, b in [("V01", "V02"), ("V02", "V03"), ("V03", "V04"), ("V06", "V07"), ("V07", "V09")]:
        if facts.get(a) == "no" and facts.get(b) == "yes":
            result["conflicts"].append((a, b))
    if result["conflicts"]:
        result["status"] = "inconsistent"
        return result


    rules = sorted(data["rules"], key=lambda r: (-r["priority"], r["id"]))
    while True:
        candidate = None
        for r in rules:
            if r["id"] in seen:
                continue
            matched = [g["all"] for g in r["conditions"]
                       if all(a["variable"] in facts and facts[a["variable"]] == a["value"] for a in g["all"])]
            if matched:
                candidate = (r, matched[0])  
                break
        if candidate is None:
            break
        r, branch = candidate
        ident = r["id"]
        seen.add(ident)
        trace.append({"id": ident, "conditions": branch, "kind": r["kind"],
                      "target": r["target"], "priority": r["priority"], "action": r["action"]})
        if r["kind"] == "derive" and r["target"] not in facts:
            facts[r["target"]] = "yes"
            producers[r["target"]] = ident
    result["fired"] = [t["id"] for t in trace]


    excluded = {a for t in trace if t["kind"] == "exclude" for a in t["target"]}
    rec = {}
    clarify = {}
    for t in trace:
        if t["kind"] == "recommend":
            a = t["target"]
            if a in excluded:
                result["suppressed"].append(t["id"])
            else:
                rec[a] = max(rec.get(a, t["priority"]), t["priority"])
        elif t["kind"] == "clarify":
            v = t["target"]
            if facts.get(v) in (None, "unknown"):
                clarify[v] = max(clarify.get(v, t["priority"]), t["priority"])
    result["excluded"] = sorted(excluded)
    result["recommendations"] = sorted(rec, key=lambda a: (-rec[a], a))
    result["clarify"] = sorted(clarify, key=lambda v: (-clarify[v], v))
    result["tie"] = bool(rec) and sum(p == max(rec.values()) for p in rec.values()) > 1

    result["no_issue"] = not rec and not clarify and not excluded and any(t["kind"] == "no_issue" for t in trace)
    if rec:
        result["status"] = "recommendation"
    elif clarify:
        result["status"] = "clarification"
    elif result["no_issue"]:
        result["status"] = "no_issue"
    else:
        for v in CHECK_ORDER + sorted(inputs.keys() - set(CHECK_ORDER)):
            if v not in inputs:
                continue
            if v == "V05" and not (facts.get("V04") == "yes" and facts.get("V06") == "no"):
                continue
            if facts.get(v) in (None, "unknown"):
                result["missing"] = [v]
                break
        result["status"] = "insufficient" if result["missing"] else "uncovered"
    return result
