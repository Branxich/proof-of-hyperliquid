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
    for row in rows:
        p=normalize(row)
        if p and datetime.fromtimestamp(p['at'],timezone.utc).date().isoformat()==day: posts[p['id']]=p
    write(path,list(posts.values()))
    s['counts'][day]=len(posts)
    if cursor and cursor==s.get('cursor'): raise ValueError('repeated cursor')
    s['cursor']=cursor or ''
    if not cursor:
        if day=='2026-12-27':s['status']='complete'
        else:s['day']=(date.fromisoformat(day)+timedelta(days=1)).isoformat()
    s['at']=int(time.time())
def flush(s):
    write(STATE,s)
    write(FILE,{k:v for k,v in s.items() if k!='cursor'})
if __name__=='__main__':
    s=json.loads(STATE.read_text())
    if s['status'] in ('complete','limit'):sys.exit()
    if not os.getenv('TWEETAPI_API_KEY'):sys.exit('Missing repository secret TWEETAPI_API_KEY')
    if api('account/usage')['data']['availableUnits']<1:
        s['status']='balance';flush(s);sys.exit()
    s['status']='running'
    for i in range(200):
        if s['used']>=50000:
            s['status']='limit';flush(s);break
        start=int(datetime.fromisoformat(s['day']).replace(tzinfo=timezone.utc).timestamp())
        params=dict(query=f'{QUERY} since_time:{start} until_time:{start+86400}',type='Latest')
        if s['cursor']:params['cursor']=s['cursor']
        s['used']+=1
        try:
            r=api('search',**params)
            step(s,r['data'],r['pagination']['nextCursor'])
        except urllib.error.HTTPError as e:
            if e.code==402:s['status']='balance'
            elif e.code==429:s['status']='rate'
            else: raise
            break
        finally:
            if s['used']>=50000 and s['status']=='running':s['status']='limit'
            flush(s)
            print(s["day"],s["used"],sum(s["counts"].values()),s["status"],flush=True)
        if s['status']!='running':break
        time.sleep(7)
