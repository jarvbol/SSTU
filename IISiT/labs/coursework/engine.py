import json
from pathlib import Path
from collections import Counter

BASE = Path(__file__).with_name('knowledge.json')


def load(path=BASE):
    kb = json.loads(Path(path).read_text(encoding='utf-8'))
    validate(kb)
    return kb


def validate(kb):
    nodes = kb['nodes']; root = kb['root']; rules = kb['rules']
    source_ids = {s['id'] for s in kb['sources']}
    if root not in nodes or nodes[root]['kind'] != 'question':
        raise ValueError('Неверный корень')
    expected = set(); parents = Counter()
    for key, n in nodes.items():
        if key != n['id'] or n['kind'] not in ('question', 'diagnosis', 'clear'):
            raise ValueError('Неверный узел: ' + key)
        if not set(n['sources']) <= source_ids:
            raise ValueError('Неизвестный источник')
        opts = n.get('options', {})
        if n['kind'] == 'question':
            if key == root:
                if set(opts) != set(kb['categories']):
                    raise ValueError('Не покрыты категории')
            elif set(opts) not in ({'yes','no'}, {'yes','no','na'}):
                raise ValueError('Не покрыты ответы')
            for answer, target in opts.items():
                if target not in nodes:
                    raise ValueError('Неизвестный переход')
                expected.add((key, answer, target))
                parents[target] += 1
        elif opts:
            raise ValueError('Конечный узел имеет исходящие дуги')
    actual = {(r['node'],r['answer'],r['target']) for r in rules}
    if actual != expected or len(rules) != len(expected) or len({r['id'] for r in rules}) != len(rules):
        raise ValueError('Продукции не соответствуют дереву')
    active, seen = set(), set()
    def visit(k):
        if k in active:
            raise ValueError('Цикл в дереве')
        if k in seen:
            return
        active.add(k)
        for t in nodes[k].get('options', {}).values():
            visit(t)
        active.remove(k); seen.add(k)
    visit(root)
    if seen != set(nodes) or parents[root]:
        raise ValueError('Недостижимый узел или вход в корень')
    for k in nodes:
        if k != root and len({r['node'] for r in rules if r['target']==k}) != 1:
            raise ValueError('Узел имеет несколько родителей')
    return True


def infer(kb, answers):
    if not isinstance(answers, list) or len(answers) > len(kb['nodes']):
        raise ValueError('Ожидается список ответов')
    nodes = kb['nodes']; current = kb['root']; trace = []
    index = {(r['node'], r['answer']): r for r in kb['rules']}
    for i, a in enumerate(answers):
        if not isinstance(a, dict) or set(a) != {'node','answer'} or not isinstance(a['answer'],str) or a['node'] != current:
            raise ValueError('Ответ не соответствует текущему вопросу')
        n = nodes[current]
        if n['kind'] != 'question':
            raise ValueError('Вывод уже завершён')
        if a['answer'] == 'unknown':
            if i != len(answers)-1:
                raise ValueError('Нельзя продолжать после неизвестного ответа')
            return {'status':'unknown','node':n,'trace':trace,'meta':'M01','answers':answers}
        r = index.get((current,a['answer']))
        if r is None:
            raise ValueError('Недопустимый ответ')
        trace.append(dict(r, question=n['text']))
        current = r['target']
    n = nodes[current]
    status = n['kind']
    return {'status':status,'node':n,'trace':trace,'meta':'M03' if status=='clear' else None,'answers':answers}


def path_to(kb, target):
    if target not in kb['nodes']:
        raise ValueError('Неизвестная вершина')
    def walk(n):
        if n == target:
            return []
        for a,t in kb['nodes'][n].get('options',{}).items():
            p = walk(t)
            if p is not None:
                return [{'node':n,'answer':a}]+p
        return None
    return walk(kb['root'])
