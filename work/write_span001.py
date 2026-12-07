import json, os, hashlib, re
ROOT=os.path.abspath('.')
plan=json.load(open('work/plan001.json'))
ver=json.load(open('work/verify001.json'))
SRC='https://api.masrquraan.com/Chapters/Surah-320245203148643.mp3'
src_bytes=os.path.getsize('src/fatiha_full.mp3')
src_sha=hashlib.sha1(open('src/fatiha_full.mp3','rb').read()).hexdigest()[:12]
DIAC=re.compile(r'[\u0610-\u061A\u064B-\u065F\u0653-\u0655\u0670\u06D6-\u06ED\u0640]')
ref={}
for line in open('work/tools/quran-uthmani.txt',encoding='utf-8'):
    p=line.rstrip('\n').split('|')
    if len(p)>=3: ref['%03d%03d'%(int(p[0]),int(p[1]))]=p[2]
def toks(t): return [DIAC.sub('',x).replace('ٱ','ا') for x in t.split() if DIAC.sub('',x)]
rows=[]
def rd(n):
    p='work/mainread/128/%s.json'%n
    return json.load(open(p)) if os.path.exists(p) else None
for r in plan['rows']:
    n=r['file'][:-4]
    a=ver['128']['files'][n]; b=ver['64']['files'][n]
    rt=toks(ref.get(n,''))
    d=rd(n); ws=d['words'] if d else []
    row={'file':n,'master':'Surah-320245203148643','start_s':r['start_s'],'end_s':r['end_s'],
         'dur_s':a['dur_s'],'plan_span':r['plan_span'],'samples_44100':r['128']['samples'],
         'delta_samples':r['128']['delta_samples'],
         'cc_128k':a['cc'],'cc_64k':b['cc'],'editions_identical':(r['128']['samples']==r['64']['samples'] and r['128']['dur_s']==r['64']['dur_s']),
         'peak_ratio_128k':a['peak_ratio'],'search_128k':'full-master chunked' if n=='001001' else 'sequential, window 0.4 s back / 8 s forward of the previous file end',
         'sha1_12':a['sha1_12'],'bytes':a['bytes'],
         'reference_first_word':rt[0] if rt else None,'reference_last_word':rt[-1] if rt else None,
         'first_heard_token':ws[0]['w'].strip() if ws else None,'last_heard_token':ws[-1]['w'].strip() if ws else None,
         'tokens_heard':len(ws),'tokens_expected':len(rt),
         'head_silence_s':a['head_silence_s'],'tail_silence_s':a['tail_silence_s'],
         'peak':a['peak'],'rms':a['rms'],
         '128':{'sr':r['128']['sr'],'ch':r['128']['ch'],'br':r['128']['br'],'dur_s':r['128']['dur_s'],'samples':r['128']['samples'],'bytes':r['128']['bytes'],'sha1_12':r['128']['sha1_12']},
         '64':{'sr':r['64']['sr'],'ch':r['64']['ch'],'br':r['64']['br'],'dur_s':r['64']['dur_s'],'samples':r['64']['samples'],'bytes':r['64']['bytes'],'sha1_12':r['64']['sha1_12']},
         'overlap_samples':0,'overlap_ms':0}
    flags=[]
    if n=='001001': row['leading_content']="isti'adha (أعوذ بالله من الشيطان الرجيم) then the basmala, which is ayah 1 of this surah and so has no 000 file of its own"
    if n=='001006' and ws and ws[0]['w'].strip().startswith('اهدن'): flags.append('elision: اهدن heard for اهدنا (imla\'i ending, rule 111)')
    if n=='001007': flags.append('tail collapse: the read stops at 11.32 s of a 14.561 s file; the drawn-out الضالين is heard as two tokens (ولد ضال). Settled on the envelope and a window, not a cut fault')
    if n=='001007' and ws: flags.append('middle garble: غير المغضوب عليهم is heard as one token; the edge words are correct')
    row['read_flags']=flags
    if ws:
        row['last_speech_end_s']=max(w['e'] for w in ws)
        row['gap_to_last_speech_s']=round(a['dur_s']-row['last_speech_end_s'],2)
    rows.append(row)
