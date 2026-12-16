
import sys, json, re, os, collections, itertools, sqlite3, hashlib
sys.path.insert(0,'/workspace/vault-corrected-build')
import yaml
from prep import parse_article, list_articles, SRC
V = sys.argv[1]
rep = {}
mdfiles = []
for root, ds, fs in os.walk(V):
    if '/.obsidian' in root: continue
    for f in fs:
        if f.endswith('.md'): mdfiles.append(os.path.relpath(os.path.join(root, f), V))
mdset = {p[:-3] for p in mdfiles}
# 1 links
def strip_code(t):
    t = re.sub(r'(?ms)^\s*(```|~~~).*?^\s*(```|~~~)[^\n]*$', '', t)
    return re.sub(r'`[^`\n]*`', '', t)
total = 0; broken = []; unqual = []; targets = collections.Counter(); inbound = collections.Counter()
for p in mdfiles:
    t = strip_code(open(os.path.join(V, p), encoding='utf-8').read())
    for m in re.finditer(r'\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]', t):
        total += 1; tgt = m.group(1).strip()
        if '/' not in tgt: unqual.append((p, tgt))
        if tgt not in mdset: broken.append((p, tgt))
        inbound[tgt] += 1
# basename ambiguity
base = collections.Counter(os.path.basename(x) for x in mdset)
rep['links'] = dict(total=total, broken=len(broken), unqualified=len(unqual), broken_examples=broken[:5], ambiguous_basenames=[b for b, n in base.items() if n > 1])
orph = [x for x in mdset if x.startswith(('articles/', 'concepts/')) and inbound[x] == 0]
rep['notes_without_inbound_links'] = orph
# 2 empty
rep['empty_files'] = [p for p in mdfiles if os.path.getsize(os.path.join(V, p)) == 0 or not open(os.path.join(V, p), encoding='utf-8').read().strip()]
# 3 frontmatter
bad_fm = []
for p in mdfiles:
    t = open(os.path.join(V, p), encoding='utf-8').read()
    if p.startswith(('articles/', 'concepts/')):
        m = re.match(r'^---\n(.*?)\n---\n', t, re.S)
        try:
            d = yaml.safe_load(m.group(1)); assert isinstance(d, dict) and d.get('title')
        except Exception as e: bad_fm.append((p, str(e)[:80]))
rep['frontmatter_errors'] = bad_fm
# 4 bodies
GEN = '\n\n%% Ab hier: automatisch erzeugt'
body_bad = []; meta_bad = []
src_files = list_articles()
for f in src_files:
    a = parse_article(f)
    t = open(os.path.join(V, 'articles', f), encoding='utf-8').read()
    m = re.match(r'^---\n(.*?)\n---\n', t, re.S); fm = yaml.safe_load(m.group(1))
    body = t[m.end():t.index(GEN)]
    if body != a['body'].rstrip('\n'): body_bad.append(f)
    exp = dict(title=a['title'], author=a['meta']['Autor'], original_url=a['meta']['Original-URL'], reading_time=a['meta']['Lesezeit'], medium_post_id=a['meta']['Medium-Post-ID'], source=a['meta']['Quelle (E-Mail)'])
    for k, v in exp.items():
        if fm.get(k) != v: meta_bad.append((f, k))
    if fm['title'] == f[:-3]: meta_bad.append((f, 'title==filename'))
rep['article_notes'] = len([p for p in mdfiles if p.startswith('articles/')]); rep['source_articles'] = len(src_files)
rep['body_mismatches'] = body_bad; rep['metadata_mismatches'] = meta_bad
# 5 quotes
g = json.load(open(V + '/data/graph.json', encoding='utf-8'))
raw = {f: open(os.path.join(SRC, f), encoding='utf-8').read() for f in src_files}
nq = 0; badq = []
for e in g['edges']:
    for ev in e['evidence']:
        for k in ('quotes', 'quote', 'source_quote', 'target_quote'):
            if k not in ev: continue
            vals = ev[k] if isinstance(ev[k], list) else [ev[k]]
            for v in vals:
                if v is None: continue
                f = e['target_path'] if k == 'target_quote' else e['source_path']
                nq += 1
                if v not in raw[f]: badq.append((e['relationship'], f[:30], v[:60]))
rep['evidence_quotes'] = dict(checked=nq, not_verbatim=len(badq), examples=badq[:5])
# quotes must not come from metadata block
metaq = 0
for e in g['edges']:
    for ev in e['evidence']:
        for k in ('quotes','source_quote','target_quote'):
            vals = ev.get(k) if isinstance(ev.get(k), list) else [ev.get(k)]
            for v in vals:
                if v:
                    ls = raw[e['target_path'] if k=='target_quote' else e['source_path']].split('\n')
                    if not any(v in l for l in ls if not l.startswith('- **')): metaq += 1
