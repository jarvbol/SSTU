import argparse
import json
import math
from bisect import bisect_right
from pathlib import Path

TERMS = ('L', 'M', 'H')
LABELS = {'L': 'низкая', 'M': 'средняя', 'H': 'высокая'}


def number(value, low, high):
    if isinstance(value, bool):
        raise ValueError('Ожидается число')
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise ValueError('Ожидается число') from None
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'Значение должно быть в [{low}; {high}]')
    return value


def votes(grid, expert):
    a, b, c, d = expert
    return {'L': [int(t <= a) for t in grid],
            'M': [int(b <= t <= c) for t in grid],
            'H': [int(t >= d) for t in grid]}


def average(spec):
    forms = [votes(spec['grid'], e) for e in spec['experts']]
    return {t: [sum(f[t][i] for f in forms) / len(forms)
                for i in range(len(spec['grid']))] for t in TERMS}


def interpolate(grid, values, x):
    x = number(x, grid[0], grid[-1])
    if x == grid[-1]:
        return values[-1]
    i = bisect_right(grid, x) - 1
    return values[i] + (values[i+1] - values[i]) * (x-grid[i]) / (grid[i+1]-grid[i])


def memberships(grid, curves, x):
    return {t: interpolate(grid, curves[t], x) for t in TERMS}


def check_curves(grid, curves):
    if len(grid) < 2 or any(not math.isfinite(v) for v in grid) or any(a >= b for a,b in zip(grid,grid[1:])):
        raise ValueError('Некорректная сетка')
    if set(curves) != set(TERMS) or any(len(v) != len(grid) for v in curves.values()):
        raise ValueError('Некорректный набор функций')
    for values in curves.values():
        for v in values:
            number(v, 0, 1)
    if any(max(curves[t][i] for t in TERMS) <= 0 for i in range(len(grid))):
        raise ValueError('Обнаружена точка без активных термов')


def load_model(path=None):
    model = json.loads(Path(path or Path(__file__).with_name('model.json')).read_text(encoding='utf-8'))
    for key, bounds in [('x',(0,100)), ('y',(0,60))]:
        spec = model['inputs'][key]
        grid = spec['grid']
        if (grid[0],grid[-1]) != bounds or len(spec['experts']) < 5:
            raise ValueError('Неверная шкала или число экспертов')
        for e in spec['experts']:
            if len(e) != 4 or any(v not in grid for v in e) or e[1] > e[2]:
                raise ValueError('Некорректные границы оценок')
        spec['memberships'] = average(spec)
        check_curves(grid, spec['memberships'])
    out = model['output']
    check_curves(out['grid'],out['memberships'])
    if (out['grid'][0],out['grid'][-1]) != (0,100) or out['step'] != 0.1:
        raise ValueError('Неверная выходная шкала')
    rules = model['rules']
    if len(rules) != 3 or any(len(row) != 3 or any(t not in TERMS for t in row) for row in rules):
        raise ValueError('Матрица правил должна содержать все 9 сочетаний')
    return model


def interpretation(degrees):
    best = max(degrees.values())
    return [t for t in TERMS if math.isclose(degrees[t], best, rel_tol=0, abs_tol=1e-9)]


def trapz(xs, ys):
    return sum((b-a)*(u+v)/2 for a,b,u,v in zip(xs,xs[1:],ys,ys[1:]))


def infer(model, x, y):
    inputs = model['inputs']
    mx = memberships(inputs['x']['grid'],inputs['x']['memberships'],x)
    my = memberships(inputs['y']['grid'],inputs['y']['memberships'],y)
    activations = []
    for i,a in enumerate(TERMS):
        for j,b in enumerate(TERMS):
            c = model['rules'][i][j]
            activations.append((f'R{i*3+j+1:02}',a,b,c,min(mx[a],my[b])))
    out = model['output']
    n = round(100 / out['step'])
    zs = [i*100/n for i in range(n+1)]
    heights = {t:max((r[4] for r in activations if r[3]==t), default=0) for t in TERMS}
    curves = {t:[min(heights[t],interpolate(out['grid'],out['memberships'][t],z)) for z in zs] for t in TERMS}
    agg = [max(v) for v in zip(*(curves[t] for t in TERMS))]
    area = trapz(zs,agg)
    result = {'mx':mx,'my':my,'rules':activations,'heights':heights,'zs':zs,'curves':curves,'agg':agg,'area':area}
    if area <= 0:
        return dict(result,z=None,degrees={},terms=[])
    z = trapz(zs,[a*b for a,b in zip(zs,agg)])/area
    degrees = memberships(out['grid'],out['memberships'],z)
    return dict(result,z=z,degrees=degrees,terms=interpretation(degrees))


def fmt(values):
    return '  '.join(f'{t}={values[t]:.4f}' for t in TERMS)


def show(model,x,y):
    r = infer(model,x,y)
    print(f'Входы: x={x:g} %, y={y:g} мин')
    print('Фаззификация x:',fmt(r['mx']))
    print('Фаззификация y:',fmt(r['my']))
    print('Активные правила:')
    for rid,a,b,c,alpha in r['rules']:
        if alpha > 0:
            print(f'  {rid}: {a} И {b} -> {c}; alpha={alpha:.4f}')
    print('Высоты выходных термов:',fmt(r['heights']))
    print(f"Площадь: {r['area']:.4f}")
    if r['z'] is None:
        print('Нет активных правил')
        return r
    print(f"Критичность: {r['z']:.4f} / 100")
    print('Принадлежность результата:',fmt(r['degrees']))
    print('Интерпретация:', ' / '.join(LABELS[t] for t in r['terms']))
    if len(r['terms']) > 1:
        print('Неоднозначная интерпретация: равные степени принадлежности')
    return r


