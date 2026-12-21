import re,json,subprocess,time,concurrent.futures,os,base64,gzip,tempfile,sys
from pathlib import Path
base='https://bidplus.gem.gov.in/'
def fetch(path,*options):
 return subprocess.check_output(['curl','-fsSL','--max-time','35','--retry','2','--retry-delay','2',*options,base+path])
def collect_pages(page):
 """Reject changing or incomplete search snapshots before retrieving documents."""
 first=page(1)
 total=first.get('numFound') if isinstance(first,dict) else None
 if type(total) is not int or not 1<=total<=2000:raise ValueError('unexpected count')
 ids=set(); rows=[]
 def validate(n,a):
  if not isinstance(a,dict) or type(a.get('numFound')) is not int or a['numFound']!=total:raise ValueError('result count changed during pagination')
  start=10*(n-1)
  if type(a.get('start')) is not int or a['start']!=start:raise ValueError('page offset mismatch')
  docs=a.get('docs')
  if not isinstance(docs,list) or len(docs)!=min(10,total-start):raise ValueError('page length mismatch')
  for r in docs:
   i=r.get('id') if isinstance(r,dict) else None
   if not isinstance(i,str) or not re.fullmatch('[0-9]{6,10}',i) or i in ids:raise ValueError('invalid or repeated bid document id')
   ids.add(i); rows.append(r)
 validate(1,first)
 with concurrent.futures.ThreadPoolExecutor(3) as pool:
  for n,a in enumerate(pool.map(page,range(2,(total+9)//10+1)),2):validate(n,a)
 if len(rows)!=total:raise ValueError('incomplete pagination')
 return total,rows

def self_test():
 import unittest
 def fixture(total=21):
  return {n:{'numFound':total,'start':10*(n-1),'docs':[{'id':str(100000+i)} for i in range(10*(n-1),min(total,10*n))]} for n in range(1,(total+9)//10+1)}
 class PaginationTests(unittest.TestCase):
  def test_complete(self):
   for size in (1,10,11,21):
    with self.subTest(size=size):
     total,rows=collect_pages(fixture(size).__getitem__)
     self.assertEqual(total,size)
     self.assertEqual([r['id'] for r in rows],[str(100000+i) for i in range(size)])
  def rejected(self,change):
   f=fixture(); change(f)
   with self.assertRaises(ValueError):collect_pages(f.__getitem__)
  def test_count_changes(self):self.rejected(lambda f:f[2].update(numFound=22))
  def test_bad_count(self):self.rejected(lambda f:f[1].update(numFound=True))
  def test_wrong_offset(self):self.rejected(lambda f:f[2].update(start=11))
  def test_wrong_page_length(self):self.rejected(lambda f:f[2]['docs'].pop())
  def test_overfull_last_page(self):self.rejected(lambda f:f[3]['docs'].append({'id':'999999'}))
  def test_duplicate(self):self.rejected(lambda f:f[2]['docs'][0].update(id='100000'))
  def test_invalid_id(self):self.rejected(lambda f:f[2]['docs'][0].update(id='../bad'))
  def test_missing_id(self):self.rejected(lambda f:f[2]['docs'][0].pop('id'))
  def test_non_list(self):self.rejected(lambda f:f[2].update(docs={}))
 result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(PaginationTests))
 return 0 if result.wasSuccessful() else 1

def run():
 html=fetch('all-bids','-c','cookies').decode()
 token=re.search("'csrf_bd_gem_nk':\\s*'([^']+)'",html)[1]
 def post(path,*args):
  return fetch(path,'-b','cookies','-d','csrf_bd_gem_nk='+token,*args)
 def page(n):
  payload=dict(page=n,param=dict(searchBid='Dhanbad',searchType='fullText'),filter=dict(bidStatusType='ongoing_bids',byType='all',highBidValue='',byEndDate={'from':'','to':''},sort='Bid-Start-Date-Latest'))
  a=json.loads(post('all-bids-data','--data-urlencode','payload='+json.dumps(payload,separators=(',',':'))))['response']['response']
  return a
 total,allrows=collect_pages(page)
 bids={r['id']:r for r in allrows if r['b_type']==[0] and r['b_bid_type']==[1]}
 print(total,len(bids),flush=True)
 def read(i):
  if not re.fullmatch('[0-9]{6,10}',i):raise ValueError('bad id')
  try:
   c=post('bidding/bid/viewCorrigendum/'+i).decode()
   Path('corr'+i).write_text(c)
  except Exception:pass
  try:
   if not Path(i+'.txt').exists():
    pdf=fetch('showbidDocument/'+i)
    if not pdf.startswith(b'%PDF'):raise ValueError()
    text=subprocess.check_output(['pdftotext','-layout','-','-'],input=pdf,timeout=30,stderr=subprocess.DEVNULL)
    Path(i+'.txt').write_bytes(text)
  except Exception:pass
 with concurrent.futures.ThreadPoolExecutor(4) as pool:list(pool.map(read,bids))
 return bids
def main():
 bids=run()
 missing=0
 rows=[];docs={}
 for i,r in bids.items():
  if not Path(i+'.txt').exists():
   missing+=1
   continue
  s=Path(i+'.txt').read_text()
  if r['b_bid_number'][0] not in s:
   missing+=1
   continue
  def val(p):
   m=re.search(p,s,re.I)
   return m[1].strip() if m else ''
  places=[re.sub(r'\s+',' ',z[:720].split('Buyer Added')[0]) for z in re.split(r'/Address\b',s,flags=re.I)[1:]]
  loc=next((z for z in places if re.search(r'\b(dhanbad|kusunda|sindri|jharia|धनबाद)\b',z,re.I)),None)
  if not loc:continue
  c=open('corr'+i).read() if os.path.exists('corr'+i) else ''
  corr=' '.join(re.sub('<[^>]*>',' ',c.replace('&nbsp;',' ')).split()) if 'Corrigendum Details' in c else 'None listed' if c.strip()=='0' else 'Check pending'
  rows.append(dict(id=i,no=r['b_bid_number'][0],item=', '.join(r['b_category_name']),qty=r['b_total_quantity'][0],buyer=val(r'Organisation Name[ \t]+(.+)'),office=val(r'Office Name[ \t]+(.+)'),start=r['final_start_date_sort'][0][:19],due=r['final_end_date_sort'][0][:19],emd=val(r'EMD Amount\s+([\d,.]+)') or val(r'EMD Detail[\s\S]{0,145}?Required\s+(No|Yes)'),value=val(r'Estimated Bid Value\s+([\d,.]+)'),pbg=val(r'ePBG Percentage.*?\s+([\d.]+)') or val(r'ePBG Detail[\s\S]{0,130}?Required\s+(No|Yes)'),experience=val(r'Years of Past Experience Required.*?\s+(\d+ Year)'),turnover=val(r'Minimum Average Annual\s+([\d,.]+\s+(?:Lakh|Crore))'),location=loc,corr=corr,links=re.findall('href="(/bidding/bid/showcorrigendumpdf/[0-9/]+)"',c)))
  docs[i]=base64.b64encode(gzip.compress(re.sub('[ \\t]+',' ',s).encode())).decode()
 if not rows or missing>len(bids)*0.1:raise ValueError('too many unreadable documents')
 print('Verified',len(rows),'unreadable',missing,flush=True)
 Path('feed.json').write_text(json.dumps(dict(rows=rows,docs=docs,missing=missing,goods=len(bids),at=int(time.time()*1000)),ensure_ascii=False,separators=(',',':')))

if __name__=='__main__':
 if sys.argv[1:]==['--self-test']:sys.exit(self_test())
 main()
