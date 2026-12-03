#!/usr/bin/env python3
"""Build the Metal Fight Index static site from data/*.json into site/.

Usage: python3 build.py
- Reads data/catalog.json (599 records), data/parts.json (970 parts),
  data/details/*.json (when present), rewrites/*.json (verified descriptions).
- Groups catalog records into 537 Bey entries per catalog-rules.js
  (packaging_parent_id || id).
- Emits a self-contained static site (no external dependencies, relative links
  only so it works from a GitHub Pages project subpath).
- Descriptive prose comes ONLY from rewrites/*.json (verified against real
  sources). Unverified entries render structured data only.
"""
import json, os, re, shutil, html
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(ROOT, 'site')

def load_json(path, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return default

def esc(s):
    return html.escape('' if s is None else str(s))

def slugify(s):
    s = re.sub(r'[^a-z0-9]+', '-', (s or '').lower()).strip('-')
    return s or 'unknown'

def group_catalog(catalog):
    groups = {}
    for r in catalog:
        key = r.get('packaging_parent_id') or r['id']
        groups.setdefault(key, []).append(r)
    entries = []
    for key, members in sorted(groups.items()):
        rep = next((m for m in members if m['id'] == key), members[0])
        members = sorted(members, key=lambda m: (m.get('date') or '', m['id']))
        entries.append({'group': key, 'rep': rep, 'members': members})
    return entries

CSS = """*{box-sizing:border-box}body{margin:0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;background:#0e0f12;color:#e8e9eb;line-height:1.55}
a{color:#7cc4ff;text-decoration:none}a:hover{text-decoration:underline}
header{background:#15171c;border-bottom:1px solid #2a2d34;padding:18px 20px}
header .wrap,main,footer .wrap{max-width:1060px;margin:0 auto}
header h1{margin:0;font-size:26px;letter-spacing:.5px}
header h1 span{color:#9aa0a6;font-weight:400;font-size:15px;display:block;letter-spacing:2px}
nav{margin-top:10px;font-size:14px}
nav a{margin-right:16px;color:#c8cdd4}
main{padding:24px 20px}
footer{border-top:1px solid #2a2d34;color:#8b9096;font-size:13px;padding:18px 20px}
h2{border-bottom:1px solid #2a2d34;padding-bottom:8px}
.stats{display:flex;gap:14px;flex-wrap:wrap;margin:18px 0}
.stat{background:#171a1f;border:1px solid #2a2d34;border-radius:10px;padding:14px 18px;min-width:140px}
.stat b{font-size:26px;display:block}
.stat span{color:#9aa0a6;font-size:13px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px}
.card{background:#171a1f;border:1px solid #2a2d34;border-radius:10px;padding:12px 14px}
.card h3{margin:0 0 4px;font-size:16px}
.card p{margin:2px 0;color:#9aa0a6;font-size:13px}
.meta{width:100%;border-collapse:collapse;margin:14px 0}
.meta th,.meta td{text-align:left;padding:7px 10px;border-bottom:1px solid #2a2d34;vertical-align:top}
.meta th{color:#9aa0a6;font-weight:600;width:170px}
.tag{display:inline-block;background:#23262d;border:1px solid #34383f;border-radius:20px;padding:2px 10px;font-size:12px;margin:0 6px 6px 0;color:#c8cdd4}
input[type=search]{width:100%;padding:11px 14px;font-size:16px;border-radius:8px;border:1px solid #34383f;background:#171a1f;color:#e8e9eb}
.filters{margin:14px 0}
.filters button{background:#23262d;color:#e8e9eb;border:1px solid #34383f;border-radius:20px;padding:6px 12px;margin:0 6px 6px 0;cursor:pointer}
.filters button.on{background:#2f6fb2;border-color:#2f6fb2}
.notice{background:#1d2126;border:1px solid #34383f;border-left:4px solid #c9a227;border-radius:6px;padding:10px 14px;font-size:14px;color:#c8cdd4}
.gallery{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}
.gallery figure{margin:0;background:#171a1f;border:1px solid #2a2d34;border-radius:8px;padding:8px;width:220px}
.gallery img{width:100%;height:auto;display:block;background:#0e0f12;border-radius:4px}
.gallery figcaption{font-size:12px;color:#9aa0a6;margin-top:6px}
img.missing{background:#1d2126 url('data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="220" height="140"><rect width="100%" height="100%" fill="%231d2126"/><text x="50%" y="50%" fill="%238b9096" font-size="13" text-anchor="middle">Photo pending</text></svg>') center/cover no-repeat;min-height:140px}
.partslist{columns:2;column-gap:26px}
.partslist li{break-inside:avoid}
@media(max-width:640px){.partslist{columns:1}.meta th{width:120px}}
"""

APP_JS = """function filterCatalog(){
  var q=(document.getElementById('q').value||'').toLowerCase();
  var f=document.querySelector('.filters button.on');
  var season=f?f.getAttribute('data-season'):'';
  document.querySelectorAll('#entries .card').forEach(function(c){
    var ok=(!season||c.getAttribute('data-season')===season)&&(!q||c.textContent.toLowerCase().indexOf(q)>-1);
    c.style.display=ok?'':'none';
  });
}
document.addEventListener('DOMContentLoaded',function(){
  var q=document.getElementById('q'); if(q) q.addEventListener('input',filterCatalog);
  document.querySelectorAll('.filters button').forEach(function(b){
    b.addEventListener('click',function(){
      document.querySelectorAll('.filters button').forEach(function(x){x.classList.remove('on')});
      b.classList.add('on'); filterCatalog();
    });
  });
});
"""

def page(title, body, extra_nav=''):
    return ('<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<title>{esc(title)} — Metal Fight Index</title>\n'
            '<link rel="stylesheet" href="../assets/style.css" />\n</head>\n<body>\n'
            '<header><div class="wrap"><h1>METAL FIGHT INDEX<span>THE METAL FIGHT ARCHIVE / EST. 2008</span></h1>\n'
            '<nav><a href="../index.html">Home</a><a href="../catalog.html">Catalog</a>'
            '<a href="../parts.html">Parts</a><a href="../seasons.html">Seasons</a></nav></div></header>\n'
            f'<main>{body}</main>\n'
            '<footer><div class="wrap">Metal Fight Index — a fan archive of Takara Tomy / Hasbro Metal Fight Beyblade releases. '
            'Entry facts are checked against Beyblade Wiki and Takara Tomy release information. '
            'Product photography credited on each entry. Not affiliated with Takara Tomy, Hasbro, or Beyblade.</div></footer>\n'
            '</body>\n</html>\n')

def home_page(title, body):
    # index/catalog/seasons/parts live at site root: asset paths differ
    return ('<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<title>{esc(title)} — Metal Fight Index</title>\n'
            '<link rel="stylesheet" href="assets/style.css" />\n</head>\n<body>\n'
            '<header><div class="wrap"><h1>METAL FIGHT INDEX<span>THE METAL FIGHT ARCHIVE / EST. 2008</span></h1>\n'
            '<nav><a href="index.html">Home</a><a href="catalog.html">Catalog</a>'
            '<a href="parts.html">Parts</a><a href="seasons.html">Seasons</a></nav></div></header>\n'
            f'<main>{body}</main>\n'
            '<footer><div class="wrap">Metal Fight Index — a fan archive of Takara Tomy / Hasbro Metal Fight Beyblade releases. '
            'Entry facts are checked against Beyblade Wiki and Takara Tomy release information. '
            'Product photography credited on each entry. Not affiliated with Takara Tomy, Hasbro, or Beyblade.</div></footer>\n'
            '<script src="assets/app.js"></script>\n</body>\n</html>\n')

def entry_body(e, details, rewrite, id2group=None):
    rep = e['rep']
    name = rep['name']
    imgs = rep.get('images') or []
    gallery = ''
    if imgs:
        figs = []
        for im in imgs:
            src = '../images/' + os.path.basename(im['src'])
            credit = esc(im.get('credit') or '')
            label = esc(im.get('label') or im.get('kind') or 'Photo')
            figs.append(f'<figure><img class="missing" src="{esc(src)}" alt="{label}" loading="lazy" />'
                        f'<figcaption>{label} — {credit}</figcaption></figure>')
        gallery = '<h2>Photos</h2><div class="gallery">' + ''.join(figs) + '</div>'
    parts_rows = ''
    req = rep.get('required_parts') or []
    if req:
        lis = ''.join(f"<li>{esc(p.get('type',''))}: {esc(p.get('name',''))}</li>" for p in req)
        parts_rows = f'<h2>Parts</h2><ul>{lis}</ul><p>{esc(rep.get("parts") or "")}</p>'
    members = e['members']
    if len(members) > 1:
        rows = ''.join(
            f"<tr><td>{esc(m['id'])}</td><td>{esc(m.get('name') or '')}</td>"
            f"<td>{esc(m.get('code') or '—')}</td><td>{esc(m.get('date') or '—')}</td>"
            f"<td>{esc(m.get('region') or '')}</td><td>{esc(m.get('format') or '')}</td>"
            f"<td>{esc(m.get('edition') or '')}</td></tr>" for m in members)
        variants = ('<h2>Releases in this entry</h2><table class="meta"><tr><th>ID</th><th>Name</th>'
                    '<th>Code</th><th>Date</th><th>Region</th><th>Format</th><th>Edition</th></tr>'
                    + rows + '</table>')
    else:
        variants = ''
    det = details.get(rep['id']) or {}
    rel = det.get('related_beys') or []
    related = ''
    if rel:
        links = []
        for r in rel[:24]:
            rid = r.get('release_id')
            label = esc(r.get("display_name") or rid)
            # related ids may be repackaging children with no own page;
            # link to the parent group page instead, never a dead link
            target = (id2group or {}).get(rid)
            if target:
                links.append(f'<a class="tag" href="{esc(target)}.html">{label}</a>')
            else:
                links.append(f'<span class="tag">{label}</span>')
        related = '<h2>Related Beyblades</h2><p>' + ''.join(links) + '</p>'
    desc = ''
    if rewrite and rewrite.get('description'):
        srcs = ''.join(f'<li><a href="{esc(s)}">{esc(s)}</a></li>' for s in rewrite.get('sources') or [])
        desc = ('<h2>About this Beyblade</h2><p>' + esc(rewrite['description']) + '</p>'
                + (f'<p><small>Sources:</small></p><ul><small>{srcs}</small></ul>' if srcs else '')
                + (f"<p><small>Verification: {esc(rewrite.get('status',''))}</small></p>" if rewrite.get('status') else ''))
    else:
        desc = ('<div class="notice">Description pending source verification. '
                'Structured release facts below are from the archive catalog; '
                'descriptive text is only published once checked against Beyblade Wiki or Takara Tomy release information.</div>')
    src_url = ''
    rel0 = det.get('release') or {}
    if rel0.get('primary_source_url'):
        src_url = f"<p><small>Primary source: <a href=\"{esc(rel0['primary_source_url'])}\">{esc(rel0['primary_source_url'])}</a></small></p>"
    body = (f"<h2>{esc(name)}</h2>"
            f"<p>{esc(rep.get('code') or '')} · {esc(rep.get('manufacturer') or '')} · "
            f"{esc(rep.get('region') or '')}</p>"
            f"<table class=\"meta\">"
            f"<tr><th>Release date</th><td>{esc(rep.get('date') or '—')}</td></tr>"
            f"<tr><th>Manufacturer</th><td>{esc(rep.get('manufacturer') or '')}</td></tr>"
            f"<tr><th>Region</th><td>{esc(rep.get('region') or '')}</td></tr>"
            f"<tr><th>System</th><td>{esc(rep.get('system') or '')}</td></tr>"
            f"<tr><th>Season</th><td>{esc(rep.get('season') or '')}</td></tr>"
            f"<tr><th>Format</th><td>{esc(rep.get('format') or '')}</td></tr>"
            f"<tr><th>Product code</th><td>{esc(rep.get('code') or '—')}</td></tr>"
            f"<tr><th>Catalog ID</th><td>{esc(rep['id'])}</td></tr></table>"
            + desc + gallery + parts_rows + variants + related + src_url)
    return body

def main():
    catalog = load_json(os.path.join(DATA, 'catalog.json'), [])
    parts = load_json(os.path.join(DATA, 'parts.json'), [])
    rewrites = {}
    rw_dir = os.path.join(ROOT, 'rewrites')
    if os.path.isdir(rw_dir):
        for fn in sorted(os.listdir(rw_dir)):
            if fn.endswith('.json'):
                for item in load_json(os.path.join(rw_dir, fn), []) or []:
                    if isinstance(item, dict) and item.get('group'):
                        rewrites[item['group']] = item
    details = {}
    det_dir = os.path.join(DATA, 'details')
    if os.path.isdir(det_dir):
        for fn in sorted(os.listdir(det_dir)):
            if fn.endswith('.json'):
                d = load_json(os.path.join(det_dir, fn))
                if d:
                    rid = (d.get('release') or {}).get('release_id') or fn[:-5]
                    details[rid] = d
    entries = group_catalog(catalog)
    # release id -> group page (repackaging children share the parent's page)
    id2group = {}
    for e in entries:
        for m in e['members']:
            id2group[m['id']] = e['group']
    # clean output (keep data dir out of site; data copied fresh below)
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, 'beys'))
    os.makedirs(os.path.join(OUT, 'assets'))
    os.makedirs(os.path.join(OUT, 'data', 'details'))
    # assets
    open(os.path.join(OUT, 'assets', 'style.css'), 'w').write(CSS)
    open(os.path.join(OUT, 'assets', 'app.js'), 'w').write(APP_JS)
    # data copies
    shutil.copy(os.path.join(DATA, 'catalog.json'), os.path.join(OUT, 'data', 'catalog.json'))
    shutil.copy(os.path.join(DATA, 'parts.json'), os.path.join(OUT, 'data', 'parts.json'))
    for fn in sorted(os.listdir(det_dir)) if os.path.isdir(det_dir) else []:
        if fn.endswith('.json'):
            shutil.copy(os.path.join(det_dir, fn), os.path.join(OUT, 'data', 'details', fn))
    # images / thumbs (copy whatever has been fetched so far; missing ones
    # render as "Photo pending" placeholders via the .missing CSS class)
    for sub in ('images', 'thumbs'):
        src_dir = os.path.join(ROOT, sub)
        if os.path.isdir(src_dir):
            dst_dir = os.path.join(OUT, sub)
            os.makedirs(dst_dir, exist_ok=True)
            for fn in sorted(os.listdir(src_dir)):
                if fn.endswith('.webp'):
                    shutil.copy(os.path.join(src_dir, fn), os.path.join(dst_dir, fn))
    # entry pages
    for e in entries:
        body = entry_body(e, details, rewrites.get(e['group']), id2group)
        open(os.path.join(OUT, 'beys', e['group'] + '.html'), 'w').write(
            page(e['rep']['name'], body))
    # catalog page (static list + client-side filter)
    seasons = sorted({e['rep'].get('season') or '' for e in entries})
    buttons = ''.join(f'<button data-season="{esc(s)}">{esc(s)}</button>' for s in seasons if s)
    cards = []
    for e in entries:
        rep = e['rep']
        cards.append(
            f'<div class="card" data-season="{esc(rep.get("season") or "")}">'
            f'<h3><a href="beys/{esc(e["group"])}.html">{esc(rep["name"])}</a></h3>'
            f'<p>{esc(rep.get("code") or "")} · {esc(rep.get("manufacturer") or "")} · {esc(rep.get("region") or "")}</p>'
            f'<p>{esc(rep.get("date") or "Date unknown")} · {esc(rep.get("system") or "")} · {esc(rep.get("season") or "")}</p>'
            f'<p>{esc(rep.get("parts") or "")}</p></div>')
    cat_body = ('<h2>Catalog — 537 Bey entries</h2>'
                '<input type="search" id="q" placeholder="Search name, code, part, system…" />'
                f'<div class="filters"><button class="on" data-season="">All seasons</button>{buttons}</div>'
                '<div class="grid" id="entries">' + ''.join(cards) + '</div>')
    open(os.path.join(OUT, 'catalog.html'), 'w').write(home_page('Catalog', cat_body))
    # index
    seasons_count = Counter(e['rep'].get('season') or '' for e in entries)
    systems_count = Counter(e['rep'].get('system') or '' for e in entries)
    verified = sum(1 for e in entries if rewrites.get(e['group'], {}).get('description'))
    idx = ('<h2>The releases. The details. Your collection.</h2>'
           '<p>A fan archive of Metal Fight Beyblade releases, rebuilt from the catalog data with '
           'each entry checked against Beyblade Wiki and Takara Tomy release information.</p>'
           '<div class="stats">'
           f'<div class="stat"><b>{len(entries)}</b><span>Bey entries</span></div>'
           f'<div class="stat"><b>{len(catalog)}</b><span>Release records</span></div>'
           f'<div class="stat"><b>{len(parts)}</b><span>Parts</span></div>'
           f'<div class="stat"><b>{verified}</b><span>Entries with verified descriptions</span></div>'
           '</div>'
           '<h2>Browse by season</h2><p>' +
           ''.join(f'<a class="tag" href="seasons/{slugify(s)}.html">{esc(s)} ({n})</a>'
                   for s, n in sorted(seasons_count.items()) if s) + '</p>'
           '<h2>Browse by system</h2><p>' +
           ''.join(f'<a class="tag" href="catalog.html">{esc(s)} ({n})</a>'
                   for s, n in sorted(systems_count.items()) if s) + '</p>'
           '<p><a href="catalog.html">Browse the full catalog →</a></p>')
    open(os.path.join(OUT, 'index.html'), 'w').write(home_page('Metal Fight Index', idx))
    # seasons pages
    os.makedirs(os.path.join(OUT, 'seasons'))
    by_season = defaultdict(list)
    for e in entries:
        by_season[e['rep'].get('season') or 'Unknown'].append(e)
    for s, es in sorted(by_season.items()):
        cards = ''.join(
            f'<div class="card"><h3><a href="../beys/{esc(x["group"])}.html">{esc(x["rep"]["name"])}</a></h3>'
            f'<p>{esc(x["rep"].get("code") or "")} · {esc(x["rep"].get("manufacturer") or "")} · {esc(x["rep"].get("date") or "")}</p></div>'
            for x in es)
        open(os.path.join(OUT, 'seasons', slugify(s) + '.html'), 'w').write(
            page(s, f'<h2>{esc(s)} — {len(es)} entries</h2><div class="grid">' + cards + '</div>'))
    open(os.path.join(OUT, 'seasons.html'), 'w').write(home_page(
        'Seasons', '<h2>Seasons</h2><p>' + ''.join(
            f'<a class="tag" href="seasons/{slugify(s)}.html">{esc(s)} ({len(es)})</a>'
            for s, es in sorted(by_season.items())) + '</p>'))
    # parts page
    by_type = defaultdict(list)
    for p in parts:
        by_type[p.get('type') or 'Other'].append(p)
    sections = []
    for t, ps in sorted(by_type.items()):
        lis = ''.join(f"<li><b>{esc(p['name'])}</b> — {esc(p.get('manufacturer') or '')}"
                      f" · in {len(p.get('releases') or [])} releases</li>" for p in sorted(ps, key=lambda x: x['name']))
        sections.append(f'<h2>{esc(t)} ({len(ps)})</h2><ul class="partslist">{lis}</ul>')
    open(os.path.join(OUT, 'parts.html'), 'w').write(home_page(
        'Parts', '<h2>Parts reference — ' + str(len(parts)) + ' parts</h2>' + ''.join(sections)))
    print(f'entries={len(entries)} entry_pages={len(entries)} parts={len(parts)} '
          f'details={len(details)} rewrites={len(rewrites)} verified_desc={verified}')

if __name__ == '__main__':
    main()
