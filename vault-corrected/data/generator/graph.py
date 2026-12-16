
import sys, pickle, math, json, shutil, datetime
sys.path.insert(0,'/workspace/vault-corrected-build')
from core import *
OUT = sys.argv[1] if len(sys.argv) > 1 else BUILD + '/vault-corrected'
assert not os.path.exists(OUT), 'output exists: ' + OUT
from sentence_transformers import SentenceTransformer
model = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', device='cpu')

# ---------------- thresholds (documented in README) ----------------
T = dict(salient_min_count=2, generic_df_ratio=0.5, shares_min_idf_sum=1.2, shares_min_specific=2,
         sim_article=0.55, chunk_evidence=0.50, rel_sem_strong=0.60, rel_sem_min=0.50, rel_concept_min=2.5, top_k=3)

st = pickle.load(open(BUILD + '/stage.pkl', 'rb')); data = st['data']; df = st['df']
vocab = load_vocab(); vmap = {c['name']: c for c in vocab}; M = build_matchers(vocab)
arts = {f: parse_article(f) for f in list_articles()}
files = sorted(arts); N = len(files)
idf = {c: math.log(N / d) for c, d in df.items()}
generic = {c for c, d in df.items() if d / N > T['generic_df_ratio']}
def cslug(c): return slugify(c)
assert len({cslug(c) for c in df}) == len(df), 'slug collision'
def alink(f): return f"[[articles/{arts[f]['stem']}|{arts[f]['title'].replace('|','-')}]]"
def clink(c): return f"[[concepts/{cslug(c)}|{c}]]"
def crx(c):
    pats = [form_regex(f) for f in [c.split(' (')[0]] + vmap[c]['aliases']]
    return re.compile('|'.join(pats), 0 if vmap[c]['cs'] else re.I)

def verified(f, q):
    return q if q and q in arts[f]['raw'] else None

# ---------------- MENTIONS ----------------
mentions = {}  # (f,c) -> dict
for f in files:
    for c, v in data[f]['ment'].items():
        rx = crx(c); quotes = []
        lines_sorted = sorted(set(v['lines']), key=lambda n: (n == 0 or arts[f]['lines'][n].startswith('#'), n))
        for n in lines_sorted:
            q = verified(f, pick_quote(arts[f]['lines'][n], rx))
            if q and q not in quotes: quotes.append(q)
            if len(quotes) >= 2: break
        mentions[(f, c)] = dict(count=v['count'], heading=v['heading'], forms=v['forms'], quotes=quotes,
                                 salient=v['count'] >= T['salient_min_count'] or v['heading'])
def salient(f): return {c for (g, c), m in mentions.items() if g == f and m['salient']}

# ---------------- LINKS_TO ----------------
pid2f = {arts[f]['post_id']: f for f in files}
links = []; link_stats = collections.Counter()
for f in files:
    a = arts[f]
    for n, l in enumerate(a['lines']):
        if n in a['meta_idx']: continue
        for m in re.finditer(r'https?://[^\s)\]>]+', l):
            url = m.group(0); link_stats['urls'] += 1
            pm = re.search(r'-([0-9a-f]{12})(?:[/?#]|$)', url)
            if pm and pm.group(1) in pid2f:
                tgt = pid2f[pm.group(1)]
                if tgt == f: link_stats['self'] += 1; continue
                links.append(dict(source=f, target=tgt, url=url, quote=verified(f, l.strip()[:240])))
                link_stats['corpus'] += 1

# ---------------- semantic channel ----------------
def best_sentence_pair(fa, ca, fb, cb):
    def sents(f, ch):
        out = []
        for n in ch['lines']:
            for s in raw_sentences(arts[f]['lines'][n]):
                s = s.strip()
                if len(s) >= 30 and '](' not in s and s in arts[f]['raw']: out.append(s[:300] if len(s) <= 300 else None)
        return [s for s in out if s]
    sa, sb = sents(fa, ca), sents(fb, cb)
    if not sa or not sb: return None, None
    ea = model.encode([clean_inline(s) for s in sa], normalize_embeddings=True)
    eb = model.encode([clean_inline(s) for s in sb], normalize_embeddings=True)
    S = ea @ eb.T; i, j = np.unravel_index(np.argmax(S), S.shape)
    return sa[i], sb[j]

