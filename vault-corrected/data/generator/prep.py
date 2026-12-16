
import re, os, json, hashlib, unicodedata
SRC = os.environ.get("SRC", "/workspace/vault-review/unpacked/articles")

META_RE = re.compile(r'^- \*\*(?P<k>[^*]+?):\*\*\s*(?P<v>.*)$')
BOILER_HEAD = re.compile(r'(want to master claude code|want more like this|keep building your ai setup|before we start|^sources$|^reference$|^references$)', re.I)
PROMO_LINE = re.compile(r'(\bclaps?\b|👏|\bfollow\s+(me|\*\*)|subscribe|found this useful\?|share your favorite tools in the comments|support me|follow me on)', re.I)

def list_articles():
    return sorted(f for f in os.listdir(SRC) if f.endswith('.md') and os.path.isfile(os.path.join(SRC, f)))

def parse_article(fn):
    raw = open(os.path.join(SRC, fn), encoding='utf-8').read()
    lines = raw.split('\n')
    assert lines[0].startswith('# '), fn
    title = lines[0][2:].strip()
    meta = {}; meta_idx = []
    i = 1
    while i < len(lines) and lines[i].strip() == '': i += 1
    while i < len(lines):
        m = META_RE.match(lines[i])
        if not m: break
        meta[m.group('k').strip()] = m.group('v').strip(); meta_idx.append(i); i += 1
    # body = original text with the metadata lines removed (H1 kept)
    body_lines = [l for j, l in enumerate(lines) if j not in set(meta_idx)]
    pid = meta.get('Medium-Post-ID') or re.search(r'-([0-9a-f]{12})\.md$', fn).group(1)
    return dict(file=fn, stem=fn[:-3], raw=raw, lines=lines, title=title, meta=meta, meta_idx=meta_idx,
                body='\n'.join(body_lines), post_id=pid, sha256=hashlib.sha256(raw.encode('utf-8')).hexdigest())

def is_fence(l):
    s = l.lstrip()
    return s.startswith('```') or s.startswith('~~~')

def prose_blocks(a):
    """Yield (heading_path, line_no, cleaned_text, raw_line) for prose lines only.
    Excludes: H1/metadata, fenced code, indented code, boilerplate sections, promo lines,
    link cards, images, table separator rows, ASCII diagrams."""
    lines = a['lines']; meta = set(a['meta_idx'])
    in_fence = False; heads = []; boiler_level = None; prev_blank = True; in_list = False
    out = []
    for n, l in enumerate(lines):
        if n == 0 or n in meta: prev_blank = (l.strip()==''); continue
        if is_fence(l):
            in_fence = not in_fence; prev_blank = False; continue
        if in_fence: continue
        if l.strip() == '': prev_blank = True; continue
        # indented code: 4+ spaces / tab, after a blank line, not a list continuation
        if (l.startswith('    ') or l.startswith('\t')) and not re.match(r'^\s+([-*+]|\d+\.)\s', l) and (prev_blank or out and out[-1][4]=='code') and not in_list:
            out.append((None, n, None, l, 'code')); prev_blank = False; continue
        prev_blank = False
        m = re.match(r'^(#{1,6})\s+(.*)$', l)
        if m:
            lvl = len(m.group(1)); text = clean_inline(m.group(2))
            if boiler_level is not None and lvl <= boiler_level: boiler_level = None
            heads = [h for h in heads if h[0] < lvl] + [(lvl, text)]
            if BOILER_HEAD.search(text.strip(' 🚀🦸🏻‍♀️*')): boiler_level = lvl
            in_list = False
            if boiler_level is None:
                out.append((' > '.join(h[1] for h in heads), n, text, l, 'heading'))
            continue
        in_list = bool(re.match(r'^\s*([-*+]|\d+\.)\s', l)) or (in_list and l.startswith('  '))
        if boiler_level is not None: continue
        s = l.strip()
        if s.startswith('![') or s.startswith('[**') or s.startswith('*') and 'medium.com' in s: continue
        if re.match(r'^\|?\s*:?-{3,}', s): continue  # table separator
        if PROMO_LINE.search(s): continue
        if re.fullmatch(r'[\s|v^<>\-=+*/\\]+', s): continue  # ascii diagram rows
        txt = clean_inline(s)
        if len(re.findall(r'[A-Za-z]{2,}', txt)) < 2: continue
        out.append((' > '.join(h[1] for h in heads), n, txt, l, 'prose'))
    return [o for o in out if o[4] != 'code']

def clean_inline(s):
    s = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', s)
    s = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', s)
    s = re.sub(r'https?://\S+', ' ', s)
    s = re.sub(r'[*_]{1,3}', '', s)
    s = s.replace('`', '')
    s = re.sub(r'^\s*(>|[-*+]|\d+\.)\s+', '', s)
    s = s.replace('|', ' ')
    return re.sub(r'\s+', ' ', s).strip()
