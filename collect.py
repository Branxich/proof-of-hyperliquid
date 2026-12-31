import json, os, re, time, urllib.parse, urllib.request
from pathlib import Path
from datetime import datetime

FILE = Path('public/posts.json')
QUERY = '(@HyperliquidX OR Hyperliquid OR $HYPE OR HyperEVM OR HyperCore OR "Hyperliquid L1" OR "HIP-4" OR "HIP-3" OR "Hyper Foundation" OR "Hyperliquid Policy Center") -filter:retweets -filter:replies'
NOW = int(time.time())

def api(route, **params):
    url = 'https://api.tweetapi.com/tw-v2/' + route + '?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'X-API-Key': os.environ['TWEETAPI_API_KEY']})
    with urllib.request.urlopen(req, timeout=45) as response:
        return json.load(response)

def normalize(row):
    x = row.get('content') or row
    msg = x.get('fullText') or x.get('text') or ''
    if x.get('isRetweet') or x.get('isReply') or x.get('isPromoted'):
        return
    tags = [t for t in TERMS if re.search(re.escape(t)+r"(?![a-z0-9_])",msg,re.I)]
    author = x.get('author') or {}
    name = author.get('username','')
    if not tags or not re.fullmatch('[A-Za-z0-9_]{1,15}',name) or not str(x.get('id')).isdigit(): return
    at = int(datetime.fromisoformat(x['createdAt'].replace('Z','+00:00')).timestamp())
    metrics = [int(x.get(k+'Count') or 0) for k in ('like','reply','retweet','quote')]
    return dict(id=str(x['id']),user=name,uid=str(author.get('id') or name.lower()),at=at,tags=tags,
                views=int(x['viewCount']) if x.get('viewCount') is not None else None,
                likes=metrics[0],replies=metrics[1],reposts=metrics[2],quotes=metrics[3],checked=NOW)

from datetime import date,timedelta,timezone
import urllib.error,sys
TERMS=['@HyperliquidX','Hyperliquid','$HYPE','HyperEVM','HyperCore','Hyperliquid L1','HIP-4','HIP-3','Hyper Foundation','Hyperliquid Policy Center']
STATE=Path('state.json')
def write(p,data):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,separators=(',',':')))
    tmp.replace(p)
def step(s,rows,cursor):
    day=s['day']
    path=Path('public',day+'.json')
    posts={p['id']:p for p in json.loads(path.read_text())} if path.exists() else {}
    page=s.get('page',0)+1
    if page==1:
        print(f"UTC day {day}" + (" (continued)" if s.get('cursor') else ""),flush=True)
    in_day=0
    for row in rows:
        stamp=(row.get('content') or row).get('createdAt')
        if stamp and datetime.fromisoformat(stamp.replace('Z','+00:00')).astimezone(timezone.utc).date().isoformat()==day:
            in_day+=1
        p=normalize(row)
        if p and datetime.fromtimestamp(p['at'],timezone.utc).date().isoformat()==day: posts[p['id']]=p
    write(path,list(posts.values()))
    s['counts'][day]=len(posts)
    if cursor and cursor==s.get('cursor'): raise ValueError('repeated cursor')
    print(f"hyperliquid page {page} rows {len(rows)} in UTC day {in_day} has next {str(bool(cursor)).lower()}",flush=True)
    s['page']=page if cursor else 0
    s['cursor']=cursor or ''
    if not cursor:
        if day=='2026-12-30':s['status']='complete'
        else:s['day']=(date.fromisoformat(day)+timedelta(days=1)).isoformat()
    s['at']=int(time.time())
def flush(s):
    write(STATE,s)
    write(FILE,{k:v for k,v in s.items() if k!='cursor'})

