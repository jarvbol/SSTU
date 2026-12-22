import argparse
import re
import sys
import unittest
from .kb import load
from .inference import infer
from .explain import summary, why, VALUES

YES = {'да', 'ага', 'верно', 'успешно', 'есть', 'работает', 'подключено',
       'все в порядке', 'питание в норме', 'запустилось', 'подключился',
       'ip получен', 'соединение установлено', 'connect принят', 'принят',
       'сообщение получено', 'топик совпадает', 'запрос успешен'}
NO = {'нет', 'неа', 'не работает', 'отказ', 'не удалось', 'не запустилось',
      'не подключился', 'ip не получен', 'соединение не установлено',
      'connect отклонен', 'отклонен', 'явный отказ', 'топик не совпадает',
      'сообщение не получено', 'запрос неуспешен'}
UNKNOWN = {'?', 'неизвестно', 'не знаю', 'не проверял', 'не проверяла', 'пропустить'}

SPECIFIC = {
    'V01': {'питание в норме': 'yes', 'питания нет': 'no'},
    'V02': {'запустилось': 'yes', 'не запустилось': 'no'},
    'V03': {'подключился': 'yes', 'не подключился': 'no', 'подключено': 'yes'},
    'V04': {'ip получен': 'yes', 'ip не получен': 'no'},
    'V05': {'сеть': 'yes', 'брокер': 'no', 'оба': 'unknown'},
    'V06': {'соединение установлено': 'yes', 'соединение не установлено': 'no', 'тайм-аут': 'no', 'таймаут': 'no'},
    'V07': {'connect принят': 'yes', 'принят': 'yes', 'connect отклонен': 'no', 'отклонен': 'no', 'явный отказ': 'no', 'тайм-аут': 'unknown', 'таймаут': 'unknown'},
    'V08': {'топик совпадает': 'yes', 'топик не совпадает': 'no'},
    'V09': {'сообщение получено': 'yes', 'сообщение не получено': 'no'},
    'V10': {'запрос успешен': 'yes', 'запрос неуспешен': 'no'},
}
GENERIC_YES = YES - set().union(*(set(x) for x in SPECIFIC.values()))
GENERIC_NO = NO - set().union(*(set(x) for x in SPECIFIC.values()))


def norm(text):
    return ' '.join(text.lower().replace('ё', 'е').strip().strip('!.').split())


def parse_answer(slot, text):
    t = norm(text)
    if t in UNKNOWN:
        return 'unknown'
    if t in SPECIFIC.get(slot, {}):
        return SPECIFIC[slot][t]
    if t in GENERIC_YES:
        return 'yes'
    if t in GENERIC_NO:
        return 'no'
    return None


PREREQUISITES = {
    'V02': ('V01',), 'V03': ('V02',), 'V04': ('V03',),
    'V06': ('V04',), 'V07': ('V06',), 'V08': ('V07',),
    'V09': ('V07', 'V08'), 'V12': ('V09', 'V10'),
}
ORDER = ('V01', 'V02', 'V03', 'V04', 'V06', 'V05', 'V07', 'V08', 'V09', 'V10', 'V11', 'V12')

DESCENDANTS = {v: set() for v in ORDER}
for v in reversed(ORDER):
    for parent in PREREQUISITES.get(v, ()):
        DESCENDANTS[parent].update({v} | DESCENDANTS[v])
DESCENDANTS['V06'].add('V05')
for v in ('V01', 'V02', 'V03', 'V04'):
    DESCENDANTS[v].add('V05')


