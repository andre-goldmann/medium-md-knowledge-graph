
import sys; sys.path.insert(0,'/workspace/vault-corrected-build')
from core import *
from sentence_transformers import SentenceTransformer
vocab = load_vocab(); M = build_matchers(vocab)
arts = [parse_article(f) for f in list_articles()]
N = len(arts)
model = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', device='cpu')
tok = model.tokenizer
data = {}
for a in arts:
    blocks = prose_blocks(a)
    lines = [(a['title'], 0, clean_inline(a['title']), a['lines'][0], 'heading')] + blocks
    ment = collections.defaultdict(lambda: dict(count=0, lines=[], forms=set(), heading=False))
    for hp, n, txt, raw, kind in lines:
        for s, e, name, surf in find_mentions(txt, M):
            d = ment[name]; d['count'] += 1; d['forms'].add(surf); d['lines'].append(n)
            if kind == 'heading': d['heading'] = True
    # chunks
    secs = collections.OrderedDict()
    for hp, n, txt, raw, kind in blocks:
        if kind == 'heading': secs.setdefault(hp, []); continue
        secs.setdefault(hp, []).append((n, txt))
    chunks = []
    for hp, items in secs.items():
        cur = []; curtok = 0
        for n, txt in items:
            t = len(tok.tokenize(txt))
            if cur and curtok + t > 180:
                chunks.append(dict(hp=hp, lines=[x[0] for x in cur], text=' '.join(x[1] for x in cur)))
                # overlap ~30 tokens: keep last line if short
                keep = [cur[-1]] if len(tok.tokenize(cur[-1][1])) <= 40 else []
                cur = keep; curtok = sum(len(tok.tokenize(x[1])) for x in cur)
            cur.append((n, txt)); curtok += t
        if cur: chunks.append(dict(hp=hp, lines=[x[0] for x in cur], text=' '.join(x[1] for x in cur)))
    chunks = [c for c in chunks if len(tok.tokenize(c['text'])) >= 20]
    data[a['file']] = dict(ment=ment, chunks=chunks)
    print(a['file'][:45], 'concepts', len(ment), 'chunks', len(chunks))
import pickle
for a in arts:
    ch = data[a['file']]['chunks']
    emb = model.encode([(c['hp'] + ': ' + c['text']) for c in ch], normalize_embeddings=True, batch_size=16)
    data[a['file']]['emb'] = emb
df = collections.Counter()
for f, d in data.items():
    for c in d['ment']: df[c] += 1
for f, d in data.items():
    for c, v in d['ment'].items(): v['forms'] = sorted(v['forms'])
    d['ment'] = dict(d['ment'])
pickle.dump(dict(data=data, df=df), open(BUILD + '/stage.pkl', 'wb'))
print('concepts total', len(df))
print(sorted(df.items(), key=lambda x: -x[1])[:25])
