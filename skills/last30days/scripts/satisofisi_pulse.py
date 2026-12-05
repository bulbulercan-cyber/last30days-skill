#!/usr/bin/env python3
"""Satisofisi buyer acquisition: rotate seed queries, research, score, propose tasks."""
from __future__ import annotations
import argparse, json, math, re, sys, subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import pulse_opportunities as pulse

DEFAULT = Path(__file__).resolve().parents[1] / 'references' / 'satisofisi-pulse-config.json'
# Explicit buyer-language signals, not inferred nationality or actual purchase probability.
BUY = {
 'tr':r'arıyorum|almak istiyorum|satın alacağım|teklif almak|peşinat|ödeme planı|taksit',
 'ru':r'ищу|хочу купить|планирую купить|первоначальн\w* взнос|рассрочк\w*',
 'fa':r'دنبال|می[‌ ]?خواهم بخرم|قصد خرید|پیش پرداخت|اقساط',
 'ar':r'أبحث|ابحث|أريد شراء|اريد شراء|أنوي شراء|الدفعة الأولى|خطة السداد|بالتقسيط',
 'en':r'looking (?:to buy|for)|want to buy|planning to buy|down payment|payment plan|instal{1,2}ments',
 'uk':r'шукаю|хочу купити|планую купити|перш\w* внес\w*|розтермін\w*',
 'de':r'\bsuche\b|möchte kaufen|will kaufen|anzahlung|ratenzahlung|zahlungsplan',
}
TASKS={
 'buy':('Growth / Sales','Create an acquisition landing page with project filters and current-price enquiry.','Qualified new-buyer enquiries'),
 'price':('Content / Sales','Build a dated cost/payment-plan guide and enquiry route; no invented prices.','New organic CTA conversions'),
 'objection':('Content / Legal review','Address recurring buyer objections in a practical checklist.','Qualified organic sessions and enquiries'),
 'comparison':('SEO / Product','Build a market or district comparison using actual catalog inventory and explicit criteria.','New comparison-page enquiries'),
 'procedure':('Content / Legal review','Create a buyer process guide linked to eligible active projects.','New organic enquiries from guide'),
}

