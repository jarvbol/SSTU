import argparse
from collections import deque
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess

DATA = Path(__file__).with_name("network.json")


class SemanticNetwork:
    def __init__(self, data):
        errors = validate(data)
        if errors:
            raise ValueError("\n".join(errors))
        self.data = data
        self.nodes = {n["id"]: n for n in data["nodes"]}
        self.relations = {r["id"]: r for r in data["relations"]}
        self.edges = data["edges"]

    def neighbors(self, node, relation, direction="out"):
        self.require_node(node)
        if relation not in self.relations:
            raise ValueError(f"Неизвестное отношение: {relation}")
        if direction not in {"out", "in"}:
            raise ValueError("Направление: out или in")
        key, other = ("subject", "object") if direction == "out" else ("object", "subject")
        return [e[other] for e in self.edges if e[key] == node and e["relation"] == relation]

    def hierarchy(self, node, direction):
        self.require_node(node)
        if self.nodes[node]["type"] != "class":
            raise ValueError("Иерархический запрос применяется к классу")
        queue, seen, result = deque([node]), {node}, []
        while queue:
            for neighbor in self.neighbors(queue.popleft(), "subclass", direction):
                if neighbor not in seen:
                    seen.add(neighbor)
                    result.append(neighbor)
                    queue.append(neighbor)
        return result

    def ancestors(self, node):
        return self.hierarchy(node, "out")

    def descendants(self, node):
        return self.hierarchy(node, "in")

    def find_path(self, source, target):
        self.require_node(source)
        self.require_node(target)
        queue, previous = deque([source]), {source: None}
        while queue:
            current = queue.popleft()
            if current == target:
                chain = []
                while previous[current] is not None:
                    e = previous[current]
                    chain.append([e["subject"], e["relation"], e["object"]])
                    current = e["subject"]
                return chain[::-1]
            for e in self.edges:
                if e["subject"] == current and e["object"] not in previous:
                    previous[e["object"]] = e
                    queue.append(e["object"])
        return None

    def require_node(self, node):
        if node not in self.nodes:
            raise ValueError(f"Неизвестный узел: {node}")

    def query(self, q):
        kind = q["kind"]
        if kind == "neighbors":
            return self.neighbors(q["node"], q["relation"], q.get("direction", "out"))
        if kind == "ancestors":
            return self.ancestors(q["node"])
        if kind == "descendants":
            return self.descendants(q["node"])
        if kind == "path":
            return self.find_path(q["source"], q["target"])
        raise ValueError("Неизвестный вид запроса")

    def describe(self, result, kind):
        if kind == "path":
            if result is None:
                return "Направленный путь не найден."
            if not result:
                return "Начальный и конечный узлы совпадают (0 дуг)."
            return "\n".join(
                f"{a} {self.nodes[a]['label']} —[{self.relations[r]['label']}]→ "
                f"{b} {self.nodes[b]['label']}"
                for a, r, b in result
            )
        return "\n".join(f"{i} — {self.nodes[i]['label']}" for i in result) or "Нет результатов."


