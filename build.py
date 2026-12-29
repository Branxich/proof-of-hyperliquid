import json, re, datetime
from pathlib import Path
root=Path('public')
state=json.loads((root/'posts.json').read_text())
groups={}
buckets={}
seen=set()
for day,count in sorted(state['counts'].items()):
    rows=json.loads((root/(day+'.json')).read_text())
    assert len(rows)==count
    for p in rows:
        if p['id'] in seen:continue
        seen.add(p['id'])
        uid=str(p['uid'])
        assert re.fullmatch('[a-zA-Z0-9_]{1,20}',uid) and re.fullmatch('[a-zA-Z0-9_]{1,15}',p['user'])
        bucket=sum(map(ord,uid))%128
        a=groups.setdefault(uid,dict(uid=uid,bucket=bucket,posts=0,likes=0,views=None,replies=0,reposts=0,quotes=0,interactions=0))
        a['user']=p['user']
        a['posts']+=1
        for k in ('likes','replies','reposts','quotes'):
            a[k]+=int(p[k])
            a['interactions']+=int(p[k])
        if p['views'] is not None:a['views']=(a['views'] or 0)+int(p['views'])
        buckets.setdefault(bucket,{}).setdefault(uid,[]).append({k:v for k,v in p.items() if k not in ('tags','uid','user')})
def dump(x):return json.dumps(x,separators=(',',':')).replace('<',r'\u003c')
(root/'authors').mkdir(exist_ok=True)
for bucket,group in buckets.items():
    for posts in group.values():
        posts.sort(key=lambda p:(p['views'] if p['views'] is not None else -1,p['likes'],p['at']),reverse=True)
        del posts[10:]
    (root/'authors'/f'{bucket}.json').write_text(dump(group))
assert groups and len(seen)==sum(state['counts'].values())
stamp=datetime.datetime.fromtimestamp(state['at'],datetime.timezone.utc).strftime('%d %b %Y %H:%M')
html=Path('leaderboard.html').read_text().replace('inspect individual posts','see their top 10 posts by impressions').replace('</a></h2>', '</a></h2><p>Top 10 posts by impressions</p>').replace('__DAY__',state['day']).replace('__STATUS__','Archive complete' if state['status']=='complete' else 'Last day partially collected').replace('__TIME__',stamp).replace('__VERSION__',str(state['at'])).replace('__AUTHORS__',dump(list(groups.values())))
(root/'index.html').write_text(html)
print(len(groups),'authors',len(seen),'posts')
