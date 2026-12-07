import json, requests
ch=json.load(open('/tmp/api/ch14_1.json'))
rows=[]; s=requests.Session()
s.headers['User-Agent']='Mozilla/5.0 (compatible; mushaf-build)'
for c in ch['Data']:
    u=c['Link']
    try:
        r=s.head(u, timeout=25, allow_redirects=True)
        cl=r.headers.get('content-length'); ct=r.headers.get('content-type')
        code=r.status_code
    except Exception as e:
        code=-1; cl=None; ct=str(e)[:80]
    rows.append({'order':c['Order'],'name':c['Name'].strip(),'id':c['ID'],'verses':c['Verses'],'url':u,
                 'http':code,'content_length':int(cl) if cl else None,'content_type':ct,
                 'nominal_s':round(int(cl)*8/128000,3) if cl else None})
json.dump(rows,open('work/catalogue_reader14.json','w'),ensure_ascii=False,indent=1)
ok=[r for r in rows if r['http']==200 and r['content_length']]
print('rows',len(rows),'with 200+content-length',len(ok))
print('total bytes',sum(r['content_length'] for r in ok),'total nominal s',round(sum(r['nominal_s'] for r in ok),1),'=%.2f h'%(sum(r['nominal_s'] for r in ok)/3600))
print('verses total',sum(r['verses'] for r in rows))
print('first3',[(r['order'],r['name'],r['content_length'],r['nominal_s']) for r in rows[:3]])
print('fatiha',[(r['order'],r['content_length'],r['nominal_s']) for r in rows if r['order']==1])
print('bad',[(r['order'],r['name'],r['http']) for r in rows if not(r['http']==200 and r['content_length'])][:10])
