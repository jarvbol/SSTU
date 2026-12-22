import argparse
import json
import math
import textwrap
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def unit(value, label):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f'{label}: требуется число от 0 до 1')
    return float(value)

def validate(data):
    nodes = {}
    for n in data['nodes']:
        i = n['id']
        if i in nodes:
            raise ValueError(f'Повтор ID: {i}')
        if n['kind'] not in ('input', 'intermediate', 'output'):
            raise ValueError(f'{i}: неизвестный тип')
        nodes[i] = n
    deps = {i: [] for i in nodes}
    degree = dict.fromkeys(nodes, 0)
    for i, n in nodes.items():
        edges = n.get('edges', [])
        if n['kind'] == 'input':
            if edges or 'op' in n:
                raise ValueError(f'{i}: у входа не должно быть операции или входящих дуг')
            continue
        op = n.get('op')
        if op not in ('single', 'and', 'or'):
            raise ValueError(f'{i}: операция не задана или неизвестна')
        if (op == 'single' and len(edges) != 1) or (op != 'single' and len(edges) < 2):
            raise ValueError(f'{i}: неверное число дуг')
        if op == 'and':
            unit(n.get('group_k'), f'{i}: kИ')
        seen = set()
        for e in edges:
            src = e['source']
            if src not in nodes:
                raise ValueError(f'{i}: неизвестный узел {src}')
            if src in seen:
                raise ValueError(f'{i}: повтор дуги {src}')
            seen.add(src)
            k = unit(e['k'], f'{src} -> {i}')
            if op == 'and' and k != 1:
                raise ValueError(f'{i}: у входящих дуг И должен быть k=1')
            deps[src].append(i)
            degree[i] += 1

    queue = deque(i for i in nodes if degree[i] == 0)
    order = []
    while queue:
        i = queue.popleft()
        order.append(i)
        for v in deps[i]:
            degree[v] -= 1
            if degree[v] == 0:
                queue.append(v)
    if len(order) != len(nodes):
        raise ValueError('Граф содержит цикл')
    return nodes, order

def combine(op, values, weights, group_k=1):
    if op == 'single':
        return weights[0] * values[0]
    if op == 'and':
        return group_k * min(values)
    if op == 'or':
        return 1 - math.prod(1 - k*q for k, q in zip(weights, values))
    raise ValueError('Неизвестная операция')

def evaluate(data, inputs):
    nodes, order = validate(data)
    required = {i for i, n in nodes.items() if n['kind'] == 'input'}
    missing, extra = required - inputs.keys(), inputs.keys() - required
    if missing or extra:
        raise ValueError(f'Отсутствуют: {sorted(missing)}; лишние: {sorted(extra)}')
    q = {i: unit(inputs[i], i) for i in required}
    for i in order:
        if i in q:
            continue
        n = nodes[i]
        q[i] = combine(n['op'], [q[e['source']] for e in n['edges']], [e['k'] for e in n['edges']], n.get('group_k', 1))
    return q

def ranking(data, q):
    return sorted((n['id'] for n in data['nodes'] if n['kind'] == 'output'), key=lambda i: (-q[i], i))

def leaders(data, q):
    ids = ranking(data, q)
    return [i for i in ids if math.isclose(q[i], q[ids[0]], abs_tol=1e-10, rel_tol=0)]

def show(data, q):
    nodes, order = validate(data)
    print('Расчёт узлов:')
    for i in order:
        n = nodes[i]
        if n['kind'] != 'input':
            terms = ', '.join(f"{e['source']}={q[e['source']]:.4f} (k={e['k']:g})" for e in n['edges'])
            group = f", kИ={n['group_k']:g}" if n['op'] == 'and' else ''
            print(f"  {i}: {n['op'].upper()}({terms}{group}) = {q[i]:.4f}")
    print('\nРанжирование:')
    for i in ranking(data, q):
        print(f"  {i} {q[i]:.4f}  {nodes[i]['name']}")
    best = leaders(data, q)
    print('Лидеры:', ', '.join(best))
    if q[best[0]] == 0:
        print('Ни одна гипотеза не имеет поддержки; нужны дополнительные проверки.')
    else:
        for i in best:
            print(f"{i}: {nodes[i]['recommendation']}")