def validate(data):
    errors = []
    if not isinstance(data, dict):
        return ["Корень JSON должен быть объектом"]
    for key in ("nodes", "relations", "edges", "sources"):
        if not isinstance(data.get(key), list):
            errors.append(f"Отсутствует список {key}")
        elif any(not isinstance(item, dict) for item in data[key]):
            errors.append(f"Элементы {key} должны быть объектами")
    if errors:
        return errors

    def index(records, field):
        result = {}
        for item in records:
            i = item.get("id")
            if not isinstance(i, str) or not i:
                errors.append(f"Пустой или некорректный ID в {field}")
            elif i in result:
                errors.append(f"Дублирующийся ID в {field}: {i}")
            else:
                result[i] = item
        return result

    nodes, relations, sources = (index(data[k], k) for k in ("nodes", "relations", "sources"))
    types = {"class", "instance", "value"}
    hierarchy = {n: [] for n, x in nodes.items() if x.get("type") == "class"}
    membership = {n: [] for n, x in nodes.items() if x.get("type") == "instance"}

    def check_sources(item, name):
        refs = item.get("source_ids")
        if not isinstance(refs, list) or not refs or any(not isinstance(s, str) or s not in sources for s in refs):
            errors.append(f"Неизвестный или отсутствующий источник: {name}")

    for n, x in nodes.items():
        if x.get("type") not in types or not x.get("label") or not x.get("definition"):
            errors.append(f"Некорректный тип или описание узла: {n}")
        check_sources(x, n)
    for r, x in relations.items():
        if x.get("domain") not in types or x.get("range") not in types or not x.get("label"):
            errors.append(f"Некорректный паспорт отношения: {r}")
        for key in ("subject_classes", "object_classes"):
            allowed = x.get(key, [])
            if not isinstance(allowed, list) or any(c not in hierarchy for c in allowed):
                errors.append(f"Неизвестный допустимый класс: {r}/{key}")
    seen = set()
    checked = []
    for e in data["edges"]:
        a, r, b = (e.get(k) for k in ("subject", "relation", "object"))
        if not all(isinstance(x, str) for x in (a, r, b)):
            errors.append("Некорректный формат триплета")
            continue
        key = a, r, b
        if key in seen:
            errors.append(f"Повтор триплета: {key}")
        seen.add(key)
        check_sources(e, str(key))
        if a not in nodes or b not in nodes:
            errors.append(f"Неизвестный узел в триплете: {key}")
            continue
        if r not in relations:
            errors.append(f"Неизвестное отношение: {key}")
            continue
        rel = relations[r]
        if (nodes[a].get("type"), nodes[b].get("type")) != (rel.get("domain"), rel.get("range")):
            errors.append(f"Недопустимые типы концов: {key}")
            continue
        if r == "subclass" and a in hierarchy and b in hierarchy:
            hierarchy[a].append(b)
        elif r == "instance" and a in membership and b in hierarchy:
            membership[a].append(b)
        checked.append(key)
    for n, classes in membership.items():
        if not classes:
            errors.append(f"Не указан класс экземпляра: {n}")

    colors = {}
    def dfs(v):
        colors[v] = 1
        for w in hierarchy[v]:
            if colors.get(w, 0) == 1:
                return True
            if colors.get(w, 0) == 0 and dfs(w):
                return True
        colors[v] = 2
        return False
    if any(colors.get(v, 0) == 0 and dfs(v) for v in hierarchy):
        errors.append("Обнаружен цикл в иерархии подклассов")

    def classes_of(n):
        visited, queue = set(), deque(membership.get(n, []))
        while queue:
            c = queue.popleft()
            if c not in visited:
                visited.add(c)
                queue.extend(hierarchy.get(c, []))
        return visited
    for a, r, b in checked:
        rel = relations[r]
        for key, node in (("subject_classes", a), ("object_classes", b)):
            allowed = rel.get(key, [])
            if isinstance(allowed, list) and allowed and not classes_of(node).intersection(allowed):
                errors.append(f"Недопустимый предметный класс: {a}, {r}, {b} ({key})")
    return errors


