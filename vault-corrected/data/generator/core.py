
import re, os, json, math, sys, itertools, collections, hashlib
sys.path.insert(0, '/workspace/vault-corrected-build')
from prep import *
import yaml, numpy as np

BUILD = '/workspace/vault-corrected-build'
APPROVED = '/workspace/vault-review/unpacked/config/concepts.yaml'
VERSION = 'vault-corrected-v1'

def slugify(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()
    s = s.replace('.', '-').replace('+', 'plus').replace('#', 'sharp')
    s = re.sub(r'[^a-zA-Z0-9]+', '-', s).strip('-').lower()
    return s

def load_vocab():
    out = []; seen = {}
    for src, status in ((APPROVED, 'approved'), (BUILD + '/corpus-vocabulary.yaml', 'curated')):
        for c in yaml.safe_load(open(src, encoding='utf-8'))['concepts']:
            key = c['name'].lower()
            if key in seen: continue
            e = dict(name=c['name'], category=c.get('category', 'concept'), aliases=list(c.get('aliases') or []),
                     cs=bool(c.get('cs', False)), status=status)
            seen[key] = e; out.append(e)
    return out

def form_regex(form):
    parts = re.split(r'[\s-]+', form)
    body = r'[\s\-]?'.join(re.escape(p) for p in parts)
    suffix = r"(?:s|es)?(?:['’]s)?" if re.search(r'[A-Za-z]$', form) else r"(?:['’]s)?"
    return r'(?<![\w\-/.])' + body + suffix + r'(?![\w])'

def build_matchers(vocab):
    ms = []
    for c in vocab:
        for f in [c['name'].split(' (')[0]] + c['aliases']:
            ms.append((len(f), re.compile(form_regex(f), 0 if c['cs'] else re.I), c['name'], f))
    ms.sort(key=lambda x: -x[0])
    return ms

def find_mentions(text, matchers):
    taken = []; hits = []
    for _, rx, name, f in matchers:
        for m in rx.finditer(text):
            s, e = m.span()
            if any(s < te and e > ts for ts, te in taken): continue
            taken.append((s, e)); hits.append((s, e, name, m.group(0)))
    return sorted(hits)

SENT_SPLIT = re.compile(r'(?<=[.!?])\s+(?=[A-Z*\[\(“"])')
def raw_sentences(raw_line):
    s = raw_line.strip()
    s = re.sub(r'^(#{1,6}\s+|>\s+|[-*+]\s+|\d+\.\s+)', '', s)
    return [x for x in SENT_SPLIT.split(s) if x.strip()]

def pick_quote(raw_line, needle_rx=None, maxlen=240):
    best = None
    for sent in raw_sentences(raw_line):
        if needle_rx is not None and not needle_rx.search(re.sub(r'[*_]', '', sent)) and not needle_rx.search(sent): continue
        q = sent.strip()
        if len(q) > maxlen:
            m = needle_rx.search(q) if needle_rx is not None else None
            c = m.start() if m else 0
            st = max(0, c - maxlen // 2); q = q[st:st + maxlen]
            q = q[q.find(' ') + 1:] if st > 0 else q
            q = q[:q.rfind(' ')] if len(q) >= maxlen - 1 else q
        if '](' in q or len(q) < 12: 
            best = best or q; continue
        return q.strip()
    return best.strip() if best else None