def plot(model, directory, x=35, y=35):
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        raise ValueError('Для графиков установите matplotlib: python3 -m pip install matplotlib') from None
    directory = Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    names = {'L':'Низкая','M':'Средняя','H':'Высокая'}
    styles = {'L':'-','M':'--','H':'-.'}
    for key,spec in [('x',model['inputs']['x']),('y',model['inputs']['y']),('z',model['output'])]:
        fig,ax=plt.subplots(figsize=(7.5,2.8),layout='constrained')
        for t in TERMS:
            ax.plot(spec['grid'],spec['memberships'][t],styles[t],marker='o',label=f'{t}: {names[t]}')
        ax.set(xlabel=f"{spec['name']}, {spec['unit']}",ylabel='μ',ylim=(-.03,1.05),xlim=(spec['grid'][0],spec['grid'][-1]))
        ax.set_xticks(spec['grid']);ax.grid(alpha=.25);ax.legend(loc='upper center',ncol=3,fontsize=9)
        fig.savefig(directory/f'{key}.png',dpi=180);plt.close(fig)
    r=infer(model,x,y)
    fig,ax=plt.subplots(figsize=(7.5,3.2),layout='constrained')
    for t in TERMS:
        ax.plot(r['zs'],r['curves'][t],styles[t],label=f'{t}: отсечение')
    ax.fill_between(r['zs'],r['agg'],alpha=.16,label='Агрегирование')
    if r['z'] is not None:
        ax.axvline(r['z'],color='black',linestyle=':',label=f"z* = {r['z']:.2f}")
    ax.set(xlabel='Критичность, балл',ylabel='μ',ylim=(-.03,1.05),xlim=(0,100));ax.grid(alpha=.25);ax.legend(fontsize=8,ncol=2)
    fig.savefig(directory/'inference.png',dpi=180);plt.close(fig)


def tests(model):
    import copy
    count=0
    def check(condition,name):
        nonlocal count
        if not condition:
            raise AssertionError(name)
        count+=1
        print(f'OK {name}')
    def rejects(fn,name):
        try: fn()
        except ValueError: check(True,name)
        else: check(False,name)
    for s in model['scenarios']:
        r=infer(model,s['x'],s['y'])
        check(r['terms']==[s['expected']],s['id']+' ожидаемый терм')
    for x,y,t in [(0,0,'L'),(100,60,'H'),(0,60,'M'),(100,0,'M')]:
        check(infer(model,x,y)['terms']==[t],f'Граница {x}, {y}')
    for x,y in [(-1,0),(101,1),(0,-1),(0,61),(math.nan,1),(1,math.inf),('abc',1),(True,0)]:
        rejects(lambda:infer(model,x,y),f'Отказ при {x}, {y}')
    for key in ('x','y'):
        spec=model['inputs'][key]
        check(all(max(memberships(spec['grid'],spec['memberships'],spec['grid'][0]+i*(spec['grid'][-1]-spec['grid'][0])/100).values())>0 for i in range(101)),key+' покрытие')
    bad=copy.deepcopy(model)
    bad['inputs']['x']['memberships']={t:[0]*len(bad['inputs']['x']['grid']) for t in TERMS}
    check(infer(bad,50,25)['z'] is None,'Нет активных правил: защитная ветвь')
    rejects(lambda:check_curves(bad['inputs']['x']['grid'],bad['inputs']['x']['memberships']),'Отклонение модели без покрытия')
    check(interpretation({'L':.5,'M':.5,'H':0})==['L','M'],'Равные степени принадлежности')
    check(math.isclose(infer(model,10,5)['z'],650/35,abs_tol=0.0001),'Ручной расчёт центра тяжести S1')
    check(math.isclose(interpolate([0,10],[0,.6],5),.3),'Линейная интерполяция')
    r=infer(model,35,35)
    check(all(0<=v<=1 for v in r['agg']) and 0<=r['z']<=100,'Диапазоны выхода')
    check(math.isclose(r['mx']['M'],.9) and math.isclose(r['my']['H'],.5),'Контроль фаззификации S4')
    check(math.isclose(r['heights']['M'],.9),'Контроль активации S4')
    print(f'Пройдено проверок: {count}')


def main():
    parser=argparse.ArgumentParser(description='Оценка критичности JARV: Мамдани')
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--demo',action='store_true');group.add_argument('--test',action='store_true')
    group.add_argument('--values',nargs=2,type=float,metavar=('X','Y'))
    parser.add_argument('--plot',metavar='DIR',help='Сохранить графики; без --values используется S4')
    args=parser.parse_args()
    model=load_model()
    if args.test: tests(model)
    elif args.demo:
        for s in model['scenarios']:
            print(f"\n{s['id']}: {s['name']}")
            r=show(model,s['x'],s['y']);print('Ожидание:',LABELS[s['expected']]);print('Совпадение:',r['terms']==[s['expected']])
    elif args.values:
        show(model,*args.values)
    elif not args.plot:
        def ask(label,hi):
            while True:
                try:return number(input(label).replace(',','.'),0,hi)
                except ValueError as e:print(e)
        while True:
            try:
                x=ask('Доля затронутых устройств, % [0;100]: ',100)
                y=ask('Длительность сбоя, мин [0;60]: ',60)
                show(model,x,y)
                if input('Повторить? [да/нет]: ').strip().lower() not in ('да','д','y','yes'):break
            except (EOFError,KeyboardInterrupt):
                print('\nЗавершено');break
    if args.plot:
        plot(model,args.plot,*(args.values or (35,35)))
        print('Графики сохранены:',args.plot)


if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,TypeError) as e:raise SystemExit(f'Ошибка: {e}')