def render_graph(network, output="graph.svg", scope="all", highlight=None, dpi=150):
    if not shutil.which("dot"):
        raise ValueError("Graphviz не установлен. На macOS: brew install graphviz")
    output = Path(output)
    fmt = output.suffix.lower().lstrip(".")
    if fmt not in {"svg", "png", "pdf"}:
        raise ValueError("Формат визуализации: svg, png или pdf")
    n, edges = network.nodes, network.edges
    if scope == "hierarchy":
        selected = {i for i, x in n.items() if x["type"] == "class"} | {"I02", "I05", "I08", "I01", "Q01"}
        edges = [e for e in edges if e["relation"] in {"subclass", "instance"} and e["subject"] in selected and e["object"] in selected]
    elif scope == "flow":
        types = {"hosted_on", "connects_to", "publishes_to", "subscribes_to", "served_by", "calls", "proxies_to"}
        edges = [e for e in edges if e["relation"] in types]
        selected = {v for e in edges for v in (e["subject"], e["object"])}
    elif scope == "diagnostics":
        edges = [e for e in edges if e["relation"] == "checks"]
        selected = {v for e in edges for v in (e["subject"], e["object"])}
    elif scope == "all":
        selected = set(n)
    else:
        raise ValueError("Неизвестная область графа")
    marked = {tuple(e) for e in (highlight or [])}
    esc = lambda x: json.dumps(str(x), ensure_ascii=False)
    colors = {"class": ("#dbeafe", "#2563eb"), "instance": ("#dcfce7", "#15803d"), "value": ("#fef3c7", "#b45309")}
    label_overrides = {"I09": "light_0000/state", "I10": "light_0000/command", "I06": "PostgreSQL\njarv-postgres"}
    lines = [
        'digraph G {',
        'graph [rankdir=TB, bgcolor="white", fontname="DejaVu Sans", nodesep=0.27, ranksep=0.67, pad=0.16, splines=polyline, outputorder=edgesfirst];',
        'node [shape=box, style="rounded,filled", fontname="DejaVu Sans", fontsize=10, margin="0.08,0.06"];',
        'edge [fontname="DejaVu Sans", fontsize=8, color="#64748b", fontcolor="#334155", arrowsize=0.65];'
    ]
    if scope == "flow":
        lines[1] = lines[1].replace("rankdir=TB", "rankdir=LR")
    for ident, node in n.items():
        if ident not in selected:
            continue
        fill, border = colors[node["type"]]
        if ident.startswith("Q"):
            fill, border = "#f3e8ff", "#7e22ce"
        label = ident + "\n" + label_overrides.get(ident, node["label"])
        lines.append(f'{esc(ident)} [label={esc(label)},fillcolor="{fill}",color="{border}"];')
    for e in edges:
        a, r, b = e["subject"], e["relation"], e["object"]
        label = network.relations[r]["label"]
        props = [f"label={esc(label)}"]
        if e.get("assumption"):
            props += ['style="dashed"']
        if (a, r, b) in marked:
            props += ['color="#dc2626"', 'fontcolor="#b91c1c"', 'penwidth=2.6']
        lines.append(f'{esc(a)} -> {esc(b)} [{",".join(props)}];')
    lines.append("}")
    output.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.run(["dot", f"-T{fmt}", f"-Gdpi={dpi}", "-o", str(output)], input="\n".join(lines), text=True, capture_output=True)
    if p.returncode:
        raise ValueError("Graphviz: " + p.stderr.strip())
    return output


def run_demo(network):
    results = []
    questions = {q["id"]: q for q in network.data["questions"]}
    for t in network.data["tests"]:
        q = questions.get(t.get("question"), t)
        actual = network.query(q["query"])
        ok = actual == t["expected"]
        desc = q.get("question", t.get("description", ""))
        print(f"{t['id']}: {desc}\n{network.describe(actual, q['query']['kind'])}\n{'OK' if ok else 'FAIL'}\n")
        results.append(dict(id=t["id"], description=desc, expected=t["expected"], actual=actual, passed=ok))
    bad_cases = [
        ("T09", "Дубль ID", lambda d: d["nodes"].append(deepcopy(d["nodes"][0])), "Дублирующийся ID"),
        ("T10", "Неизвестный узел", lambda d: d["edges"][0].update(object="MISSING"), "Неизвестный узел"),
        ("T11", "Неверный тип конца", lambda d: d["edges"][0].update(object="I01"), "Недопустимые типы концов"),
        ("T12", "Цикл подклассов", lambda d: d["edges"].append(dict(subject="C01", relation="subclass", object="C02", source_ids=["A01"], assumption=True)), "цикл"),
        ("T13", "Неверный предметный класс", lambda d: d["edges"].append(dict(subject="I05",relation="checks",object="I02",source_ids=["A01"],assumption=True)), "Недопустимый предметный класс"),
        ("T14", "Неизвестное отношение", lambda d: d["edges"][0].update(relation="bad"), "Неизвестное отношение"),
    ]
    for tid, desc, mutate, expected in bad_cases:
        d = deepcopy(network.data)
        mutate(d)
        errors = validate(d)
        ok = any(expected in e for e in errors)
        first = next((e for e in errors if expected in e), "Нет ожидаемой ошибки")
        print(f"{tid}: {desc}\n{first}\n{'OK' if ok else 'FAIL'}\n")
        results.append(dict(id=tid, description=desc, expected=expected, actual=first, passed=ok))
    print(f"Пройдено: {sum(r['passed'] for r in results)}/{len(results)}")
    return results


