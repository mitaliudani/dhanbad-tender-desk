"""Use the second verified feed only when direct GeM access fails."""
import json,time,hashlib,subprocess,base64,gzip,re,sys
from pathlib import Path
base='https://dhanbad-tender-desk-udani.plumtrail16384.chatgpt.site/'
def read(path):
 return subprocess.check_output(['curl','-fsS','--max-time','60','--retry','2',base+path])
old=json.loads(Path('index.html').read_text().split('type="application/json">')[1].split('</script>')[0])
data=json.loads(read('saved'))
if data.get('baseline') or not 0<=time.time()-data['at']/1000<86400 or data['at']<old['at']:raise ValueError('No current feed available')
if not data['rows'] or len(data['rows'])<len(old['rows'])*.45:raise ValueError('Verify reduced count')
docs={}
for r in data['rows']:
 id=r['id']
 assert re.fullmatch('[0-9]{6,10}',id) and re.fullmatch('GEM/[0-9]{4}/B/[0-9]+',r['no']) and isinstance(r['qty'],int)
 assert re.search(r'dhanbad|jharia|kusunda|sindri|धनबाद',r['location'],re.I)
 raw=old['docs'].get(id) or base64.b64encode(read('text/'+id)).decode()
 assert r['no'] in gzip.decompress(base64.b64decode(raw)).decode()
 docs[id]=raw
data['docs']=docs
data['mirror']=True
Path(sys.argv[1]).write_text(json.dumps(data))
print('Secondary snapshot checked',data['at'],len(docs))