class Dialogue:
    def __init__(self, data=None):
        self.data = load() if data is None else data
        self.variables = {v['id']: v for v in self.data['variables']}
        self.reset()

    def reset(self):
        self.facts = {}
        self.issue = ''
        self.history = []
        self.pending = None
        self.result = infer(self.data, self.facts)
        self.finished = False

    def greeting(self):
        return 'Здравствуйте. Опишите неисправность умного дома JARV.'

    def prompt(self):
        if self.pending:
            return self.variables[self.pending]['question']
        return 'Напишите «почему», «факты», «исправить Vxx: ответ» или «новый сеанс».' if self.finished else self.greeting()

    def eligible(self, v):
        if v == 'V05':
            return self.facts.get('V04') == 'yes' and self.facts.get('V06') == 'no'
        return all(self.facts.get(p) == 'yes' for p in PREREQUISITES.get(v, ()))

    def advance(self):
        self.result = infer(self.data, self.facts)
        self.pending = None
        self.finished = False
        r = self.result
        if r['status'] == 'inconsistent':
            self.finished = True
            return summary(self.data, r).strip() + '\n' + self.prompt()

        candidates = list(dict.fromkeys(r['clarify'] + list(ORDER)))
        if not r['recommendations'] and not r['no_issue']:
            self.pending = next((v for v in candidates if v not in self.facts and self.eligible(v)), None)
        if self.pending:
            return self.prompt()
        self.finished = True
        if not r['recommendations'] and not r['no_issue']:
            missing = [v for v in ORDER if self.facts.get(v) == 'unknown']
            msg = 'Недостаточно данных для обоснованной рекомендации.' if missing or r['missing'] else 'Комбинация фактов не покрыта правилами.'
            if missing:
                msg += ' Неизвестные проверки: ' + ', '.join(missing) + '.'
        else:
            msg = summary(self.data, r).strip()
        return msg + '\n' + self.prompt()

    def respond(self, text):
        reply = self._respond(text)
        self.history.append((text, reply))
        return reply

    def _respond(self, text):
        t = norm(text)
        if t in {'новый сеанс', 'сначала', '/reset'}:
            self.reset()
            return self.greeting()
        if t in {'почему', 'почему?', 'объясни', '/why'}:
            return why(self.data, self.result).strip() + '\n' + self.prompt()
        if t in {'факты', 'контекст', '/facts'}:
            facts = '; '.join(f'{k} ({self.variables[k]["name"]}): {VALUES[v]}' for k,v in self.facts.items()) or 'Пока нет.'
            return f'Обращение: {self.issue.rstrip(".!?") or "не указано"}.\nФакты: {facts}\n' + self.prompt()
        if t in {'помощь', 'как проверить', 'как проверить?', '/help'}:
            detail = self.variables[self.pending]['check'] if self.pending else 'Используйте только результаты разрешённых проверок.'
            return detail + '\n' + self.prompt()
        if t in {'источники', '/sources'}:
            ids = {k for tr in self.result['trace'] for r in self.data['rules'] if r['id'] == tr['id'] for k in r['knowledge']}
            src = {s for k in self.data['knowledge'] if k['id'] in ids for s in k['source_ids']}
            lines = [f'{s["id"]}: {s["title"]} {s.get("url", "")}' for s in self.data['sources'] if s['id'] in src]
            return ('\n'.join(lines) or 'Пока нет сработавших правил со ссылками.') + '\n' + self.prompt()
        if t in {'история', '/history'}:
            return ('\n'.join(f'Вы: {u}\nJARV: {a}' for u,a in self.history) or 'История пуста.') + '\n' + self.prompt()
        correction = re.fullmatch(r'исправить\s+(v\d{2})\s*[:=]\s*(.+)', t)
        if correction:
            v = correction[1].upper()
            answer = parse_answer(v, correction[2])
            if v not in self.facts or answer is None:
                return 'Укажите ID ранее введённого факта и однозначный ответ.\n' + self.prompt()
            if answer != self.facts[v]:
                for child in DESCENDANTS[v]:
                    self.facts.pop(child, None)
                self.facts[v] = answer
            return f'Факт {v} исправлен: {VALUES[answer]}. Зависимые проверки при изменении сброшены.\n' + self.advance()
        if re.search(r'\b(погод\w*|футбол\w*|анекдот\w*|рецепт\w*|фильм\w*)\b', t):
            return 'Этот вопрос вне области диагностики JARV. Вернёмся к текущему обращению.\n' + self.prompt()
        if not t:
            return 'Введите сообщение.\n' + self.prompt()
        if not self.issue:
            if not re.search(r'\b(свет\w*|ламп\w*|устройств\w*|датчик\w*|сервер\w*|mqtt|wi-fi|wifi|jarv|esp32\S*|сайт\w*|приложен\w*|камер\w*|сбой\w*|телеметри\w*|брокер\w*|postgresql|api)\b', t):
                return 'Уточните, какой компонент умного дома не работает.\n' + self.prompt()
            self.issue = text.strip()
            return 'Обращение принято. Проверим доступные диагностические признаки.\n' + self.advance()
        if self.finished:
            return 'Текущий опрос завершён. Можно запросить объяснение или изменить факт.\n' + self.prompt()
        answer = parse_answer(self.pending, text)
        if answer is None:
            return 'Ответ неоднозначен или не относится к текущей проверке. Уточните: да, нет или неизвестно.\n' + self.prompt()
        v = self.pending
        self.facts[v] = answer
        return f'Зафиксировано: {v} = {VALUES[answer]}.\n' + self.advance()


DEMO = ['Свет на кухне не включается.', 'Питание в норме', 'запустилось', 'вроде да',
        'подключился', 'Какая сегодня погода?', 'IP получен', 'соединение установлено',
        'как проверить?', 'CONNECT отклонён', 'почему', 'факты']


def demo():
    chat = Dialogue()
    print('JARV:', chat.greeting())
    for text in DEMO:
        print('Вы:', text)
        print('JARV:', chat.respond(text))


