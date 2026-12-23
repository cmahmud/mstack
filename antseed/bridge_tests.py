import sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bridge as b
import importlib.util as iu
_qs=iu.spec_from_file_location('quota_policy',Path(__file__).resolve().parents[1]/'quota'/'quota_policy.py')
q=iu.module_from_spec(_qs); _qs.loader.exec_module(q)
model='glm-5.3-flash'
peer=dict(serviceId=model,protocol='openai-chat-completions',peerId='a'*40,
          effectiveReputationScore=80,inputUsdPerMillion=0,outputUsdPerMillion=0,cachedInputUsdPerMillion=0)
def catalog(p):
    return [dict(id=model,type='text',peers=[p])]
class Checks(unittest.TestCase):
    def test_free(self):
        self.assertTrue(b.offers(catalog(peer)))
        for k in ('inputUsdPerMillion','outputUsdPerMillion','cachedInputUsdPerMillion'):
            for v in (0.01,None,False):
                self.assertFalse(b.offers(catalog({**peer,k:v})))
        for k,v in [('serviceId','deepseek-v4.1-flash'),('effectiveReputationScore',59)]:
            self.assertFalse(b.offers(catalog({**peer,k:v})))
    def test_models(self):
        for m in ('gpt-oss-120b','deepseek-v4.1-flash','deepseek-v4.1-flash-1017'):
            with self.assertRaises(ValueError): b.complete(dict(model=m))
        for m in ('deepseek-v4.1-flash-0731','deepseek-v4.1-flash-1214','glm-5.3-flash-abliterated','glm-5.4'):
            self.assertIn(m,b.MODELS)
    def test_context(self):
        for text in ['private','<public-task></public-task>','<public-task>x</public-task>'*2]:
            with self.assertRaises(ValueError): b.brief([dict(role='user',content=text)])
        d=dict(model=model,messages=[dict(role='system',content='private'),dict(role='user',content='private <public-task>hello</public-task>')])
        with patch.object(b,'request',side_effect=[dict(data=catalog(peer)),dict(model='deepseek-v4.1-flash-1017')]) as req:
            with self.assertRaises(RuntimeError): b.complete(d)
            self.assertEqual(req.call_args.args[1]['messages'],[dict(role='user',content='hello')])
            self.assertEqual(req.call_args.args[2],peer['peerId'])
    def test_antseed_auto(self):
        self.assertEqual(q.antseed_pick('auto',b.MODELS,{'glm-5.4':[peer],'glm-5.3-flash':[peer]}),('glm-5.3-flash',True))
        self.assertEqual(q.antseed_pick('auto',b.MODELS,{'deepseek-v4.1-flash-1214':[peer]}),('deepseek-v4.1-flash-1214',True))
        self.assertEqual(q.antseed_pick('auto',b.MODELS,{}),(None,False))
        self.assertEqual(q.antseed_pick('auto',b.MODELS,b.offers(catalog({**peer,'inputUsdPerMillion':0.01}))),(None,False))
    def test_antseed_pinned(self):
        self.assertEqual(q.antseed_pick('glm-5.4',b.MODELS,{'glm-5.4':[peer],'glm-5.3-flash':[peer]}),('glm-5.4',True))
        self.assertEqual(q.antseed_pick('glm-5.4',b.MODELS,{'glm-5.3-flash':[peer]}),('glm-5.4',False))
if __name__=='__main__':
    result=unittest.TextTestRunner(stream=sys.stdout).run(unittest.defaultTestLoader.loadTestsFromTestCase(Checks))
    sys.exit(not result.wasSuccessful())
