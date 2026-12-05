import json,glob,sys,os
H=os.path.dirname(os.path.abspath(__file__))
segs=json.load(open(f'{H}/i18n/segments.json',encoding='utf-8'))
for lang in sys.argv[1:]:
    d={}
    for f in sorted(glob.glob(f'{H}/i18n/{lang}.*.txt')):
        for ln in open(f,encoding='utf-8').read().split('\n'):
            if not ln.strip(): continue
            n,_,t=ln.partition('|'); d[int(n)]=t
    miss=[i for i in range(len(segs)) if i not in d]
    out={segs[i]:d[i] for i in d if i<len(segs)}
    json.dump(out,open(f'{H}/i18n/{lang}.json','w',encoding='utf-8'),ensure_ascii=False,indent=0)
    print(lang,len(out),'missing idx',miss[:20])