def cache_portraits(state):
    from concurrent.futures import ThreadPoolExecutor
    root=Path('public')
    folder=root/'portraits'
    folder.mkdir(exist_ok=True)
    scores={}
    for day in sorted(state['counts']):
        for p in json.loads((root/(day+'.json')).read_text()):
            a=scores.setdefault(p['uid'],dict(posts=0,views=0,likes=0))
            a['user']=p['user'].lower()
            a['posts']+=1
            a['views']+=p['views'] or 0
            a['likes']+=p['likes']
    users=set()
    for key in ('views','likes','posts'):
        top=sorted(scores.values(),key=lambda a:(-a[key],-a['likes'],-a['posts'],a['user']))[:500]
        users.update(a['user'] for a in top)
    previous=json.loads((root/'portraits.json').read_text())
    users.difference_update(previous)
    names=sorted(n for n in users if re.fullmatch('[a-z0-9_]{1,15}',n))
    urls={"starplatinum_":"https://pbs.twimg.com/profile_images/1966558508125429760/G9a846Vz_normal.jpg","artemis":"https://pbs.twimg.com/profile_images/2085437070009348096/Pzr_F5oJ_normal.jpg","binance":"https://pbs.twimg.com/profile_images/2135683399503286272/TRsiXZO-_normal.png","treenewsfeed":"https://pbs.twimg.com/profile_images/1765782465740673024/ngDalbvj_normal.jpg","jameswynnreal":"https://pbs.twimg.com/profile_images/2137120564670328832/bbgwiY-g_normal.png","amitisinvesting":"https://pbs.twimg.com/profile_images/1691241014659301377/yybT0mFC_normal.jpg","hyperswapx":"https://pbs.twimg.com/profile_images/2008202311873544192/nnkMb5Qy_normal.jpg","damidefi":"https://pbs.twimg.com/profile_images/1964533406399942657/6mf-WCsr_normal.jpg"}
    for i in range(0,len(names),100):
        for row in api('user/by-usernames',usernames=','.join(names[i:i+100]))['data']:
            name=row['username'].lower()
            url=row.get('avatar') or ''
            if name in names and re.fullmatch(r'https://pbs\.twimg\.com/profile_images/[0-9]+/[\w.-]+',url):
                urls[name]=url
    def download(item):
        name,url=item
        for src in dict.fromkeys([url.replace('_normal.','_bigger.'),url]):
            try:
                with urllib.request.urlopen(src,timeout=6) as response:
                    data=response.read(512001)
                if len(data)>512000:continue
                for magic,ext in [(b'\xff\xd8\xff','jpg'),(b'\x89PNG','png'),(b'GIF8','gif'),(b'RIFF','webp')]:
                    if data.startswith(magic):
                        path=folder/(name+'.'+ext)
                        path.write_bytes(data)
                        return str(path.relative_to(root))
            except OSError:pass
        return url
    with ThreadPoolExecutor(10) as pool:
        result=dict(zip(urls,pool.map(download,urls.items())))
    write(root/'portraits.json',{**previous,**result})
    print('Portraits: requested',len(names),'resolved',len(result),'local',sum(v.startswith('portraits/') for v in result))

if __name__=='__main__':
    s=json.loads(STATE.read_text())
    if s['status'] =='complete':
        if os.getenv('GITHUB_EVENT_NAME')=='push' and len(json.loads(Path('public/portraits.json').read_text()))==191:
            cache_portraits(s)
        sys.exit()
    if not os.getenv('TWEETAPI_API_KEY'):sys.exit('Missing repository secret TWEETAPI_API_KEY')
    remaining=int(api('account/usage')['data']['availableUnits'])
    if remaining<1:
        s['status']='balance';flush(s);sys.exit()
    s['status']='running'
    failures=0
    print(f"Resume UTC {s['day']} · used {s['used']}",flush=True)
    deadline=time.monotonic()+10800
    while time.monotonic() < deadline and remaining > 0 and s['status'] == 'running':
        start=int(datetime.fromisoformat(s['day']).replace(tzinfo=timezone.utc).timestamp())
        params=dict(query=f'{QUERY} since_time:{start} until_time:{start+86400}',type='Latest')
        if s['cursor']:params['cursor']=s['cursor']
        remaining-=1
        s['used']+=1
        try:
            r=api('search',**params)
            step(s,r['data'],r['pagination']['nextCursor'])
        except urllib.error.HTTPError as e:
            if e.code in (500,502,503,504) and failures<3:
                delay=15*(2**failures)
                failures+=1
                print(f"HTTP {e.code}, retry same cursor in {delay}s",flush=True)
                time.sleep(delay)
                continue
            if e.code==402:s['status']='balance'
            elif e.code==429:
                s['status']='rate'
                wait=e.headers.get('Retry-After') or '60'
                if wait.isdigit() and int(wait)<=120 and failures<1 and time.monotonic()+120<deadline and remaining>0:
                    delay=max(60,int(wait))
                    print(f"HTTP 429: waiting {delay}s before resuming same cursor",flush=True)
                    flush(s)
                    time.sleep(delay)
                    failures+=1
                    s['status']='running'
                    continue
                print("HTTP 429: paused with cursor saved",flush=True)
            else: raise
            break
        finally:
            flush(s)
        failures=0
        if s['status']!='running':break
        time.sleep(7)
