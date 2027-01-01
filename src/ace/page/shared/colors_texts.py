#!/usr/bin/env python3
"""ACE public asks patch (Dec 30 2026). Python standard library only.
  python3 apply.py FOLDER [FOLDER ...]      FOLDER = example-r12/man, example-r12/woman
  python3 apply.py --rollback FOLDER [...]  puts every file back from its .PRIOR-asks1230 copy
Does, per person folder (idempotent, safe to run again):
  1. person/*.json: adds "color" to each part (artery red, vein blue, ... one table, parts of one suit told apart)
  2. person/parts.tsv: new file, one row per part with its text (plain words, source, link), read by tapwin.js
  3. tapwin.js: copied in (the page's own file with one change, see MERGE.md)
  4. app.bundle.js(+.gz): one number, the paper-mode lightness cap of joints (.28 -> .85); index.html: the size of the .gz
Nothing is deleted. A changed file first keeps a .PRIOR-asks1230 copy."""
import sys,os,json,re,gzip,shutil,colorsys,zlib,csv
HERE=os.path.dirname(os.path.abspath(__file__)); TAG='.PRIOR-asks1230'
K=json.load(open(os.path.join(HERE,'data','kinds.json'),encoding='utf8')); KINDS,PAL=K['kinds'],K['palette']
TEXTS=json.load(open(os.path.join(HERE,'data','texts.json'),encoding='utf8'))
# ids are not the same part in the man and the woman: these go by the folder's name
BY=json.load(open(os.path.join(HERE,'data','texts-by-person.json'),encoding='utf8'))
FILES=['parts','muscles','organs','vessels','nerves','joints']
# hue shift (degrees) and lightness factor per group: parts inside one suit tell apart
GROUP={'muscle-head':(-16,1.0),'muscle-neck':(-9,1.12),'muscle-chest':(0,0.94),'muscle-abdomen':(7,1.14),'muscle-back':(-4,0.86),'muscle-arm':(12,1.04),
 'muscle-forearm':(19,1.16),'muscle-hip':(4,0.9),'muscle-thigh':(-11,1.08),'muscle-leg':(14,0.96),'muscle-floor':(24,1.1)}
def h(s): return zlib.crc32(s.encode())&0xffff
def tweak(hexc,dh,lf,seed,spread):
    c=hexc.lstrip('#'); r,g,b=[int(c[i:i+2],16)/255 for i in (0,2,4)]
    H,L,S=colorsys.rgb_to_hls(r,g,b); n=h(seed)
    H=(H+(dh+((n%9)-4)*spread)/360)%1; L=min(.93,max(.22,L*lf*(1+(((n>>4)%11)-5)*0.014*spread)))
    r,g,b=colorsys.hls_to_rgb(H,L,S); return '#%02x%02x%02x'%(round(r*255),round(g*255),round(b*255))
def kind_of(system,label,key1,key2):
    for k in (key1,key2):
        if k in KINDS: return KINDS[k]
    l=(label or '').lower()
    if system=='vessel':
        if re.search(r'\b(vein|veins|vena|venae|sinus|venous|plexus)\b',l): return 'vein'
        if re.search(r'lymph|duct|trunk',l): return 'lymph-node'
        return 'artery'
    return {'bone':'bone','muscle':'muscle-leg' if False else 'muscle-chest','nerve':'nerve','joint':'ligament','organ':'airway'}.get(system)
def pale(hexc):
    c=hexc.lstrip('#'); r,g,b=[int(c[i:i+2],16)/255 for i in (0,2,4)]
    H,L,S=colorsys.rgb_to_hls(r,g,b); L=max(L,0.80); S=min(S,0.55)
    r,g,b=colorsys.hls_to_rgb(H,L,S); return '#%02x%02x%02x'%(round(r*255),round(g*255),round(b*255))
def color_for(system,state,label,name,kind):
    if state=='scan' or kind is None or kind.startswith('brain') or kind in('cord','eye-ear'): return None   # his own traced parts and the brain keep the page's own look
    base=PAL.get(kind)
    if not base: return None
    dh,lf=GROUP.get(kind,(0,1.0))
    if system=='joint': base=pale(base)
    spread={'bone':1.0,'tooth':0.5,'artery':0.9,'vein':0.9,'nerve':1.0,'ligament':0.9,'tendon':0.9,'lymph-node':0.7}.get(kind,0.8 if kind.startswith('muscle') else 0.6)
    return tweak(base,dh,lf,name or label,spread)
