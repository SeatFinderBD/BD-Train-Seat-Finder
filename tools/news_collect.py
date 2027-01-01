#!/usr/bin/env python3
"""Collect railway headlines into news.json (headline, paper, time, link, the paper's own photo link).
Obeys robots.txt, identifies itself, keeps 7 days; only the latest passenger notice of the railway is kept, however old. No article text is stored or copied."""
import gzip, html, json, re, sys, time, unicodedata, urllib.parse, urllib.request, urllib.robotparser
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

UA = 'BDTrainSeatFinderNews/1.0 (+mailto:seatfinderbd@gmail.com)'
BN = timezone(timedelta(hours=6))
RAIL = re.compile(unicodedata.normalize('NFC', r'(?<![\u0980-\u09FF])(রেল(?!িং)|ট্রেন(?!্ড|িং))|\brail(way|ways)?\b|\btrains?\b(?!\s+(youth|women|farmers|teachers|officials|people|students))'), re.I)
SOURCES = [  # (paper, language, list of headlines)
    ('প্রথম আলো', 'bn', 'https://www.prothomalo.com/news_sitemap.xml'),
    ('যুগান্তর', 'bn', 'https://www.jugantor.com/news_sitemap.xml'),
    ('ঢাকা পোস্ট', 'bn', 'https://www.dhakapost.com/sitemaps/news-sitemap.xml'),
    ('টিবিএস বাংলা', 'bn', 'https://www.tbsnews.net/bangla/googlenews.xml'),
    ('Prothom Alo', 'en', 'https://en.prothomalo.com/news_sitemap.xml'),
    ('The Daily Star', 'en', 'https://www.thedailystar.net/googlenews.xml'),
    ('The Business Standard', 'en', 'https://www.tbsnews.net/bangladesh/rss.xml'),
    ('bdnews24', 'en', 'https://bdnews24.com/news_sitemap.xml'),
]
TOPIC = ('প্রথম আলো', 'https://www.prothomalo.com/topic/%E0%A6%B0%E0%A7%87%E0%A6%B2%E0%A6%93%E0%A6%AF%E0%A6%BC%E0%A7%87')
NOTICES = 'https://railway.gov.bd/pages/notices'
# the app is about Bangladesh Railway: no metro rail, and no other country's trains unless Bangladesh is part of the story
def nfc(s): return unicodedata.normalize('NFC', s)
METRO = re.compile(nfc(r'মেট্রো(?!পলিট)|\bmetro(?!politan)'), re.I)
ABROAD = re.compile(nfc(r'ভারত|কলকাতা|দিল্লি|মুম্বা|পাকিস্তান|চীন|জাপান|ইরান|রাশিয়া|ইউক্রেন|যুক্তরাজ্য|যুক্তরাষ্ট্র|ব্রিটেন|লন্ডন|স্পেন|ফ্রান্স|ইউরোপ|থাইল্যান্ড|\b(India|Indian|Kolkata|Delhi|Mumbai|Pakistan|China|Japan|Iran|Russia|Ukraine|UK|US|London|Spain|France|Europe|Thailand)\b'))
HOME = re.compile(nfc(r'বাংলাদেশ|ঢাকা|চট্টগ্রাম|মৈত্রী|বন্ধন|মিতালী|Bangladesh|Dhaka|Chattogram|Chittagong|Maitree|Bandhan|Mitali'), re.I)
def ours(title):
    t = nfc(title)
    return not METRO.search(t) and (not ABROAD.search(t) or bool(HOME.search(t)))
STAFF = re.compile('নিয়োগ|বদলি|পদায়ন|পদোন্নতি|ছুটি|অবসর|পিআরএল|পেনশন|ভবিষ্য|অনাপত্তি|এনওসি|পাসপোর্ট')
STAFF = re.compile(unicodedata.normalize('NFC', STAFF.pattern))
NOTICE = 'রেলওয়ে নোটিশ'
# only notices a passenger cares about: meetings and tenders are office business
ABOUT = re.compile(unicodedata.normalize('NFC', 'ট্রেন|টিকেট|টিকিট|যাত্রী|ভাড়া|সময়সূচি|জরুরি'))
OFFICE = re.compile(unicodedata.normalize('NFC', 'সভা|দরপত্র|দরপ্রস্তাব|টেন্ডার|ইজারা|(?i:tender|pre-bid)'))
RB = {}

def get(url, limit=4000000):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=25) as r:
        d = r.read(limit)
    return gzip.decompress(d) if d[:2] == b'\x1f\x8b' else d

def allowed(url):
    p = urllib.parse.urlsplit(url); h = p.scheme + '://' + p.netloc
    if h not in RB:
        rp = urllib.robotparser.RobotFileParser()
        try: rp.parse(get(h + '/robots.txt').decode('utf-8', 'replace').splitlines())
        except urllib.error.HTTPError as e:
            if e.code in (404, 410): rp.parse([])
            else: rp = None
        except Exception: rp = None
        RB[h] = rp
    return RB[h] is not None and RB[h].can_fetch(UA, url)

def page(url, limit=4000000):
    if not allowed(url): raise RuntimeError('robots')
    time.sleep(1.5)
    return get(url, limit)

def when(s):
    for f in (lambda: datetime.fromisoformat(s.replace('Z', '+00:00')), lambda: parsedate_to_datetime(s),
              lambda: datetime.strptime(s, '%a, %d %b %Y %H:%M %z')):
        try:
            d = f(); return d if d.tzinfo else d.replace(tzinfo=BN)
        except Exception: pass
    return None

def clean(s): return unicodedata.normalize('NFC', ' '.join(html.unescape(s or '').split()))

