import importlib.util
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from unittest.mock import patch

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / 'skills/last30days/scripts/pulse_opportunities.py'
spec = importlib.util.spec_from_file_location('pulse', SCRIPT)
pulse = importlib.util.module_from_spec(spec); spec.loader.exec_module(pulse)
END = date(2026,12,5)

def row(i, text='Looking for a solution', source='reddit', day='2026-12-05', engagement=None):
    return {'title':text,'summary':'','source':source,'published_at':day,'url':f'https://example.org/{source}/{i}',
            'engagement':{} if engagement is None else engagement,'cluster':0}

def report(rows=(), status=None, query='topic', days=30):
    return {'schema_version':'1.4','query':query,'window_days':days-1,'source_status':{'reddit':'ok'} if status is None else status,
            'results':list(rows),'clusters':[{'title':'Topic'}]}

class PulseTests(unittest.TestCase):
    def test_windows(self):
        self.assertEqual(pulse.windows(END,30),((date(2026,11,6),END),(date(2026,10,7),date(2026,11,5))))
        self.assertEqual(pulse.windows(END,1)[1],(date(2026,12,4),date(2026,12,4)))
        with self.assertRaises(ValueError): pulse.windows(END,0)
    def test_utc(self):
        self.assertEqual(pulse.parse_day('2026-12-06T01:00:00+03:00'),END)
        self.assertIsNone(pulse.parse_day('2026-12-05T12:00:00'))
    def test_clean_zero(self):
        a=pulse.compare(report([row(i) for i in range(3)]),report(status={'reddit':'no-results'}),END)
        self.assertEqual(a['total_comparable_change']['signal'],'newly_observed')
        self.assertIsNone(a['total_comparable_change']['change_pct'])
    def test_source_fail_not_zero(self):
        a=pulse.compare(report([row(i) for i in range(3)]),report(status={'reddit':'timeout'}),END)
        self.assertIsNone(a['total_comparable_change']);self.assertIsNone(a['opportunities'][0]['change'])
    def test_same_sources_only(self):
        a=pulse.compare(report([row(1),row(2,source='x')],{'reddit':'ok','x':'ok'}),report([row(3,day='2026-11-05')],{'reddit':'ok','x':'auth-failed'}),END)
        self.assertEqual(a['comparable_sources'],['reddit']);self.assertEqual(a['total_comparable_change']['current'],1)
    def test_inconsistent_status(self):
        a=pulse.compare(report([row(1)],{'reddit':'no-results'}),report(status={'reddit':'no-results'}),END)
        self.assertEqual(a['comparable_sources'],[])
    def test_duplicate_and_dates(self):
        rows=[row(1),row(1),row(2,day='2026-11-05'),row(3,day=None),dict(row(4),url=''),row(5,day='2026-11-06')]
        a=pulse.compare(report(rows),report(status={'reddit':'no-results'}),END)
        self.assertEqual(a['observed_current'],2);self.assertEqual(a['rejected']['current'],{'duplicate':1,'outside_window':1,'unknown_date':1,'missing_url':1})
    def test_url_case_preserved(self):
        self.assertNotEqual(pulse.canonical_url('https://EXAMPLE.org/A?q=X'),pulse.canonical_url('https://example.org/a?q=x'))
        self.assertIsNone(pulse.canonical_url('file:///tmp/a'))
    def test_native_metric_and_missing(self):
        a=pulse.compare(report([row(1,engagement={'num_comments':2}),row(2,engagement={'num_comments':9}),row(3,engagement={'num_comments':float('nan')})]),report(status={'reddit':'no-results'}),END)
        p=a['popular_by_source']['reddit'];self.assertEqual(p['metric'],'num_comments');self.assertEqual(p['items'][0]['value'],9);self.assertEqual(p['unknown'],1)
        json.dumps(a,allow_nan=False)
    def test_multilingual(self):
        for text in ['I want pricing','Fiyat bilgisi','купить квартиру','купівля квартири','خرید خانه','شراء منزل']:
            self.assertRegex(text,pulse.REGEX['buying'])
    def test_sparse(self):
        self.assertEqual(pulse.change(1,0,3)['signal'],'thin_sample')
        self.assertEqual(pulse.change(8,4,3)['signal'],'rising_sample')
        self.assertEqual(pulse.change(4,8,3)['signal'],'falling_sample')
    def test_empty(self):
        a=pulse.compare(report(status={'reddit':'no-results'}),report(status={'reddit':'no-results'}),END)
        self.assertEqual(a['opportunities'],[]);self.assertEqual(a['total_comparable_change']['signal'],'not_observed')
    def test_evidence_tasks(self):
        a=pulse.compare(report([row(1,'Looking for alternatives'),row(2,'Need alternatives'),row(3,'Switch to an alternative')]),report(status={'reddit':'no-results'}),END)
        o=next(o for o in a['opportunities'] if o['category']=='alternative');self.assertEqual(o['task']['status'],'proposed')
        self.assertEqual(len(o['task']['evidence_urls']),3);self.assertEqual(o['sample_strength'],'repeated_in_sample')
        self.assertIn('alternative',pulse.markdown(a));self.assertEqual(a['theme_changes'][0]['change']['current'],3)
    def test_opportunities_split_by_theme(self):
        current=report([row(1,'pricing'),row(2,'pricing'),dict(row(3,'pricing'),cluster=1)])
        current['clusters'].append({'title':'Other theme'})
        a=pulse.compare(current,report(status={'reddit':'no-results'}),END)
        self.assertEqual([o['observed_posts'] for o in a['opportunities']],[2,1])
        self.assertEqual(len({o['id'] for o in a['opportunities']}),2)
        self.assertEqual(a['current_themes'][0]['observed_posts'],2)
    def test_popular_evidence_first(self):
        a=pulse.compare(report([row(1,'pricing',engagement={'num_comments':2}),row(2,'pricing',engagement={'num_comments':100})]),report(status={'reddit':'no-results'}),END)
        self.assertTrue(a['opportunities'][0]['evidence'][0]['url'].endswith('/2'))
    def test_schema_invalid(self):
        for invalid in [{},dict(report(),schema_version='1.3'),report(query='other'),report(days=29)]:
            with self.assertRaises(ValueError): pulse.compare(report(),invalid,END)
    def test_run_command(self):
        def simulate(args, **kwargs):
            self.assertIn('--auto-resolve',args);self.assertNotIn('--mock',args);self.assertEqual(args[args.index('--days')+1],'29')
            pathlib.Path(args[args.index('--output')+1]).write_text(json.dumps(report()))
        with patch.object(pulse.subprocess,'run',side_effect=simulate):
            self.assertEqual(pulse.run_research(SCRIPT,'topic',END,30,'deep','reddit',1)['query'],'topic')
    def test_subprocess_error(self):
        with patch.object(pulse.subprocess,'run',side_effect=subprocess.CalledProcessError(7,['test'])):
            with self.assertRaises(subprocess.CalledProcessError): pulse.run_research(SCRIPT,'topic',END,30,'default',None,1)
    def test_offline_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d); c=p/'c.json'; b=p/'b.json'; o=p/'out.json'; m=p/'out.md'
            c.write_text(json.dumps(report([row(1,'price')]))); b.write_text(json.dumps(report(status={'reddit':'no-results'})))
            result=subprocess.run([sys.executable,str(SCRIPT),'analyze','--current',str(c),'--previous',str(b),'--as-of',str(END),'--output',str(o),'--markdown',str(m)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr);self.assertTrue(m.is_file());self.assertEqual(json.loads(o.read_text())['observed_current'],1)
    def test_live_wrapper_with_test_child(self):
        # This is a subprocess contract test, deliberately not a live API test.
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d); child=p/'child.py'; out=p/'out.json'
            child.write_text("import sys,json,pathlib\na=sys.argv\nend=a[a.index('--as-of')+1]\nassert '--mock' not in a\nr={'schema_version':'1.4','query':a[1],'window_days':int(a[a.index('--days')+1]),'source_status':{'reddit':'ok'},'results':[{'source':'reddit','url':'https://example.org/'+end,'published_at':end,'title':'pricing'}],'clusters':[]}\npathlib.Path(a[a.index('--output')+1]).write_text(json.dumps(r))\n")
            result=subprocess.run([sys.executable,str(SCRIPT),'run','topic','--engine',str(child),'--as-of',str(END),'--output',str(out)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr); data=json.loads(out.read_text());self.assertEqual(data['observed_previous'],1);self.assertEqual(data['observed_current'],1)

if __name__ == '__main__': unittest.main()