def render(data, q, path, selected=None):
    import shutil
    import subprocess
    if not shutil.which('dot'):
        raise ValueError('Для SVG установите Graphviz: brew install graphviz')
    nodes, _ = validate(data)
    targets = selected or [i for i,n in nodes.items() if n['kind']=='output']
    needed = set()
    def visit(i):
        if i in needed: return
        needed.add(i)
        for e in nodes[i].get('edges',[]): visit(e['source'])
    for i in targets: visit(i)
    lines=['digraph G {','graph [rankdir=LR, bgcolor="white", nodesep=0.15, ranksep=0.70, pad=0.15];','node [fontname="DejaVu Sans", fontsize=11, shape=box, style="rounded,filled", color="#555555", fillcolor="white"];','edge [fontname="DejaVu Sans", fontsize=10, color="#444444", arrowsize=0.6];']
    for i,n in nodes.items():
        if i not in needed: continue
        label='\\n'.join([i+'  q='+f'{q[i]:.4f}']+textwrap.wrap(n['name'],30))
        fill={'input':'#eef3f8','intermediate':'#fff6de','output':'#e7f2e7'}[n['kind']]
        lines.append(f'{i} [label="{label}", fillcolor="{fill}"];')
        if n.get('op') in ('and','or'):
            op='И' if n['op']=='and' else 'ИЛИ'
            if n['op']=='and': op += f"\\nkИ={n['group_k']:g}"
            lines.append(f'gate_{i} [shape=ellipse, label="{op}", fillcolor="#fff6de"];')
            lines.append(f'gate_{i} -> {i} [label=""];')
    for i,n in nodes.items():
        if i not in needed: continue
        for e in n.get('edges',[]):
            dest=f'gate_{i}' if n['op'] in ('and','or') else i
            lines.append(f"{e['source']} -> {dest} [label=\"{e['k']:g}\"];")
    lines.append('}')
    subprocess.run(['dot','-Tsvg','-o',str(path)],input='\n'.join(lines),text=True,check=True)
    import re
    from html import unescape
    svg = Path(path).read_text(encoding='utf-8')
    curves = {}
    for title, d in re.findall(r'<g[^>]*class="edge">\s*<title>(.*?)</title>\s*<path[^>]* d="([^"]+)"', svg):
        coords = list(map(float, re.findall(r'-?\d+(?:\.\d+)?', d)))
        if len(coords) >= 8:
            pts = list(zip(coords[-8::2], coords[-7::2]))
            t = .77
            co = ((1-t)**3, 3*t*(1-t)**2, 3*t*t*(1-t), t**3)
            curves[unescape(title)] = tuple(sum(c*p[j] for c,p in zip(co,pts)) for j in (0,1))
    arcs = []
    for i in needed:
        n = nodes[i]
        if n.get('op') != 'and': continue
        pts = [curves.get(e['source']+'->gate_'+i) for e in n['edges']]
        if any(p is None for p in pts): continue
        pts.sort(key=lambda p:p[1])
        for (x1,y1),(x2,y2) in zip(pts,pts[1:]):
            arcs.append(f'<path d="M{x1:.2f},{y1:.2f} Q{(x1+x2)/2+8:.2f},{(y1+y2)/2:.2f} {x2:.2f},{y2:.2f}" stroke="#444444" stroke-width="1.3" fill="none"/>')
    end = svg.rfind('</g>')
    Path(path).write_text(svg[:end]+'\n'.join(arcs)+svg[end:],encoding='utf-8')
    print(f'Граф сохранён: {path}')

