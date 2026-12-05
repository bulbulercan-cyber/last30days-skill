#!/usr/bin/env python3
"""Compare observed conversation samples from last30days agent JSON; no truth judging."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import json
import hashlib
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit, urlunsplit

SCHEMA = '1.0'
CLEAN = {'ok', 'no-results'}
# Native metric preference, not a conversion across platforms.
METRICS = {
    'reddit': ('num_comments', 'score'), 'x': ('replies', 'likes', 'reposts'),
    'youtube': ('comments', 'views', 'likes'), 'tiktok': ('comments', 'views', 'likes'),
    'instagram': ('comments', 'views', 'likes'), 'hackernews': ('num_comments', 'points', 'score'),
    'bluesky': ('reply_count', 'likes', 'reposts'), 'github': ('comments', 'reactions', 'stars'),
    'devto': ('comments_count', 'public_reactions_count'), 'digg': ('postCount', 'digg_score'),
}
# Conservative lexical hypotheses; not translation, semantic classification, or sentiment truth.
PATTERNS = {
    'pain': r'\b(?:problem\w*|frustrat\w*|broken|too expensive|complaint\w*|sorun\w*|şikayet\w*|pahalı|проблем\w*|дорого|скарг\w*)\b|مشکل|گران|مشكلة|غالي|شكاوى',
    'buying': r'\b(?:buy\w*|purchase\w*|pricing|price\w*|quote|satın al\w*|fiyat\w*|teklif\w*|куп\w*|цен\w*|купів\w*|ціна\w*)\b|خرید|قیمت|شراء|سعر|أسعار',
    'alternative': r'\b(?:alternative\w*|switch\w*|replacement\w*|alternatif\w*|yerine|аналог\w*|альтернатив\w*|замін\w*)\b|جایگزین|بدیل|بديل|بدائل',
    'howto': r'\b(?:how to|how do|guide\w*|tutorial\w*|nasıl|rehber\w*|как|як)\b|چگونه|راهنما|كيف|دليل',
    'request': r'\b(?:looking for|need\w*|wish\w*|feature request\w*|arıyorum|ihtiyaç\w*|öneri\w*|ищу|нуж\w*|шука\w*|потріб\w*)\b|دنبال|نیاز|أبحث|احتاج|أحتاج',
    'new_development': r'\b(?:launch\w*|released|announcement\w*|new feature\w*|yeni özellik\w*|lansman\w*|duyuru\w*|запуск\w*|новин\w*|релиз\w*|випуск\w*)\b|رونمایی|جدید|إطلاق|جديد',
}
REGEX = {k: re.compile(v, re.I) for k, v in PATTERNS.items()}
TASKS = {
    'pain': ('Product / CX', 'Group recurring pain points and prototype one remedy', 'Pain-point brief + one prototype or process fix', 'Cite at least 3 distinct observed posts when available; otherwise label exploratory; define a measurable pilot', 'Pilot resolution rate / support demand'),
    'buying': ('Growth / Sales', 'Build a buyer-intent experiment around observed questions', 'One intent-specific landing page or response playbook', 'Address actual quoted questions; add a measurable CTA; review before publishing', 'Qualified leads / CTA conversion'),
    'alternative': ('Product marketing', 'Map requested alternatives and switching criteria', 'Comparison brief + positioning experiment', 'Quote observed switching criteria; avoid unsupported competitor claims', 'Qualified comparison-page visits / leads'),
    'howto': ('Content / Enablement', 'Answer the most repeated procedural question', 'One practical guide or demo outline', 'Cover cited questions; verify instructions before publishing; add measurement', 'Qualified organic visits / task completion'),
    'request': ('Product research', 'Convert expressed needs into a discovery experiment', 'Needs backlog + interview or prototype plan', 'Link every need to observed evidence; define a testable acceptance condition', 'Qualified discovery interviews / feature demand'),
    'new_development': ('Strategy / Growth', 'Assess whether the discussed development creates a time-sensitive experiment', 'Opportunity brief + one reversible experiment', 'Separate reported discussion from fact; define a stop condition and KPI', 'Experiment response / qualified engagement'),
}

def parse_day(value):
    if not isinstance(value, str):
        return None
    try:
        if len(value) == 10:
            return date.fromisoformat(value)
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if dt.tzinfo is None:
            return None
        return dt.astimezone(timezone.utc).date()
    except (ValueError, OverflowError):
        return None

def windows(end, days):
    if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= 365:
        raise ValueError('days must be between 1 and 365 calendar days')
    start = end - timedelta(days=days-1)
    prev_end = start - timedelta(days=1)
    return (start, end), (prev_end-timedelta(days=days-1), prev_end)

def canonical_url(value):
    if not isinstance(value, str):
        return None
    try:
        p = urlsplit(value.strip())
        if p.scheme.lower() not in {'http', 'https'} or not p.hostname or p.username or p.password:
            return None
        return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path or '/', p.query, ''))
    except ValueError:
        return None

def valid_number(v):
    return isinstance(v, (float, int)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0

def validate(report, days):
    if not isinstance(report, dict) or report.get('schema_version') != '1.4':
        raise ValueError('expected upstream agent JSON schema 1.4')
    if report.get('comparison') or report.get('kind') == 'discovery':
        raise ValueError('use a single-topic standard research report')
    if not isinstance(report.get('query'), str) or not report['query'].strip():
        raise ValueError('missing query')
    if type(report.get('window_days')) is not int or report['window_days'] != days-1:
        raise ValueError(f'expected window_days={days-1}; use upstream --days {days-1}')
    if not isinstance(report.get('source_status'), dict) or not all(isinstance(k,str) and isinstance(v,str) for k,v in report['source_status'].items()):
        raise ValueError('invalid source_status')
    if not isinstance(report.get('results'), list) or not all(isinstance(r,dict) for r in report['results']):
        raise ValueError('invalid results')
    if not isinstance(report.get('clusters'), list):
        raise ValueError('invalid clusters')

def collect(report, window):
    rows, rejected, seen = [], Counter(), set()
    start, end = window
    for r in report['results']:
        source, day, url = r.get('source'), parse_day(r.get('published_at')), canonical_url(r.get('url'))
        if not isinstance(source,str) or not source.strip():
            rejected['unknown_source'] += 1; continue
        if day is None:
            rejected['unknown_date'] += 1; continue
        if not start <= day <= end:
            rejected['outside_window'] += 1; continue
        if not url:
            rejected['missing_url'] += 1; continue
        key = (source, url)
        if key in seen:
            rejected['duplicate'] += 1; continue
        seen.add(key)
        title = r.get('title') if isinstance(r.get('title'), str) else ''
        summary = r.get('summary') if isinstance(r.get('summary'), str) else ''
        engagement = r.get('engagement') if isinstance(r.get('engagement'), dict) else {}
        engagement = {k:v for k,v in engagement.items() if isinstance(k,str) and valid_number(v)}
        text = title + '\n' + summary
        labels = [k for k, regex in REGEX.items() if regex.search(text)]
        # Keep exact matching passage rather than model-generated evidence.
        excerpts = {}
        for k in labels:
            m = REGEX[k].search(text)
            excerpts[k] = text[max(0,m.start()-75):min(len(text),m.end()+125)].strip()
        cluster = r.get('cluster')
        cluster_title = None
        if type(cluster) is int and 0 <= cluster < len(report['clusters']):
            c = report['clusters'][cluster]
            if isinstance(c,dict) and isinstance(c.get('title'),str): cluster_title = c['title']
        rows.append({'source':source, 'url':url, 'published_at':day.isoformat(), 'title':title,
                     'summary':summary, 'engagement':engagement, 'labels':labels, 'excerpts':excerpts,
                     'cluster_title':cluster_title})
    return rows, dict(rejected)

def change(current, previous, min_sample):
    delta = current - previous
    pct = round(100*delta/previous, 1) if previous else None
    if current == previous == 0:
        label = 'not_observed'
    elif max(current, previous) < min_sample:
        label = 'thin_sample'
    elif previous == 0:
        label = 'newly_observed'
    elif current == 0:
        label = 'not_observed_now'
    elif delta >= 2 and pct >= 25:
        label = 'rising_sample'
    elif delta <= -2 and pct <= -25:
        label = 'falling_sample'
    else:
        label = 'stable_sample'
    return {'current':current, 'previous':previous, 'delta':delta, 'change_pct':pct, 'signal':label}

def popularity(rows, limit):
    grouped = defaultdict(list)
    for r in rows:
        grouped[r['source']].append(r)
    output = {}
    for source, items in sorted(grouped.items()):
        fields = METRICS.get(source, ())
        # Choose one metric for all rows in a source, preferring coverage and then priority.
        metric = max(fields, key=lambda f: sum(f in r['engagement'] for r in items), default=None)
        available = [r for r in items if metric and metric in r['engagement']]
        if not available:
            output[source] = {'metric':None, 'known':0, 'unknown':len(items), 'items':[]}; continue
        available.sort(key=lambda r:(-r['engagement'][metric],r['url']))
        output[source] = {'metric':metric,'known':len(available),'unknown':len(items)-len(available),
                          'items':[{'title':r['title'],'url':r['url'],'published_at':r['published_at'],'value':r['engagement'][metric]} for r in available[:limit]]}
    return output

def compare(current, previous, end, days=30, min_sample=3, limit=10):
    if not 1 <= min_sample <= 1000 or not 1 <= limit <= 100:
        raise ValueError('invalid min_sample or limit')
    cw,pw = windows(end,days)
    validate(current,days); validate(previous,days)
    if current['query'].strip() != previous['query'].strip():
        raise ValueError('queries differ; comparison rejected')
    cr, cx = collect(current,cw); pr, px = collect(previous,pw)
    cs,ps = current['source_status'],previous['source_status']
    cc,pc = Counter(r['source'] for r in cr),Counter(r['source'] for r in pr)
    # Contradictions between clean-empty status and returned eligible rows are not comparable.
    def clean(s,n): return s in CLEAN and not (s == 'no-results' and n > 0) and not (s == 'ok' and n == 0)
    common = {s for s in cs.keys() & ps.keys() if clean(cs[s],cc[s]) and clean(ps[s],pc[s])}
    source_rows = []
    for s in sorted(set(cs)|set(ps)|set(cc)|set(pc)):
        source_rows.append({'source':s,'current_status':cs.get(s,'not_reported'),'previous_status':ps.get(s,'not_reported'),
                            'current_observed':cc[s], 'previous_observed':pc[s], 'comparable':s in common,
                            'change':change(cc[s],pc[s],min_sample) if s in common else None})
    comparable_cr = [r for r in cr if r['source'] in common]
    comparable_pr = [r for r in pr if r['source'] in common]
    # Compare exact normalized cluster labels only; no unsupported semantic equivalence.
    def theme_key(r):
        return ' '.join((r['cluster_title'] or '').casefold().split())
    themes_now = defaultdict(list); themes_before = defaultdict(list)
    for row in comparable_cr:
        if theme_key(row): themes_now[theme_key(row)].append(row)
    for row in comparable_pr:
        if theme_key(row): themes_before[theme_key(row)].append(row)
    themes = []
    for key in sorted(themes_now.keys() | themes_before.keys()):
        now, before = themes_now[key], themes_before[key]
        themes.append({'title':(now or before)[0]['cluster_title'], 'change':change(len(now),len(before),min_sample),
                       'current_evidence_urls':[r['url'] for r in now[:limit]],
                       'previous_evidence_urls':[r['url'] for r in before[:limit]],
                       'match_method':'exact_normalized_cluster_title'})
    themes.sort(key=lambda t:(-t['change']['current'],-t['change']['delta'],t['title']))
    all_themes = defaultdict(list)
    for row in cr:
        if theme_key(row): all_themes[theme_key(row)].append(row)
    current_themes = [{'title':rows[0]['cluster_title'], 'observed_posts':len(rows),
                       'sources':sorted({r['source'] for r in rows}), 'evidence_urls':[r['url'] for r in rows[:limit]]}
                      for rows in all_themes.values()]
    current_themes.sort(key=lambda t:(-t['observed_posts'],-len(t['sources']),t['title']))
    signals=[]; opportunities=[]
    for category in REGEX:
        now = [r for r in cr if category in r['labels']]
        cn = [r for r in comparable_cr if category in r['labels']]
        pn = [r for r in comparable_pr if category in r['labels']]
        trend = change(len(cn),len(pn),min_sample) if common else None
        if now or pn:
            signals.append({'category':category,'observed_current':len(now),'comparable_change':trend,
                            'current_sources':sorted({r['source'] for r in now})})
        if not now: continue
        groups = defaultdict(list)
        for r in now: groups[theme_key(r)].append(r)
        for theme, group in sorted(groups.items()):
            theme_title = group[0]['cluster_title'] or current['query']
            # An unclustered record has no reliable cross-window theme identity.
            gc = [r for r in cn if theme_key(r) == theme]
            gp = [r for r in pn if theme_key(r) == theme]
            group_change = change(len(gc),len(gp),min_sample) if common and theme else None
            # Diversify source examples; within each source use its native ranking metric.
            by_source = defaultdict(list)
            for r in group: by_source[r['source']].append(r)
            order = sorted(by_source, key=lambda k:(-len(by_source[k]),k))
            for source in order:
                items = by_source[source]
                metric = popularity(items,1)[source]['metric']
                items.sort(key=lambda r:(metric in r['engagement'] if metric else False,
                                         r['engagement'].get(metric,0),r['published_at'],r['url']),reverse=True)
            ordered = []
            for i in range(max(map(len,by_source.values()))):
                for source in order:
                    if i < len(by_source[source]): ordered.append(by_source[source][i])
            evidence=[{'source':r['source'],'url':r['url'],'published_at':r['published_at'],'title':r['title'],
                       'excerpt':r['excerpts'][category], 'excerpt_kind':'upstream_title_or_summary_not_verified_quote',
                       'cluster_title':r['cluster_title']} for r in ordered[:limit]]
            role,action,deliverable,acceptance,kpi = TASKS[category]
            momentum = max(0,min(5,group_change['delta'])) if group_change and group_change['signal'] in {'newly_observed','rising_sample'} else 0
            score = round(10*math.log1p(len(group)) + 2*len(order) + momentum,2)
            stable_id = category + '-' + hashlib.sha256(theme.encode('utf-8')).hexdigest()[:12]
            opportunities.append({'id':stable_id,'category':category,'theme':theme_title,'priority_score':score,
                                  'observed_posts':len(group),'source_count':len(order),
                                  'sample_strength':'exploratory' if len(group)<min_sample else 'repeated_in_sample',
                                  'change':group_change,'evidence':evidence,'task':{'status':'proposed','owner_role':role,'action':action,
                                  'deliverable':deliverable,'acceptance_criteria':acceptance,'kpi':kpi,
                                  'focus_title':evidence[0]['title'],'focus_excerpt':evidence[0]['excerpt'],
                                  'evidence_urls':[e['url'] for e in evidence]}})
    opportunities.sort(key=lambda x:(-x['observed_posts'],-x['priority_score'],x['id']))
    return {'schema_version':SCHEMA,'query':current['query'],'analysis_kind':'observed_ranked_sample_not_population',
            'window_current':list(map(str,cw)),'window_previous':list(map(str,pw)), 'timezone':'UTC',
            'source_comparison':source_rows,'comparable_sources':sorted(common),
            'total_comparable_change':change(len(comparable_cr),len(comparable_pr),min_sample) if common else None,
            'observed_current':len(cr),'observed_previous':len(pr),'rejected':{'current':cx,'previous':px},
            'popular_by_source':popularity(cr,limit),'current_themes':current_themes,'theme_changes':themes,'category_signals':signals,'opportunities':opportunities,
            'limitations':['Ranked retrieval samples, not total internet volume or market growth; source caps and ranking can mask change.',
                           'Engagement is a native counter observed at retrieval, often cumulative; historical engagement growth is not measured.',
                           'Theme comparisons require exact normalized cluster labels; renamed themes may appear new.',
                           'Categories use lexical rules on upstream titles/summaries; not verified user quotations or semantic classification.',
                           'Input date windows are operator-supplied for offline analysis; upstream agent JSON does not include as-of endpoints.',
                           'Priority score is an uncalibrated ordering heuristic, not a probability, revenue forecast or confidence score.',
                           'Tasks are proposed, not executed.']}

def markdown(report):
    def cell(v): return str(v).replace('|','\\|').replace('\n',' ').replace('\r',' ')
    out=[f"# Conversation pulse: {cell(report['query'])}", '', f"Current: {report['window_current']} | Previous: {report['window_previous']} (UTC)",
         '', '**Observed sample only — not total internet volume.**', '', '## Source changes', '',
         '| Source | Current | Previous | Signal | Change % |','|---|---:|---:|---|---:|']
    for s in report['source_comparison']:
        c=s['change']; out.append(f"| {cell(s['source'])} | {s['current_observed']} ({cell(s['current_status'])}) | {s['previous_observed']} ({cell(s['previous_status'])}) | {c['signal'] if c else 'not comparable'} | {c['change_pct'] if c and c['change_pct'] is not None else '—'} |")
    out+=['','## Most discussed retrieved themes']
    for theme in report['current_themes'][:20]:
        out.append(f"- {cell(theme['title'])}: {theme['observed_posts']} observed posts ({len(theme['sources'])} sources)")
    out+=['','## Theme changes (exact title matches)']
    for theme in report['theme_changes'][:20]:
        c=theme['change']; out.append(f"- {cell(theme['title'])}: {c['previous']} → {c['current']} ({c['signal']})")
    out+=['','## Popular posts by source']
    for source,p in report['popular_by_source'].items():
        out += ['',f"### {cell(source)} — {cell(p['metric'])} ({p['known']} known, {p['unknown']} unknown)"]
        for e in p['items']: out.append(f"- {e['value']} · {e['published_at']} · {cell(e['title'])} · {e['url']}")
    out+=['','## Opportunities and task queue']
    for o in report['opportunities']:
        t=o['task']; out+=['',f"### {o['category']} — {cell(o['theme'])} | {o['sample_strength']}",
            f"Observed posts: {o['observed_posts']}; sources: {o['source_count']}",f"- Owner: {t['owner_role']}",f"- Action: {t['action']}",f"- Focus: {cell(t['focus_title'])}",f"- Deliverable: {t['deliverable']}",f"- Acceptance: {t['acceptance_criteria']}",f"- KPI: {t['kpi']}",'- Status: proposed']
        for e in o['evidence']: out.append(f"  - {e['published_at']} · {cell(e['source'])} · {cell(e['excerpt'])} · {e['url']}")
    out += ['','## Limitations'] + ['- '+s for s in report['limitations']]
    return '\n'.join(out)+'\n'

def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def run_research(engine, query, end, days, depth, sources, timeout):
    with tempfile.TemporaryDirectory(prefix='pulse-research-') as temp:
        target = Path(temp)/'report.json'
        args=[sys.executable,str(engine),query,'--days',str(days-1),'--as-of',end.isoformat(),'--emit=json','--json-profile=agent','--auto-resolve','--output',str(target)]
        if depth != 'default': args.append('--'+depth)
        if sources: args.extend(['--search',sources])
        # Keep stderr local to operator; do not embed it in the resulting report.
        subprocess.run(args,check=True,timeout=timeout,stdout=subprocess.DEVNULL)
        if not target.is_file(): raise ValueError('upstream did not produce an output file')
        return load(target)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='mode',required=True)
    for name in ('run','analyze'):
        p=sub.add_parser(name)
        p.add_argument('--as-of',type=date.fromisoformat,required=True,help='Last included UTC calendar date')
        p.add_argument('--days',type=int,default=30,help='Inclusive calendar days per period')
        p.add_argument('--min-sample',type=int,default=3); p.add_argument('--limit',type=int,default=10)
        p.add_argument('--output',type=Path,required=True); p.add_argument('--markdown',type=Path)
        p.add_argument('--save-inputs',type=Path,help='New directory for original upstream JSON and comparison manifest')
        if name=='analyze':
            p.add_argument('--current',type=Path,required=True); p.add_argument('--previous',type=Path,required=True)
        else:
            p.add_argument('query'); p.add_argument('--engine',type=Path,default=Path(__file__).with_name('last30days.py'))
            p.add_argument('--depth',choices=['quick','default','deep'],default='default'); p.add_argument('--sources'); p.add_argument('--timeout',type=int,default=600)
    a=parser.parse_args(argv)
    try:
        cw,pw=windows(a.as_of,a.days)
        if a.mode=='run':
            if not a.query.strip() or a.query.startswith('-') or not a.engine.is_file() or a.timeout<1: raise ValueError('invalid query, engine path or timeout')
            current=run_research(a.engine,a.query,cw[1],a.days,a.depth,a.sources,a.timeout)
            previous=run_research(a.engine,a.query,pw[1],a.days,a.depth,a.sources,a.timeout)
        else: current,previous=load(a.current),load(a.previous)
        result=compare(current,previous,a.as_of,a.days,a.min_sample,a.limit)
        if a.markdown and a.output.resolve()==a.markdown.resolve(): raise ValueError('JSON and Markdown paths must differ')
        if a.save_inputs:
            a.save_inputs.mkdir(parents=True,exist_ok=False)
            for name,value in [('current.json',current),('previous.json',previous),('manifest.json',{'query':result['query'],'window_current':result['window_current'],'window_previous':result['window_previous'],'mode':a.mode})]:
                (a.save_inputs/name).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
        a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
        if a.markdown: a.markdown.write_text(markdown(result),encoding='utf-8')
        return 0
    except (ValueError,OSError,subprocess.SubprocessError,OverflowError) as e:
        print(f'pulse: {type(e).__name__}: {e}',file=sys.stderr); return 2

if __name__=='__main__':
    raise SystemExit(main())
