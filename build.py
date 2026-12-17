from pathlib import Path
import re,sys,base64,gzip,json,datetime
def read(p):return json.loads(Path(p).read_text())
current=read(sys.argv[1])
if len(sys.argv)>2:
 old=read('snapshot.json')
 old['docs']=read(sys.argv[2])
else:
 old=json.loads(Path('index.html').read_text().split('type="application/json">')[1].split('</script>')[0])
if len(current['rows'])<len(old['rows'])*0.45:raise ValueError('Unexpected decrease')
rows={r['id']:r for r in current['rows']}
closed={}
for r in old['history']+old['rows']:
 id=r['id']
 if id in rows:
  if rows[id]['corr']=='Check pending':
   rows[id].update(corr=r['corr'],links=r['links'],pending=True)
  continue
 end=datetime.datetime.fromisoformat(r['due']+'+05:30').timestamp()*1000
 if 0<=current['at']-end<=90*86400000:closed[id]=r
docs={}
for id,r in {**rows,**closed}.items():
 assert re.fullmatch('[0-9]+',id)
 r['corr']=re.split(r'&times;|\$\(|function\s*\(|csrf_',r['corr'],flags=re.I)[0].strip()
 r['location']=', '.join(dict.fromkeys(re.findall(r'\b(?:Dhanbad|Kusunda|Jharia|Sindri|Maithon|Dhansar|Bastacolla|Bokaro|828\d{3}|826\d{3})\b',r['location'],re.I))) or 'Dhanbad'
 r['links']=[x for x in r['links'] if re.fullmatch('/bidding/bid/showcorrigendumpdf/[0-9/]+',x)]
 src=current['docs'].get(id) or old['docs'][id]
 t=gzip.decompress(base64.b64decode(src)).decode()
 assert r['no'] in t
 t=re.sub(r'\S+@\S+|\b\d{10,}\b','[see original PDF]',t)
 docs[id]=base64.b64encode(gzip.compress(t.encode(),mtime=0)).decode()
current.update(history=list(closed.values()),docs=docs,pending=sum(bool(r.get('pending') or r['corr']=='Check pending') for r in rows.values()))
serialized=json.dumps(current,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
assert 'csrf_' not in serialized
Path('index.html').write_text(Path('template.html').read_text().replace('__DESK_FEED__',serialized))
print('Generated',len(rows),len(closed))
