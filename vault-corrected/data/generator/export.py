
import sys, pickle, json, datetime, shutil
sys.path.insert(0,'/workspace/vault-corrected-build')
from core import *
OUT = sys.argv[1]
assert not os.path.exists(OUT), 'exists'
BT = chr(96)
g = pickle.load(open(BUILD+'/graph.pkl','rb')); edges=g['edges']; T=g['T']; idf=g['idf']; generic=g['generic']; mentions=g['mentions']
vocab = load_vocab(); vmap = {c['name']: c for c in vocab}
arts = {f: parse_article(f) for f in list_articles()}; files = sorted(arts); N=len(files)
st = pickle.load(open(BUILD+'/stage.pkl','rb')); df = st['df']
concepts = sorted(df)
def cslug(c): return slugify(c)
def title(f): return arts[f]['title']
def alink(f): return "[[articles/" + arts[f]['stem'] + "|" + title(f).replace('|','-').replace(']','') + "]]"
def clink(c): return "[[concepts/" + cslug(c) + "|" + c + "]]"
def q(s): return '„' + s.replace('\n',' ') + '“'
GEN = '%% Ab hier: automatisch erzeugt von ' + VERSION + ' – nicht Teil des Originalartikels %%'
os.makedirs(OUT + '/articles'); os.makedirs(OUT + '/concepts'); os.makedirs(OUT + '/.obsidian'); os.makedirs(OUT + '/data/generator')

def ydump(d): return yaml.safe_dump(d, allow_unicode=True, sort_keys=False, width=1000).strip()
def pubdate(s):
    try: return datetime.datetime.strptime(s, '%b %d, %Y').date().isoformat()
    except Exception: return s
by_rel = collections.defaultdict(list)
for e in edges: by_rel[e['relationship']].append(e)
REL_DE = {'RELATED_TO': 'Thematisch verwandt (RELATED_TO)', 'SEMANTICALLY_SIMILAR': 'Semantisch ähnliche Passagen (SEMANTICALLY_SIMILAR)',
          'SHARES_CONCEPT': 'Gemeinsame spezifische Konzepte (SHARES_CONCEPT)', 'LINKS_TO': 'Explizite Links (LINKS_TO)'}

def ev_lines(e, me):
    other = e['target'] if e['source'] == me else e['source']
    src = e['source'] == me
    out = ["- " + alink(other) + " – Score %.3f – Methode %s%s%s" % (e['score'], BT, e['extraction_method'], BT)]
    for ev in e['evidence']:
        t = ev['type']
        if t == 'RULE':
            out.append("    - Regel: %s (semantisch %.3f, IDF-Summe spezifischer Konzepte %.2f)" % (', '.join(ev['fired']), ev['semantic_score'], ev['specific_concept_idf_sum']))
        elif t == 'SHARED_CONCEPT':
            mq = ev['source_quote'] if src else ev['target_quote']; oq = ev['target_quote'] if src else ev['source_quote']
            out.append("    - Konzept %s (IDF %.2f): hier %s / dort %s" % (clink(ev['concept']), ev['idf'], q(mq), q(oq)))
        elif t == 'SEMANTIC_SIMILARITY':
            ms, os_ = (ev['source_section'], ev['target_section']) if src else (ev['target_section'], ev['source_section'])
            mq, oq = (ev['source_quote'], ev['target_quote']) if src else (ev['target_quote'], ev['source_quote'])
            out.append("    - Ähnliche Passage (%.3f): hier Abschnitt „%s“: %s / dort Abschnitt „%s“: %s" % (ev['score'], ms, q(mq) if mq else '–', os_, q(oq) if oq else '–'))
        elif t == 'GENERIC_CONCEPTS_IGNORED':
            out.append("    - Ignorierte generische Konzepte: " + ', '.join(ev['concepts']))
        elif t == 'EXPLICIT_LINK':
            out.append("    - Link: " + ev['url'])
    return out

for f in files:
    a = arts[f]; m = a['meta']
    fm = dict(title=a['title'], author=m.get('Autor'), published=pubdate(m.get('Veröffentlicht', '')), published_raw=m.get('Veröffentlicht'),
              original_url=m.get('Original-URL'), reading_time=m.get('Lesezeit'), medium_post_id=a['post_id'], source=m.get('Quelle (E-Mail)'),
              source_file='articles/' + f, content_sha256=a['sha256'], type='article',
              concepts=sorted({c for (g_, c) in mentions if g_ == f}, key=lambda c: (-mentions[(f, c)]['count'], c)),
              tags=['medium-article'], processing_version=VERSION)
    lines = ['---', ydump(fm), '---', a['body'].rstrip('\n'), '', GEN, '', '## Konzepte (MENTIONS)', '',
             'Nur Fließtext gezählt: ohne Metadatenblock, Code, Bilder, Link-Karten, Autoren- und Werbeblöcke. „zentral“ = mindestens 2 Erwähnungen oder in einer Überschrift.', '']
    for c in fm['concepts']:
        mm = mentions[(f, c)]
        flag = 'zentral' if mm['salient'] else 'beiläufig'
        lines.append("- %s – %d× (%s%s) – %s" % (clink(c), mm['count'], flag, ', generisch' if c in generic else '', q(mm['quotes'][0]) if mm['quotes'] else ''))
    lines += ['', '## Verwandte Artikel', '']
    for rel in ('RELATED_TO', 'LINKS_TO', 'SEMANTICALLY_SIMILAR', 'SHARES_CONCEPT'):
        es = sorted([e for e in by_rel[rel] if f in (e['source'], e['target'])], key=lambda e: -e['score'])
        lines += ['### ' + REL_DE[rel], '']
        if not es:
            lines += ['- keine', '']; continue
        for e in es: lines += ev_lines(e, f)
        lines.append('')
    open(OUT + '/articles/' + f, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines).rstrip() + '\n')