rep['quotes_only_in_metadata_block'] = metaq
# 6 concept quality
cons = [n for n in g['nodes'] if n['type'] == 'concept']
sus = []
for n in cons:
    nm = n['name']
    if re.match(r'(?i)^(a|an|the|it|you|we|they|this|that|my|your|our)\b', nm): sus.append((nm, 'leading article/pronoun'))
    if re.search(r'\d{1,2}:\d{2}|https?:|www\.|[{};=<>]|\.jsonl?$|\.py$', nm): sus.append((nm, 'time/url/code/file'))
    if nm.lower() in ('utc', 'quelle', 'lesezeit', 'autor', 'medium-post-id', 'e-mail', 'readme'): sus.append((nm, 'metadata label'))
    if len(nm) > 40 or len(nm) < 2: sus.append((nm, 'length'))
keys = collections.defaultdict(list)
for n in cons:
    k = re.sub(r"['’]s$", '', re.sub(r'[\s\-_]+', '', n['name'].lower())).rstrip('s')
    keys[k].append(n['name'])
rep['concepts'] = dict(count=len(cons), suspicious=sus, case_hyphen_plural_duplicates=[v for v in keys.values() if len(v) > 1],
    concepts_without_articles=[n['name'] for n in cons if not any(e['relationship'] == 'MENTIONS' and e['target'] == n['id'] for e in g['edges'])],
    by_status=collections.Counter(n['status'] for n in cons))
# 7 density
rel = collections.defaultdict(set)
for e in g['edges']:
    if e['relationship'] != 'MENTIONS': rel[e['relationship']].add(frozenset((e['source_path'], e['target_path'])))
npairs = len(src_files) * (len(src_files) - 1) // 2
rep['edges'] = dict(collections.Counter(e['relationship'] for e in g['edges']))
rep['density'] = {k: f"{len(v)}/{npairs}" for k, v in rel.items()}
rep['related_equals_shares'] = rel['RELATED_TO'] == rel['SHARES_CONCEPT']
rep['related_overlap_shares'] = len(rel['RELATED_TO'] & rel['SHARES_CONCEPT'])
rep['self_links'] = sum(1 for e in g['edges'] if e['relationship'] == 'LINKS_TO' and e['source_path'] == e['target_path'])
# 8 evals
def evaluate(relpairs, sharepairs, label):
    corpus = set(src_files)
    out = {}
    # connection validity jsonl
    cv = [json.loads(l) for l in open(SRC + '/evals/connection-validity.pairs.jsonl', encoding='utf-8') if l.strip()]
    rows = []
    for c in cv:
        a, b = c['article_a']['file'], c['article_b']['file']
        if a in corpus and b in corpus:
            k = frozenset((a, b)); r_, s_ = k in relpairs, k in sharepairs
            if c['label'] == 'unrelated': ok = not r_ and not s_
            elif c['label'] == 'partially_related': ok = s_ and not r_
            else: ok = r_ and s_
            rows.append(dict(id=c['id'], label=c['label'], hard_negative=c.get('hard_negative'), RELATED_TO=r_, SHARES_CONCEPT=s_, verdict='PASS' if ok else 'FAIL'))
    out['cv_in_corpus'] = rows; out['cv_total'] = len(cv)
    out['cv_one_article_in_corpus'] = sum(1 for c in cv if (c['article_a']['file'] in corpus) != (c['article_b']['file'] in corpus))
    lp = yaml.safe_load(open(SRC + '/evals/labeled-pairs.yaml', encoding='utf-8'))['pairs']
    cnt = collections.Counter(); 
    for p in lp:
        k = frozenset((p['source_path'], p['target_path']))
        if not (p['source_path'] in corpus and p['target_path'] in corpus): cnt['missing'] += 1; continue
        cnt[(p['label'], k in relpairs)] += 1
    tp = cnt[('strongly_related', True)]; fp = cnt[('partially_related', True)] + cnt[('unrelated', True)]; fn = cnt[('strongly_related', False)]
    out['labeled'] = {f"{l}": f"{cnt[(l, True)]}/{cnt[(l, True)] + cnt[(l, False)]}" for l in ('strongly_related', 'partially_related', 'unrelated')}
    out['labeled']['missing'] = cnt['missing']
    out['labeled_precision_strict'] = round(tp / max(1, tp + fp), 3)
    out['labeled_precision_partial_ok'] = round((tp + cnt[('partially_related', True)]) / max(1, tp + fp), 3)
    out['labeled_recall'] = round(tp / max(1, tp + fn), 3)
    out['labeled_unrelated_with_related'] = cnt[('unrelated', True)]
    return out
rep['eval_new'] = evaluate(rel['RELATED_TO'], rel['SHARES_CONCEPT'], 'new')
# old graph from knowledge.db
db = sqlite3.connect('/workspace/vault-review/unpacked/data/knowledge.db')
idp = dict(db.execute('select id, path from articles'))
old = collections.defaultdict(set)
for s, t, typ in db.execute('select source_id, target_id, relationship_type from article_relationships'):
    ps, pt = os.path.basename(idp[s]), os.path.basename(idp[t])
    old[typ].add(frozenset((ps, pt)))
real = set(src_files)
rep['old_density'] = {k: f"{len([p for p in v if p <= real])}/{npairs}" for k, v in old.items()}
rep['old_edges'] = {k: len(v) for k, v in old.items()}
rep['eval_old'] = evaluate(old['RELATED_TO'], old['SHARES_CONCEPT'], 'old')
print(json.dumps(rep, indent=1, ensure_ascii=False, default=str))