class Tests(unittest.TestCase):
    def setUp(self):
        self.c = Dialogue()
        self.c.respond('Свет не включается')
    def send(self, *texts):
        for t in texts:
            self.c.respond(t)
    def test_normal_mqtt(self):
        self.send('да', 'да', 'да', 'да', 'да', 'CONNECT отклонён')
        self.assertEqual(self.c.result['recommendations'], ['A03'])
        self.assertIn('R21', self.c.respond('почему'))
        self.assertIn('R10', self.c.respond('почему'))
    def test_ambiguous(self):
        self.c.respond('наверное да'); self.assertEqual(self.c.facts, {}); self.assertEqual(self.c.pending, 'V01')
    def test_mixed_answer(self):
        self.c.respond('да и нет'); self.assertFalse(self.c.facts)
    def test_offtopic(self):
        self.send('да', 'да'); snapshot = dict(self.c.facts)
        self.assertIn('вне области', self.c.respond('Какая погода?'))
        self.assertEqual(self.c.facts, snapshot); self.assertEqual(self.c.pending, 'V03')
        self.c.respond('да'); self.assertEqual(self.c.pending, 'V04')
    def test_unknown(self):
        self.c.respond('не знаю'); self.assertEqual(self.c.facts['V01'], 'unknown'); self.assertEqual(self.c.pending, 'V10')
    def test_power(self):
        self.c.respond('питания нет'); self.assertEqual(self.c.result['recommendations'], ['A01'])
    def test_wifi(self):
        self.send('да', 'да', 'нет'); self.assertEqual(self.c.result['recommendations'], ['A02'])
    def test_tcp_tie(self):
        self.send('да','да','да','да','нет','оба'); self.assertTrue(self.c.result['tie']); self.assertEqual(set(self.c.result['recommendations']), {'A02','A03'})
    def test_timeout_not_rejection(self):
        self.send('да','да','да','да','да','тайм-аут'); self.assertEqual(self.c.facts['V07'],'unknown'); self.assertNotIn('R10',self.c.result['fired'])
    def test_db(self):
        self.send('не знаю','нет','нет'); self.assertEqual(self.c.result['recommendations'],['A04']); self.assertIn('R22', self.c.result['fired'])
    def test_ui(self):
        self.send(*(['да']*10), 'нет'); self.assertEqual(self.c.result['recommendations'],['A05'])
    def test_healthy(self):
        self.send(*(['да']*11)); self.assertTrue(self.c.result['no_issue'])
    def test_correction(self):
        self.send('да','да','да','да','да','нет'); self.c.respond('исправить V01: нет'); self.assertEqual(self.c.facts, {'V01':'no'}); self.assertEqual(self.c.result['recommendations'],['A01'])
    def test_bad_correction(self):
        self.c.respond('исправить V06: да'); self.assertFalse(self.c.facts)
    def test_reset(self):
        self.send('да','новый сеанс'); self.assertFalse(self.c.facts); self.assertEqual(self.c.issue,''); self.assertIsNone(self.c.pending)
    def test_wrong_slot(self):
        self.c.respond('CONNECT отклонён'); self.assertFalse(self.c.facts)
    def test_help(self):
        self.assertIn('спецификации',self.c.respond('как проверить?')); self.assertFalse(self.c.facts)
    def test_sources(self):
        self.c.respond('нет'); self.assertIn('S01',self.c.respond('источники'))
    def test_all_unknown(self):
        self.send('не знаю','не знаю','не знаю'); self.assertTrue(self.c.finished); self.assertFalse(self.c.result['recommendations']); self.assertFalse(self.c.result['no_issue'])
    def test_empty(self):
        self.c.respond(''); self.assertFalse(self.c.facts)
    def test_regression(self):
        for t in self.c.data['tests']:
            with self.subTest(t=t['id']):
                r = infer(self.c.data, t['facts'])
                for k,v in t['expected'].items():
                    self.assertEqual(r[k],v)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--demo', action='store_true')
    mode.add_argument('--test', action='store_true')
    args = parser.parse_args()
    if args.test:
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
        return 0 if result.wasSuccessful() else 1
    if args.demo:
        demo(); return 0
    chat = Dialogue()
    print('JARV:', chat.greeting())
    print('Команды: помощь, факты, почему, источники, история, исправить Vxx: ответ, новый сеанс, выход.')
    while True:
        try:
            text = input('Вы: ')
        except (EOFError, KeyboardInterrupt):
            print('\nСеанс завершён.'); return 0
        if norm(text) in {'выход', '/exit'}:
            return 0
        print('JARV:', chat.respond(text))


if __name__ == '__main__':
    sys.exit(main())
