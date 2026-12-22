"""Public, read-only smoke tests. Never submit searches or forms."""
import time
from html.parser import HTMLParser
from urllib import request, parse, robotparser
from xml.etree import ElementTree

BASE = 'https://cargo-mapper.com'
WEIGHT = '/air-freight-chargeable-weight-calculator'


class SameHost(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if parse.urlsplit(newurl)[:2] != ('https','cargo-mapper.com'):
            raise ValueError('Offsite redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def read(path):
    if not path.startswith('/') or path.startswith('//') or '?' in path or '#' in path:
        raise ValueError('Expected a public page')
    for attempt in range(2):
        try:
            req = request.Request(BASE+path,headers={'User-Agent':'CargoMapper-Health/1.0'})
            with request.build_opener(SameHost).open(req,timeout=18) as res:
                if res.status!=200 or res.geturl()!=BASE+path:
                    raise ValueError('Unexpected HTTP status or redirect')
                if path not in ('/robots.txt','/sitemap.xml') and 'noindex' in res.headers.get('X-Robots-Tag','').lower():
                    raise ValueError('Header prevents indexing')
                return res.read(4000000).decode('utf-8-sig')
        except OSError:
            if attempt: raise
            time.sleep(2)


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = self.desc = self.canonical = ''
        self.h1 = 0
        self.blocked = self.inside = False
        self.links = set()

    def handle_starttag(self,tag,attrs):
        a = dict(attrs)
        if tag=='h1': self.h1+=1
        if tag=='title': self.inside=True
        if tag=='link' and a.get('rel')=='canonical': self.canonical=a.get('href','')
        if tag=='meta':
            name=a.get('name','').lower()
            if name=='description': self.desc=a.get('content','')
            if name in ('robots','googlebot') and 'noindex' in a.get('content','').lower(): self.blocked=True
        if tag=='a' and a.get('href','').startswith('/'):
            self.links.add(parse.urlsplit(a['href']).path)

    def handle_data(self,data):
        if self.inside: self.title+=data

    def handle_endtag(self,tag):
        if tag=='title': self.inside=False


def audit():
    rules=robotparser.RobotFileParser()
    rules.parse(read('/robots.txt').splitlines())
    urls = [e.text for e in ElementTree.fromstring(read('/sitemap.xml')).findall('.//{*}loc')]
    if len(set(urls))!=len(urls) or not {BASE+'/',BASE+WEIGHT}<=set(urls) or len(urls)<11:
        raise ValueError('Missing or duplicated sitemap entries')
    if len(urls)>200 or any(not u.startswith(BASE+'/') for u in urls):
        raise ValueError('Unexpected sitemap scope')
    errors=[]
    titles=set()
    pages={}
    for url in urls:
        path=url[len(BASE):]
        try:
            if not rules.can_fetch('Googlebot',url): raise ValueError('Blocked in robots.txt')
            page=Page()
            page.feed(read(path))
            pages[path]=page.links
            if page.blocked or not page.title.strip() or not page.desc.strip() or not page.h1:
                errors.append((path,'indexing or metadata'))
            if page.canonical!=url: errors.append((path,'canonical URL'))
            if page.title in titles: errors.append((path,'duplicate title'))
            titles.add(page.title)
            print(path,page.title[:90])
        except (OSError,ValueError) as err:
            errors.append((path,str(err)[:100]))
        time.sleep(.25)
    reachable={'/'}
    for _ in pages:
        reachable.update(*(pages.get(p,set()) for p in list(reachable)))
    for p in pages.keys()-reachable: errors.append((p,'no path from home'))
    for p,links in pages.items():
        for link in links:
            if link.startswith(('/guides/','/airports/','/routes/')) and link not in pages:
                errors.append((p,'unlisted guide link '+link))
    print(len(urls),'sitemap pages,',len(errors),'issues')
    for issue in errors: print(issue)
    if errors: raise SystemExit(1)


if __name__=='__main__': audit()