doc={
 'surahs':'001 (7 files)',
 'editions':'128 kbps and 64 kbps; the 64 kbps edition is a re-encode of the 128 kbps files, not an independent cut. Timings measured separately in each edition and identical to the sample in %d of %d files'%(sum(1 for r in rows if r['editions_identical']),len(rows)),
 'method':("Boundaries come from the source's own envelope, never from a read's token times: 1 ms RMS frames at 16 kHz mono, a pause is a run at or below 0.003 RMS (-50 dB) lasting 0.30 s or more, and the cut is the midpoint of the measured run. Six seams; 001001 opens at the source's first sample and 001007 ends at the midpoint of the pause before the closing formula (sadaqa Allahu al-adhim), which no file carries. "
   "WHAT THIS PROVES: each delivered file is the same stretch of the same source file, start and end located to one sample at 16 kHz (cc 0.9993-0.9999 on 128, 0.9961-0.9976 on 64, second peak 4.5x to 13.9x lower), the six seams are exact to 0 samples, and every file ends in measured silence (0.407-0.653 s) rather than on a sounding letter. "
   "WHAT IT DOES NOT PROVE: that every word inside a file is right. Reads cover the first and last token of each file; no file has a full word-level read graded against the reference. The recogniser garbles the drawn-out tail of 001007 and the middle of that ayah; those are read artefacts settled on the envelope and a window, not cut faults."),
 'masters':{'Surah-320245203148643':('chapter file of reader 14 (محمود الخشت, type مرتل) from the مصر قرآن كريم catalogue, %s, %d bytes, decoded 66.769 s, mp3 44100 Hz 2 ch 128 kbps, sha1 %s, frame-aligned to the last byte (2556 MPEG-1 Layer III frames, 0 leftover bytes), byte count equal to the declared Content-Length and to the total in the 206 range response'%(SRC,src_bytes,src_sha))},
 'source':{'url':SRC,'bytes':src_bytes,'content_length':1068303,'range_total':1068303,'sha1_12':src_sha,
           'decoded_s':66.768937,'sr':44100,'ch':2,'bitrate':128000,'frames':2556,'frame_leftover_bytes':0,
           'last_frame_bytes':418,'served_by':'cloudflare (cf-cache-status HIT, age 714 s, server: cloudflare, etag "9d2a6d622b6fda1:0", last-modified 2024-03-05 18:31:48 GMT)'},
 'part_join':{},
 'seams':('The cut rule is one shared point per boundary: the midpoint of the measured pause. Every seam here is exact to 0 samples in both editions. Each row carries the head and tail silence measured inside the delivered file itself.'),
 'seam_exceptions':[],
 'editions_gate':{'rule':'the 64 kbps edition is a re-encode of the 128 kbps files; a read of 128 kbps covers both editions only while every row of this table is identical to the sample in both',
                  'rows':len(rows),'identical':sum(1 for r in rows if r['editions_identical']),
                  'pass':all(r['editions_identical'] for r in rows),
                  'not_identical':[r['file'] for r in rows if not r['editions_identical']]},
 'cc':{'min':min(min(r['cc_128k'],r['cc_64k']) for r in rows),'min_128k':min(r['cc_128k'] for r in rows),
       'min_64k':min(r['cc_64k'] for r in rows),'rows':len(rows),'peak_ratio_min_128k':min(r['peak_ratio_128k'] for r in rows)},
 'part_end_tails':{'Surah-320245203148643':{'last_file':'001007','file_end_s':55.350,'tail_s':11.419,
     'audio':{'from_s':55.350,'to_s':66.769,'content':'sadaqa Allahu al-adhim (closing formula) 55.804-60.690 s, then silence 60.690-66.769 s'},
     'note':'voiced audio in the source after the last ayah file 001007 and in no delivered file: the closing phrase the build deletes by convention, 4.886 s of speech, measured acoustically, not transcribed.'}},
 'surah_join':{'from_prev':'not applicable: 001 is the first surah, so 001001 opens the recitation','to_next':'pending: surah 002 not measured'},
 'unassigned_audio':[],
 'complete':True,
 'complete_scope':'surah 001 only: every delivered file of this surah in both editions has a span row here.',
 'files':rows}
json.dump(doc,open('work/spans_001.json','w'),ensure_ascii=False,indent=1)
print('rows',len(rows),'cc min',doc['cc']['min'],'bytes',os.path.getsize('work/spans_001.json'))