def tests(data, scenarios):
    from copy import deepcopy
    count=0
    def check(name, condition):
        nonlocal count
        if not condition: raise AssertionError(name)
        count += 1
        print('OK:', name)
    def rejects(name, fn):
        try: fn()
        except ValueError: check(name, True)
        else: check(name, False)
    for op,w,g,expected in [('single',[.9],1,.72),('or',[.9,.6],1,.804),('and',[1,1],.9,.45)]:
        x=[.8] if op=='single' else [.8,.5]
        check('Контроль методички '+op, math.isclose(combine(op,x,w,g),expected))
    for s in scenarios:
        q=evaluate(data,s['values'])
        check(s['id']+' ожидаемый лидер',leaders(data,q)==s['expected'])
    base=scenarios[0]['values']
    zero=evaluate(data,dict.fromkeys(base,0)); one=evaluate(data,dict.fromkeys(base,1))
    check('Все нули, все выходы равны', all(zero[i]==0 for i in ranking(data,zero)) and len(leaders(data,zero))==10)
    check('Все единицы, диапазон и два лидера', all(0<=v<=1 for v in one.values()) and leaders(data,one)==['r01','r07'])
    check('Ручной расчёт r03',math.isclose(evaluate(data,base)['r03'],.8955))
    check('Ручной расчёт вложенного g01/r06', math.isclose(evaluate(data,{**dict.fromkeys(base,0),'e10':.8,'e11':.5,'e19':.9})['r06'],.94*(1-(1-.95*.8)*(1-.9*.5))))
    for name,val in [('Отрицательное',-.1),('Больше 1',1.1),('NaN',float('nan')),('Неизвестное',None)]:
        rejects(name,lambda: evaluate(data,{**base,'e01':val}))
    rejects('Пропущенный вход',lambda: evaluate(data,{k:v for k,v in base.items() if k!='e01'}))
    rejects('Лишний вход',lambda: evaluate(data,{**base,'bad':0}))
    for name,change in [('Неизвестный узел',lambda n:n['edges'][0].update(source='bad')),('Нет операции',lambda n:n.pop('op')),('Цикл',lambda n:n['edges'][0].update(source='r01')),('Вес вне диапазона',lambda n:n['edges'][0].update(k=2))]:
        d=deepcopy(data); change(next(n for n in d['nodes'] if n['id']=='r01')); rejects(name,lambda:validate(d))
    d=deepcopy(data); next(n for n in d['nodes'] if n['id']=='r02')['edges'][0]['k']=.9
    rejects('Неверный вес дуги И',lambda:validate(d))
    print(f'Пройдено {count} проверок')

def main():
    p=argparse.ArgumentParser(description='И/ИЛИ-граф диагностики JARV')
    p.add_argument('--graph',type=Path,default=ROOT/'graph.json')
    p.add_argument('--scenarios',type=Path,default=ROOT/'scenarios.json')
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--scenario'); mode.add_argument('--demo',action='store_true'); mode.add_argument('--test',action='store_true'); mode.add_argument('--values',type=Path)
    p.add_argument('--render',type=Path,help='SVG-файл; для --demo создаётся отдельный SVG каждого сценария')
    a=p.parse_args()
    try:
        data=read_json(a.graph); nodes,_=validate(data); scenarios=read_json(a.scenarios)
        if a.test: tests(data,scenarios); return
        if a.demo or a.scenario:
            selected=[s for s in scenarios if a.demo or s['id']==a.scenario]
            if not selected: raise ValueError('Сценарий не найден')
            for s in selected:
                print('\n'+s['id']+' '+s['name']); q=evaluate(data,s['values']); show(data,q)
                print('Ожидание:',', '.join(s['expected']))
                if a.render: render(data,q,a.render.with_name(a.render.stem+'_'+s['id']+'.svg') if a.demo else a.render)
            return
        if a.values: values=read_json(a.values)
        else:
            print('Введите поддержку каждого признака: 0 = отсутствует, 1 = подтверждён. Неизвестное значение уточните; пустой ввод не заменяется нулём.')
            values={}
            for i,n in nodes.items():
                if n['kind']!='input': continue
                while True:
                    try: values[i]=unit(float(input(f"{i} {n['name']}: ").replace(',','.')),i); break
                    except ValueError: print('Требуется известное число от 0 до 1.')
        q=evaluate(data,values); show(data,q)
        if a.render: render(data,q,a.render)
    except (ValueError,KeyError,TypeError,OSError,EOFError) as e:
        p.exit(2,f'Ошибка: {e}\n')

if __name__=='__main__': main()