def menu(network):
    while True:
        print("\nСЕМАНТИЧЕСКАЯ СЕТЬ JARV\n1. Узлы\n2. Отношения\n3. Соседи\n4. Предки класса\n5. Потомки класса\n6. Направленный путь\n7. Визуализация\n8. Проверочные сценарии\n9. Проверка сети\n0. Выход")
        try:
            cmd = input("Выбор: ").strip()
            if cmd == "0":
                return
            if cmd == "1":
                for i, n in network.nodes.items():
                    print(f"{i:6} {n['type']:9} {n['label']}: {n['definition']}")
            elif cmd == "2":
                for i, r in network.relations.items():
                    print(f"{i:16} {r['label']} ({r['domain']} → {r['range']})")
            elif cmd == "3":
                node = input("ID узла: ").strip()
                relation = input("ID отношения: ").strip()
                direction = input("Направление out/in [out]: ").strip() or "out"
                print(network.describe(network.neighbors(node, relation, direction), "neighbors"))
            elif cmd in {"4", "5"}:
                node = input("ID класса: ").strip()
                result = network.ancestors(node) if cmd == "4" else network.descendants(node)
                print(network.describe(result, "hierarchy"))
            elif cmd == "6":
                source, target = input("Откуда (ID): ").strip(), input("Куда (ID): ").strip()
                result = network.find_path(source, target)
                print(network.describe(result, "path"))
                if result and input("Сохранить граф с выделенным путём? [y/N]: ").strip().lower() == "y":
                    print(render_graph(network, "path.svg", highlight=result).resolve())
            elif cmd == "7":
                scope = input("Область all/hierarchy/flow/diagnostics [all]: ").strip() or "all"
                output = input("Файл [graph.svg]: ").strip() or "graph.svg"
                print(render_graph(network, output, scope).resolve())
            elif cmd == "8":
                run_demo(network)
            elif cmd == "9":
                print("Ошибок нет." if not validate(network.data) else "\n".join(validate(network.data)))
            else:
                print("Введите число из меню.")
        except (ValueError, OSError) as exc:
            print(f"Ошибка: {exc}")
        except (EOFError, KeyboardInterrupt):
            print()
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("validate")
    sub.add_parser("demo")
    s = sub.add_parser("neighbors")
    s.add_argument("node"); s.add_argument("relation"); s.add_argument("--direction", choices=["out", "in"], default="out")
    for name in ("ancestors", "descendants"):
        sub.add_parser(name).add_argument("node")
    s = sub.add_parser("path")
    s.add_argument("source"); s.add_argument("target")
    s.add_argument("--highlight", metavar="SVG")
    s = sub.add_parser("render")
    s.add_argument("--scope", choices=["all", "hierarchy", "flow", "diagnostics"], default="all")
    s.add_argument("--output", default="graph.svg")
    args = parser.parse_args()
    try:
        data = json.loads(args.data.read_text(encoding="utf-8"))
        net = SemanticNetwork(data)
        if args.command == "validate":
            print(f"Ошибок нет. Узлов: {len(net.nodes)}, связей: {len(net.edges)}, отношений: {len(net.relations)}.")
        elif args.command == "demo":
            return 0 if all(r["passed"] for r in run_demo(net)) else 1
        elif args.command == "render":
            print(render_graph(net, args.output, args.scope).resolve())
        elif args.command in {"neighbors", "ancestors", "descendants", "path"}:
            q = vars(args).copy()
            q["kind"] = args.command
            result = net.query(q)
            print(net.describe(result, args.command))
            if args.command == "path" and args.highlight and result is not None:
                print(render_graph(net, args.highlight, highlight=result).resolve())
        else:
            menu(net)
    except (ValueError, KeyError, OSError, TypeError) as exc:
        print(f"Ошибка: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
