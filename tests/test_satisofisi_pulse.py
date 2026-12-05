import sys, unittest, re
from pathlib import Path
from collections import Counter
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills'/'last30days'/'scripts'))
import satisofisi_pulse as s
from test_pulse_opportunities import row, report, END

class SectorTests(unittest.TestCase):
    def setUp(self):
        self.c=s.load_config(s.DEFAULT); self.seed=next(x for x in self.c['queries'] if x['id']=='tr-gr-buy')
    def inputs(self, n=3, status='no-results'):
        q=self.seed['query']; return report([row(i,'Ev arıyorum, ödeme planı') for i in range(n)],status={'reddit':'ok' if n else 'no-results'},query=q),report(status={'reddit':status},query=q)
    def test_all_queries(self):
        self.assertEqual(len(self.c['queries']),140)
        self.assertEqual(Counter(q['language'] for q in self.c['queries']),dict.fromkeys(s.BUY,20))
    def test_batch_weight(self):
        for b in range(25):
            p=s.plan(self.c,b); self.assertEqual(len(set(q['id'] for q in p)),20)
            self.assertEqual(Counter(q['language'] for q in p),self.c['language_weights_per_20'])
    def test_rotation(self):
        self.assertEqual(len({q['id'] for b in range(20) for q in s.plan(self.c,b)}),140)
    def test_greek_priority(self): self.assertIn('tr-gr',next(q['id'] for q in s.plan(self.c,0) if q['language']=='tr'))
    def test_missing_cms(self):
        a,b=self.inputs(); r=s.grade(self.seed,a,b,END,30,{})
        self.assertEqual(r['status'],'needs_cms_review'); self.assertEqual(r['buyer_phrase_matches'],3); self.assertIsNone(r['components']['market_fit']); self.assertEqual(len(r['evidence']),3)
    def test_no_data_no_task(self):
        a,b=self.inputs(0); self.assertIsNone(s.grade(self.seed,a,b,END,30,{})['task'])
    def test_unavailable_not_zero(self):
        a,b=self.inputs(status='timeout'); r=s.grade(self.seed,a,b,END,30,{})
        self.assertIsNone(r['components']['momentum'])
    def test_no_inventory(self):
        a,b=self.inputs(); r=s.grade(self.seed,a,b,END,30,{self.seed['id']:{'active_matching_projects':0,'content_gap':True}})
        self.assertEqual(r['status'],'no_matching_inventory'); self.assertIsNone(r['task'])
    def test_review_existing(self):
        a,b=self.inputs(); r=s.grade(self.seed,a,b,END,30,{self.seed['id']:{'active_matching_projects':4,'content_gap':False}})
        self.assertEqual(r['status'],'review_existing_content')
    def test_mismatch(self):
        a,b=self.inputs(); b['query']='wrong'; self.assertRaises(ValueError,s.grade,self.seed,a,b,END,30,{})
    def test_language_signals(self):
        for lang,text in {'tr':'ev arıyorum','ru':'хочу купить','fa':'دنبال خانه','ar':'أبحث عن شقة','en':'looking to buy','uk':'шукаю квартиру','de':'Suche Wohnung'}.items(): self.assertTrue(re.search(s.BUY[lang],text,re.I))
    def test_score_bounds(self):
        a,b=self.inputs(35); r=s.grade(self.seed,a,b,END,30,{self.seed['id']:{'active_matching_projects':4,'content_gap':True}})
        self.assertEqual(r['score_lower_bound'],100); self.assertEqual(r['task']['status'],'proposed_not_executed')