def load_config(path):
    c=pulse.load(path); q=c['queries']; w=c['language_weights_per_20']
    if c['schema_version']!='1.0' or sum(w.values())!=20 or set(w)!=set(BUY) or not all(type(v)is int and v>0 for v in w.values()): raise ValueError('invalid config weights')
    if any(not isinstance(x.get('id'),str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,99}',x['id']) for x in q): raise ValueError('unsafe seed id')
    if len({x['id'] for x in q})!=len(q) or len({x['query'] for x in q})!=len(q): raise ValueError('duplicate query')
    if any(x['language'] not in w or x['market'] not in c['markets'] or x['intent'] not in TASKS or not x['query'].strip() or x['query'].startswith('-') for x in q): raise ValueError('invalid seed')
    if any(not any(x['language']==lang for x in q) for lang in w): raise ValueError('empty language')
    return c

def plan(c,batch):
    if batch<0: raise ValueError('batch must be nonnegative')
    selected=[]
    for lang,n in c['language_weights_per_20'].items():
        group=sorted((q for q in c['queries'] if q['language']==lang),key=lambda q:(-q.get('priority_override',0),q['id']))
        if len(group)<n: raise ValueError('too few queries')
        start=(batch*n)%len(group)
        selected.extend(group[(start+i)%len(group)] for i in range(n))
    # Interleave to prevent a short run from being exclusively one language.
    groups={l:[q for q in selected if q['language']==l] for l in c['language_weights_per_20']}
    order=[]
    while any(groups.values()):
        for l in groups:
            if groups[l]: order.append(groups[l].pop(0))
    return order

def grade(seed, current, previous, end, days, inventory):
    if current.get('query')!=seed['query'] or previous.get('query')!=seed['query']: raise ValueError('seed/report query mismatch')
    report=pulse.compare(current,previous,end,days)
    rows,_=pulse.collect(current,pulse.windows(end,days)[0]); byurl={}
    for r in rows: byurl.setdefault(r['url'],r)
    rows=list(byurl.values()); count=len(rows)
    buying=[r for r in rows if re.search(BUY[seed['language']],r['title']+' '+r['summary'],re.I)]
    trend=report['total_comparable_change']; momentum=None
    if trend and trend['signal'] not in {'thin_sample','not_observed'}:
        momentum=20 if trend['signal']=='newly_observed' else max(0,min(20,round((trend['change_pct'] or 0)/5,1)))
    item=inventory.get(seed['id'],{})
    # Operator-provided CMS review, never automatic proof of a content gap.
    fit=item.get('active_matching_projects'); gap=item.get('content_gap')
    if type(fit) is not int or fit<0: fit=None
    if type(gap) is not bool: gap=None
    parts={'discussion':round(35*min(1,math.log1p(count)/math.log1p(30)),1),
           'momentum':momentum,'buying_intent':round(25*len(buying)/count,1) if count else None,
           'market_fit':None if fit is None else (10 if fit>0 else 0), 'content_gap':None if gap is None else (10 if gap else 0)}
    score=round(sum(v for v in parts.values() if v is not None),1)
    role,action,kpi=TASKS[seed['intent']]
    status='no_observations' if not count else 'exploratory' if count<3 else 'proposed'
    if fit==0: status='no_matching_inventory'
    elif count>=3 and (fit is None or gap is None): status='needs_cms_review'
    elif count>=3 and gap is False: status='review_existing_content'
    evidence=sorted(rows,key=lambda r:(r not in buying,r['published_at'],r['url']),reverse=False)
    return {'seed':seed,'score_lower_bound':score,'components':parts,'unmeasured_components':[k for k,v in parts.items() if v is None],
            'status':status,'unique_observed_urls':count,'buyer_phrase_matches':len(buying),'sample_change':trend,
            'source_comparison':report['source_comparison'],'native_popularity':report['popular_by_source'],
            'evidence':[{'url':r['url'],'date':r['published_at'],'source':r['source'],'title':r['title']} for r in evidence[:10]],
            'task':None if count==0 or fit==0 else {'status':'proposed_not_executed','owner':role,'action':action,'kpi':kpi,'acceptance':['Cite observed discussions without calling them verified facts.','Review existing language-specific CMS content before adding pages.','Use first-hand projects only; check active inventory.','TR: current-price enquiry only, no public listing prices; other markets: dated verified starting price only when available.','No project/developer named social promotion; no retargeting existing visitors.','Review legal and price statements before publication.','Measure new organic visitors and qualified lead events; no automatic publication.']},
            'limitations':report['limitations']+['Buyer phrase matches are proxies, not confirmed buyer identity. Search seeds are editorial hypotheses. No query-volume or revenue inference. Overlapping queries are not summed.']}

def write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--config',type=Path,default=DEFAULT); sub=p.add_subparsers(dest='mode',required=True)
    pp=sub.add_parser('plan'); pp.add_argument('--batch',type=int,default=0); pp.add_argument('--output',type=Path,required=True)
    run=sub.add_parser('run'); run.add_argument('--batch',type=int,default=0); run.add_argument('--limit',type=int,default=1); run.add_argument('--as-of',type=date.fromisoformat,default=datetime.now(timezone.utc).date()-timedelta(days=1)); run.add_argument('--days',type=int,default=30); run.add_argument('--depth',choices=['quick','default','deep'],default='default'); run.add_argument('--sources',required=True); run.add_argument('--engine',type=Path,default=Path(__file__).with_name('last30days.py')); run.add_argument('--timeout',type=int,default=600); run.add_argument('--inventory',type=Path); run.add_argument('--output-dir',type=Path,required=True)
    a=p.parse_args(argv)
    try:
        c=load_config(a.config); seeds=plan(c,a.batch)
        if a.mode=='plan': write(a.output,{'kind':'research_plan_not_results','batch':a.batch,'queries':seeds,'full_batch_upstream_calls':40}); return 0
        if not 1<=a.limit<=20 or a.timeout<1 or not a.engine.is_file() or not a.sources.strip() or a.as_of>=datetime.now(timezone.utc).date(): raise ValueError('invalid live-run parameters')
        cw,pw=pulse.windows(a.as_of,a.days); inv=pulse.load(a.inventory) if a.inventory else {}; a.output_dir.mkdir(parents=True,exist_ok=False)
        result=[]; errors=[]
        for seed in seeds[:a.limit]:
            try:
                cur=pulse.run_research(a.engine,seed['query'],cw[1],a.days,a.depth,a.sources,a.timeout); prev=pulse.run_research(a.engine,seed['query'],pw[1],a.days,a.depth,a.sources,a.timeout)
                folder=a.output_dir/seed['id']; write(folder/'current.json',cur); write(folder/'previous.json',prev)
                scored=grade(seed,cur,prev,a.as_of,a.days,inv); write(folder/'opportunity.json',scored); result.append(scored)
            except (OSError,ValueError,subprocess.SubprocessError) as e: errors.append({'seed_id':seed['id'],'error_type':type(e).__name__})
        result.sort(key=lambda x:(-x['score_lower_bound'],-x['unique_observed_urls'],x['seed']['id']))
        write(a.output_dir/'report.json',{'kind':'observed_sample','batch':a.batch,'windows':[list(map(str,cw)),list(map(str,pw))],'attempted':a.limit,'results':result,'errors':errors,'warning':'Scores are heuristic lower bounds; missing components are not measured zeroes; query counts overlap. Partial batches do not preserve language quota.'})
        return 2 if errors else 0
    except (ValueError,OSError,KeyError,TypeError) as e: print(f'satisofisi-pulse: {type(e).__name__}: {e}',file=sys.stderr); return 2
if __name__=='__main__': raise SystemExit(main())