def keep(p):
    if os.path.exists(p+TAG): return
    shutil.copy2(p,p+TAG)
def rollback(folder):
    for root,_,fs in os.walk(folder):
        for f in fs:
            if f.endswith(TAG):
                src=os.path.join(root,f); dst=src[:-len(TAG)]; shutil.copy2(src,dst); print('back',dst)
    t=os.path.join(folder,'person','parts.tsv')
    if os.path.exists(t) and not os.path.exists(t+TAG): os.remove(t); print('removed',t)
def one(folder,system_filter=None):
    P=os.path.join(folder,'person'); rows=[]; changed=0
    for f in FILES:
        p=os.path.join(P,f+'.json')
        if not os.path.exists(p): continue
        keep(p); d=json.load(open(p,encoding='utf8'))
        for x in d:
            m=x.get('meta',x); i=m['id']; nm=m.get('name') or ''
            tid='mine-%s'%i if f=='parts' else 'mine-%s-%s'%(i,nm)
            sysm=m.get('system') or x.get('system'); st=m.get('state') or x.get('state'); lab=m.get('label') or x.get('label') or nm
            kd=kind_of(sysm,lab,'mine-%s'%i,'mine-%s-%s'%(i,nm))
            c=color_for(sysm,st,lab,nm,kd)
            if c: x['color']=c; changed+=1
            elif 'color' in x and x['color']: pass
            t=BY.get(os.path.basename(os.path.normpath(folder)),{}).get(str(i)) or TEXTS.get(str(i)); rows.append((tid,nm,t,lab))
        json.dump(d,open(p,'w',encoding='utf8'),ensure_ascii=False,separators=(',',':'))
        gz=p+'.gz'
        if os.path.exists(gz):
            keep(gz); open(gz,'wb').write(gzip.compress(open(p,'rb').read(),9))
    with open(os.path.join(P,'parts.tsv'),'w',encoding='utf8',newline='') as o:
        o.write('id\tname\tdescription\tdescription_title\tdescription_url\ttappable\n')
        for tid,nm,t,lab in rows:
            tap='no' if re.search(r'not sure|unsure|unknown|unnamed',lab or '',re.I) else 'yes'
            if t:
                txt=re.sub(r'\bstandard\b','usual',t['text'].replace('\t',' ').replace('\n',' '),flags=re.I)   # readers never see the word standard
                if t.get('kind')=='general': txt='Related structure, '+t['title']+': '+txt
                o.write('\t'.join([tid,nm,txt,t['title'],t['url'],tap])+'\n')
            else: o.write('\t'.join([tid,nm,'','','',tap])+'\n')
    for f in ('tapwin.js',):
        dst=os.path.join(folder,f)
        if os.path.exists(dst): keep(dst)
        shutil.copy2(os.path.join(HERE,'files',f),dst)
    bp=os.path.join(folder,'app.bundle.js'); b=open(bp,encoding='utf8',newline='').read()
    if 'joint:.28,' in b:      # row 339: in paper mode the page caps a joint's lightness at .28 (dark gray); .85 keeps it pale
        keep(bp); b=b.replace('joint:.28,','joint:.85,',1); open(bp,'w',encoding='utf8',newline='').write(b)
        gz=bp+'.gz'; keep(gz); open(gz,'wb').write(gzip.compress(b.encode('utf8'),9)); print('bundle: joint paper cap .28 -> .85')
    ix=os.path.join(folder,'index.html'); s=open(ix,encoding='utf8',newline='').read()
    if os.path.exists(bp+'.gz'):
        n=os.path.getsize(bp+'.gz'); s2=re.sub(r'(window\.__files=\{"app\.bundle\.js\.gz":)\d+',r'\g<1>%d'%n,s)
        if s2!=s: keep(ix); open(ix,'w',encoding='utf8',newline='').write(s2)
    s=open(ix,encoding='utf8',newline='').read()
    print(folder,'colored',changed,'rows',len(rows),'with text',sum(1 for r in rows if r[2]))
if __name__=='__main__':
    a=sys.argv[1:]
    if a and a[0]=='--rollback': [rollback(x) for x in a[1:]]
    else: [one(x) for x in a]
