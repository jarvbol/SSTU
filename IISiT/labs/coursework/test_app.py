import copy
import unittest
from engine import validate,infer,path_to
from app import dispatch,KB,GRAPH,WEIGHT_SCENARIOS,FUZZY,SEM
from modules.dialogue.app import Tests as DialogueTests

class ModelTests(unittest.TestCase):
    def test_model_structure(self):
        self.assertTrue(validate(KB));self.assertEqual(len(KB['rules']),62)
        self.assertEqual(sum(n['kind']=='diagnosis' for n in KB['nodes'].values()),26)
    def test_each_diagnosis(self):
        for n in KB['nodes'].values():
            if n['kind']!='diagnosis':continue
            with self.subTest(n=n['id']):
                r=infer(KB,path_to(KB,n['id']))
                self.assertEqual(r['node']['id'],n['id']);self.assertEqual(r['status'],'diagnosis')
                self.assertEqual(r['trace'][-1]['answer'],'yes');self.assertEqual(r['trace'][-1]['node'],n['evidence'])
    def test_each_no_finding(self):
        for k in KB['categories']:
            r=infer(KB,path_to(KB,'Z'+k));self.assertEqual(r['status'],'clear');self.assertEqual(r['meta'],'M03')
    def test_each_unknown(self):
        for n in KB['nodes'].values():
            if n['kind']!='question':continue
            p=path_to(KB,n['id'])+[{'node':n['id'],'answer':'unknown'}];r=infer(KB,p)
            self.assertEqual(r['status'],'unknown');self.assertEqual(r['meta'],'M01')
    def test_skip_optional(self):
        for n in KB['nodes'].values():
            if 'na' in n.get('options',{}):
                p=path_to(KB,n['id'])+[{'node':n['id'],'answer':'na'}]
                self.assertEqual(infer(KB,p)['node']['id'],n['options']['no'])
    def test_reject_skip_required(self):
        with self.assertRaises(ValueError):infer(KB,[{'node':'Q00','answer':'H'},{'node':'QH01','answer':'na'}])
    def test_out_of_order(self):
        with self.assertRaises(ValueError):infer(KB,[{'node':'QM02','answer':'yes'}])
    def test_unknown_then_answer(self):
        with self.assertRaises(ValueError):infer(KB,[{'node':'Q00','answer':'unknown'},{'node':'Q00','answer':'M'}])
    def test_terminal_then_answer(self):
        p=path_to(KB,'DM02')+[{'node':'DM02','answer':'yes'}]
        with self.assertRaises(ValueError):infer(KB,p)
    def test_correction(self):
        p=path_to(KB,'DM02');self.assertEqual(infer(KB,p)['node']['id'],'DM02')
        p=p[:1]+[{'node':'QM01','answer':'yes'}];self.assertEqual(infer(KB,p)['node']['id'],'DM01')
    def test_bad_input(self):
        for p in [None,{},[{}],[{'node':'Q00','answer':[]}],[{'node':'Q00','answer':'X'}]]:
            with self.assertRaises(ValueError):infer(KB,p)
    def test_rules_mismatch(self):
        x=copy.deepcopy(KB);x['rules'].pop()
        with self.assertRaises(ValueError):validate(x)
    def test_cycle(self):
        x=copy.deepcopy(KB);x['nodes']['QH01']['options']['no']='Q00';next(r for r in x['rules'] if r['node']=='QH01' and r['answer']=='no')['target']='Q00'
        with self.assertRaises(ValueError):validate(x)
    def test_missing_target(self):
        x=copy.deepcopy(KB);x['nodes']['QH01']['options']['no']='missing'
        with self.assertRaises(ValueError):validate(x)
    def test_all_paths(self):
        counts={}
        def walk(p):
            r=infer(KB,p);n=r['node']
            if r['status']=='question':
                for a in n['options']:walk(p+[{'node':n['id'],'answer':a}])
            else:counts[n['id']]=counts.get(n['id'],0)+1
        walk([]);self.assertEqual(len(counts),31);self.assertEqual(set(counts),{n['id'] for n in KB['nodes'].values() if n['kind']!='question'})
    def test_weighted_regression(self):
        for s in WEIGHT_SCENARIOS:
            r=dispatch('/api/weighted',{'inputs':s['values']});self.assertEqual(r['leaders'],s['expected'])
    def test_weighted_missing(self):
        with self.assertRaises(ValueError):dispatch('/api/weighted',{'inputs':{}})
    def test_fuzzy_regression(self):
        for s in FUZZY['scenarios']:
            r=dispatch('/api/fuzzy',{'x':s['x'],'y':s['y']});self.assertIn(s['expected'],r['terms'])
    def test_fuzzy_invalid(self):
        with self.assertRaises(ValueError):dispatch('/api/fuzzy',{'x':101,'y':2})
    def test_semantic_path(self):
        r=dispatch('/api/semantic',{'kind':'path','source':'I08','target':'I06'});self.assertTrue(r['result']);self.assertEqual(r['result'][0][0],'I08');self.assertEqual(r['result'][-1][-1],'I06')
    def test_semantic_unknown(self):
        with self.assertRaises(ValueError):dispatch('/api/semantic',{'kind':'path','source':'missing','target':'I06'})
    def test_chat_replay(self):
        r=dispatch('/api/chat',{'messages':['Свет не включается','Питание в норме','запустилось','вроде да','подключился','Какая сегодня погода?','IP получен','соединение установлено','CONNECT отклонён','почему']});self.assertIn('R21',r['history'][-1]['text']);self.assertIn('R10',r['history'][-1]['text'])
    def test_isolation(self):
        r=dispatch('/api/chat',{'messages':['Свет не включается','да']});self.assertTrue(r['facts']);self.assertFalse(dispatch('/api/chat',{'messages':[]})['facts'])
if __name__=='__main__':unittest.main(verbosity=2)