def listing(url):
    root = ET.fromstring(page(url).lstrip())
    for el in root.iter():
        if el.tag.split('}')[-1] not in ('item', 'url', 'entry'): continue
        f, img = {}, ''
        for c in el.iter():
            tag = c.tag.split('}')[-1]; val = (c.text or '').strip()
            if '/sitemap-image/' in c.tag and tag == 'loc': img = img or val; continue
            if tag in ('content', 'thumbnail', 'enclosure') and c.get('url'): img = img or c.get('url')
            if val: f.setdefault(tag, val)
        yield (clean(f.get('title')), f.get('loc') or f.get('link') or '',
               when(f.get('publication_date') or f.get('pubDate') or f.get('published') or f.get('lastmod') or ''), img)

def meta(url):
    """The share picture and publish time an article page declares."""
    t = page(url, 600000).decode('utf-8', 'replace')
    def m(name):
        for tag in re.findall(r'<meta[^>]+>', t):
            if re.search(r'(property|name)=["\']%s["\']' % re.escape(name), tag):
                c = re.search(r'content=["\']([^"\']+)', tag)
                if c: return html.unescape(c.group(1))
        return ''
    d = m('article:published_time') or (re.findall(r'"datePublished"\s*:\s*"([^"]+)', t) or [''])[0]
    return clean(m('og:title')), when(d) if d else None, m('og:image')

def main(out, old):
    now = datetime.now(timezone.utc); floor = now - timedelta(days=7)
    keep = {}
    try:
        for x in json.load(open(old, encoding='utf-8'))['items']: keep[x['u']] = x
    except Exception: pass
    def add(paper, lang, title, url, d, img):
        if not (title and ours(title) and url.startswith('https://') and d and floor <= d <= now + timedelta(hours=1)): return
        dead = 'https://cdn.dhakapost.com/'   # their sitemap's photo links answer 404; the article page has the working one
        if img.startswith(dead): img = ''
        if url in keep and not keep[url]['i'].startswith(dead): return
        if not img:
            try: img = meta(url)[2]
            except Exception: pass
        keep[url] = {'s': paper, 'l': lang, 't': title[:200], 'u': url, 'd': d.isoformat(),
                     'i': img if img.startswith('https://') else ''}
    for paper, lang, src in SOURCES:
        try:
            rows = list(listing(src)); hit = [r for r in rows if RAIL.search(r[0])]
            for r in hit[:25]: add(paper, lang, *r)
            print('OK', src, len(rows), 'rail', len(hit), 'photos', sum(bool(r[3]) for r in hit))
        except Exception as e: print('FAIL', src, type(e).__name__, str(e)[:80])
    try:  # the paper's own railway topic page
        t = page(TOPIC[1]).decode('utf-8', 'replace')
        urls = [u for u in dict.fromkeys(re.findall(r'https://www\.prothomalo\.com/[a-z-]+(?:/[a-z-]+)?/[a-z0-9]{10}(?![a-z0-9/])', t)) if '/topic/' not in u]
        n = 0
        for u in urls[:20]:
            if u in keep: continue
            try:
                title, d, img = meta(u)
                add(TOPIC[0], 'bn', title.split(' | ')[0], u, d, img); n += 1
            except Exception: pass
        print('OK topic links', len(urls), 'read', n)
    except Exception as e: print('FAIL topic', type(e).__name__, str(e)[:80])
    try:  # official notices: title + link from the board
        t = page(NOTICES).decode('utf-8', 'replace')
        found = []
        for r in re.findall(r'<tr[\s\S]*?</tr>', t):
            day = re.search(r'(\d{1,2}/\d{1,2}/\d{4})</td>', r)
            title = re.search(r'<td[^>]*data-column="title"[^>]*>([\s\S]*?)</td>', r)
            link = re.search(r'<a[^>]+href="([^"#]+)"', r)
            if not (day and title and link): continue
            name = clean(re.sub(r'<[^>]+>', ' ', title.group(1)))
            if STAFF.search(name) or OFFICE.search(name) or not ABOUT.search(name): continue
            d = datetime.strptime(day.group(1), '%m/%d/%Y').replace(hour=12, tzinfo=BN)
            # a notice without a PDF links to its own page with a relative, Bengali address
            url = urllib.parse.urljoin(NOTICES, urllib.parse.quote(html.unescape(link.group(1)), safe=':/?=&%#'))
            if url.startswith('https://') and d <= now + timedelta(days=1):
                found.append((d, url, name))
        if found:   # only the latest one; the board lists the newest first, so a tie keeps the upper row
            d, url, name = max(found, key=lambda f: f[0])
            item = keep.get(url) or {'s': NOTICE, 'l': 'bn', 't': name[:200], 'u': url, 'd': min(d, now).isoformat(), 'i': ''}
            for k in [k for k, x in keep.items() if x['s'] == NOTICE]: del keep[k]
            keep[url] = item
        print('OK notice kept', len(found[:1]))
    except Exception as e: print('FAIL notices', type(e).__name__, str(e)[:80])
    def newest(rows): return sorted(rows, key=lambda x: when(x['d']), reverse=True)
    notices = newest(x for x in keep.values() if x['s'] == NOTICE)[:1]
    papers = newest(x for x in keep.values() if x['s'] != NOTICE and when(x['d']) >= floor and ours(x['t']))[:80]
    items = newest(notices + papers)
    json.dump({'at': now.isoformat(), 'items': items}, open(out, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('total', len(items), {p: sum(x['s'] == p for x in items) for p in {x['s'] for x in items}})
    for x in items[:40]: print(' -', x['d'][:10], x['s'], '|', x['t'][:80], '| img' if x['i'] else '')

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