for c in concepts:
    arts_c = sorted([f for f in files if (f, c) in mentions], key=lambda f: -mentions[(f, c)]['count'])
    assert arts_c
    forms = set(vmap[c]['aliases']) | {s for f in arts_c for s in mentions[(f, c)]['forms']}
    seen = {c.lower()}; al = []
    for x in sorted(forms, key=lambda x: (x.lower(), x)):
        if x.lower() not in seen: seen.add(x.lower()); al.append(x)
    fm = dict(title=c, type='concept', category=vmap[c]['category'],
              vocabulary=('config/concepts.yaml (approved)' if vmap[c]['status'] == 'approved' else 'corpus-vocabulary.yaml (curated)'),
              aliases=al, article_count=len(arts_c), idf=round(idf[c], 3), generic=c in generic, processing_version=VERSION)
    lines = ['---', ydump(fm), '---', '# ' + c, '',
             '- Kategorie: ' + fm['category'], '- Vokabular: ' + fm['vocabulary'],
             '- Varianten/Aliase: ' + (', '.join(al) if al else '–'),
             '- Artikel: %d von %d (IDF %.2f%s)' % (len(arts_c), N, idf[c], ', generisch – zählt nicht für SHARES_CONCEPT/RELATED_TO' if c in generic else ''), '',
             '## Artikel (MENTIONS)', '']
    for f in arts_c:
        mm = mentions[(f, c)]
        lines.append("- %s – %d× (%s)" % (alink(f), mm['count'], 'zentral' if mm['salient'] else 'beiläufig'))
        for qq in mm['quotes']: lines.append("    - " + q(qq))
    open(OUT + '/concepts/' + cslug(c) + '.md', 'w', encoding='utf-8', newline='\n').write('\n'.join(lines).rstrip() + '\n')

def nid(x): return ('article:' + arts[x]['post_id']) if x in arts else ('concept:' + cslug(x))
gj = dict(processing_version=VERSION, generated_at=datetime.datetime.now().isoformat(timespec='seconds'), thresholds=T,
          nodes=[dict(id=nid(f), type='article', path='articles/' + f, title=title(f), author=arts[f]['meta'].get('Autor'), content_sha256=arts[f]['sha256']) for f in files] +
                [dict(id=nid(c), type='concept', name=c, slug=cslug(c), category=vmap[c]['category'], status=vmap[c]['status'], df=df[c], idf=round(idf[c], 4), generic=c in generic, aliases=vmap[c]['aliases']) for c in concepts],
          edges=[dict(e, source=nid(e['source']), target=nid(e['target']), source_path=e['source'], target_path=e['target']) for e in edges])
json.dump(gj, open(OUT + '/data/graph.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
rows = []
for (a, b), p in sorted(g['pairs'].items()):
    rows.append(dict(a=a, b=b, semantic=round(p['sem'], 4), idf_weighted_jaccard=round(p['wj'], 4), specific_shared=p['spec'], specific_idf_sum=round(p['ws'], 3), related_rules=p['reasons']))
json.dump(rows, open(OUT + '/data/pair-scores.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
for s in ('prep.py', 'core.py', 'stage.py', 'graph.py', 'export.py', 'validate.py', 'readme.py', 'corpus-vocabulary.yaml'):
    if os.path.exists(BUILD + '/' + s): shutil.copy(BUILD + '/' + s, OUT + '/data/generator/' + s)
json.dump({"alwaysUpdateLinks": False, "newLinkFormat": "absolute", "useMarkdownLinks": False, "showFrontmatter": True}, open(OUT + '/.obsidian/app.json', 'w'), indent=2)
json.dump({"collapse-filter": True, "search": "", "showTags": False, "showAttachments": False, "hideUnresolved": False, "showOrphans": True,
           "colorGroups": [{"query": "path:articles", "color": {"a": 1, "rgb": 14701138}}, {"query": "path:concepts", "color": {"a": 1, "rgb": 5431378}}],
           "showArrow": False}, open(OUT + '/.obsidian/graph.json', 'w'), indent=2)
json.dump(["file-explorer", "global-search", "graph", "backlink", "outgoing-link", "tag-pane", "properties", "page-preview", "outline"], open(OUT + '/.obsidian/core-plugins.json', 'w'), indent=2)
print('written', len(files), 'articles', len(concepts), 'concepts', collections.Counter(e['relationship'] for e in edges))