pairs = {}
for a, b in itertools.combinations(files, 2):
    E = data[a]['emb'] @ data[b]['emb'].T
    order = np.argsort(E.ravel())[::-1]
    top = []; used = set()
    for k in order:
        i, j = np.unravel_index(k, E.shape)
        if (i, j) in used: continue
        top.append((float(E[i, j]), int(i), int(j))); used.add((i, j))
        if len(top) >= T['top_k']: break
    sem = float(np.mean([t[0] for t in top]))
    sa, sb = salient(a), salient(b); inter = sa & sb; uni = sa | sb
    spec = sorted([c for c in inter if c not in generic], key=lambda c: (-idf[c], c))
    ws = sum(idf[c] for c in spec)
    wj = sum(idf[c] for c in inter) / max(1e-9, sum(idf[c] for c in uni))
    pairs[(a, b)] = dict(sem=sem, top=top, spec=spec, ws=ws, wj=wj, generic_shared=sorted(inter & generic))

edges = []
def E(src, tgt, rel, score, evidence, method):
    edges.append(dict(source=src, target=tgt, relationship=rel, score=round(score, 4), evidence=evidence,
                      extraction_method=method, processing_version=VERSION))

for (f, c), m in sorted(mentions.items()):
    E(f, c, 'MENTIONS', m['count'], [dict(type='MENTION', count=m['count'], in_heading=m['heading'], salient=m['salient'],
      surface_forms=m['forms'], quotes=m['quotes'])], 'vocabulary_match_longest_first')
for l in links:
    E(l['source'], l['target'], 'LINKS_TO', 1.0, [dict(type='EXPLICIT_LINK', url=l['url'], quote=l['quote'])], 'explicit_link_post_id')

sem_cache = {}
for (a, b), p in pairs.items():
    has_link = any({l['source'], l['target']} == {a, b} for l in links)
    sem_ev = []
    if p['sem'] >= T['sim_article'] or p['sem'] >= T['rel_sem_min']:
        for s, i, j in p['top']:
            if s < T['chunk_evidence']: continue
            ca, cb = data[a]['chunks'][i], data[b]['chunks'][j]
            qa, qb = best_sentence_pair(a, ca, b, cb)
            sem_ev.append(dict(type='SEMANTIC_SIMILARITY', score=round(s, 4), source_section=ca['hp'] or 'Einleitung', target_section=cb['hp'] or 'Einleitung',
                               source_quote=verified(a, qa), target_quote=verified(b, qb)))
    if p['sem'] >= T['sim_article']:
        E(a, b, 'SEMANTICALLY_SIMILAR', p['sem'], sem_ev, 'minilm_chunk_cosine_top3_mean')
    conc_ev = []
    for c in p['spec']:
        qa = (mentions[(a, c)]['quotes'] or [None])[0]; qb = (mentions[(b, c)]['quotes'] or [None])[0]
        conc_ev.append(dict(type='SHARED_CONCEPT', concept=c, idf=round(idf[c], 3), source_mentions=mentions[(a, c)]['count'],
                            target_mentions=mentions[(b, c)]['count'], source_quote=qa, target_quote=qb))
    shares = p['spec'] and (p['ws'] >= T['shares_min_idf_sum'] or len(p['spec']) >= T['shares_min_specific'])
    if shares:
        E(a, b, 'SHARES_CONCEPT', p['wj'], conc_ev + ([dict(type='GENERIC_CONCEPTS_IGNORED', concepts=p['generic_shared'])] if p['generic_shared'] else []),
          'idf_weighted_jaccard_salient_concepts')
    reasons = []
    if has_link: reasons.append('explicit_link')
    if p['sem'] >= T['rel_sem_strong']: reasons.append('strong_semantic_similarity')
    if p['sem'] >= T['rel_sem_min'] and p['ws'] >= T['rel_concept_min']: reasons.append('specific_concepts_plus_similarity')
    p['reasons'] = reasons
    if reasons:
        score = 0.6 * p['sem'] + 0.4 * min(1.0, p['ws'] / 6.0)
        ev = [dict(type='RULE', fired=reasons, semantic_score=round(p['sem'], 4), specific_concept_idf_sum=round(p['ws'], 3))]
        ev += conc_ev[:5] + sem_ev[:2]
        E(a, b, 'RELATED_TO', min(1.0, score + (0.1 if has_link else 0)), ev, 'rule_v1(semantic+idf_concepts+links)')

pickle.dump(dict(edges=edges, pairs=pairs, mentions=mentions, T=T, idf=idf, generic=generic, link_stats=link_stats, links=links), open(BUILD + '/graph.pkl', 'wb'))
cnt = collections.Counter(e['relationship'] for e in edges)
print(cnt, 'generic', sorted(generic), 'links', link_stats)
