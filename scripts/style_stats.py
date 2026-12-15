#!/usr/bin/env python3
"""
style_stats.py - measure drafting conventions over a corpus of KiCad schematics.
Used to derive (and re-derive) references/style-guide.md.

    style_stats.py <folder|file.kicad_sch> [...] [--json out.json] [--top 15]

Prints, per metric, the most common values: paper, text sizes, label styles, power-net
names, symbols used for passives, visible fields, Reference/Value offsets per rotation,
footprints and values, section-box strokes, title-block fields, ...
Duplicate files (same content) and .history/backup copies are skipped.
"""
import re,sys,json,os,hashlib,glob,collections as C
TOK=re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')
def parse(s):
    st=[[]]
    for m in TOK.finditer(s):
        t=m.group(0)
        if t=='(': st.append([])
        elif t==')': x=st.pop(); st[-1].append(x)
        else: st[-1].append(t[1:-1] if t[0]=='"' else t)
    return st[0][0]
def kids(n,k): return [c for c in n[1:] if isinstance(c,list) and c and c[0]==k]
def kid(n,k):
    r=kids(n,k); return r[0] if r else None
def at(n):
    a=kid(n,'at'); return tuple(float(v) for v in a[1:]) if a else None
def fsize(n):
    e=kid(n,'effects'); f=kid(e,'font') if e else None; s=kid(f,'size') if f else None
    return float(s[1]) if s else None
def hidden(p):
    h=kid(p,'hide')
    if h and len(h)>1: return h[1]=='yes'
    e=kid(p,'effects')
    return bool(e and (kid(e,'hide') and (len(kid(e,'hide'))<2 or kid(e,'hide')[1]=='yes') or 'hide' in e))
S=C.defaultdict(C.Counter); EX=C.defaultdict(list)
args=[a for a in sys.argv[1:] if not a.startswith('--')]
jout=sys.argv[sys.argv.index('--json')+1] if '--json' in sys.argv else None
if jout in args: args.remove(jout)
TOP=int(sys.argv[sys.argv.index('--top')+1]) if '--top' in sys.argv else 15
if str(TOP) in args: args.remove(str(TOP))
if not args: print(__doc__); sys.exit(2)
files=[];seen=set()
for a in args:
    fs=glob.glob(os.path.join(a,'**','*.kicad_sch'),recursive=True) if os.path.isdir(a) else [a]
    for f in sorted(fs):
        if any(k in f for k in ('.history','backup','-bak','_autosave')): continue
        h=hashlib.md5(open(f,'rb').read()).hexdigest()
        if h in seen: continue
        seen.add(h); files.append(f)
def ongrid(v,g): return abs(v/g-round(v/g))<1e-3
for fn in files:
    try: t=parse(open(fn).read())
    except Exception as e: print('ERR',fn,e); continue
    S['version'][kid(t,'version')[1]]+=1
    p=kid(t,'paper'); S['paper'][p[1] if p else '?']+=1
    tb=kid(t,'title_block')
    if tb:
        for c in tb[1:]:
            if isinstance(c,list): S['tb_field'][c[0] if c[0]!='comment' else 'comment'+c[1]]+=1
            if isinstance(c,list) and c[0] in('company','title','rev'): S['tb_'+c[0]][c[1]]+=1
    for k in ['wire','junction','no_connect','bus','bus_entry','label','global_label','hierarchical_label','text','text_box','rectangle','sheet','symbol','netclass_flag','polyline','image','table','circle','arc']:
        S['count'][k]+=len(kids(t,k))
    for k in ['label','global_label','hierarchical_label']:
        for l in kids(t,k):
            S[k+'_size'][fsize(l)]+=1; nm=l[1]
            S[k+'_style']['overbar' if '~{' in nm else 'bus' if '{' in nm or '[' in nm else 'lower' if nm!=nm.upper() else 'UPPER']+=1
            if len(EX[k])<400: EX[k].append(nm)
            a=at(l)
            if a: S['label_grid127'][ongrid(a[0],1.27) and ongrid(a[1],1.27)]+=1
            sh=kid(l,'shape')
            if sh: S[k+'_shape'][sh[1]]+=1
    for x in kids(t,'text'):
        S['text_size'][fsize(x)]+=1
        if len(EX['text'])<600: EX['text'].append((fsize(x),x[1][:160],fn.split('/')[-1]))
        e=kid(x,'effects'); f=kid(e,'font') if e else None
        if f and kid(f,'bold') and kid(f,'bold')[-1]=='yes': S['text_bold'][fsize(x)]+=1
        if f and kid(f,'color'): S['text_color'][' '.join(kid(f,'color')[1:])]+=1
    for x in kids(t,'text_box'):
        S['textbox_size'][fsize(x)]+=1
        if len(EX['text_box'])<200: EX['text_box'].append(x[1][:300])
        st=kid(x,'stroke'); S['textbox_stroke'][str(st[1:3]) if st else None]+=1
    for x in kids(t,'rectangle'):
        st=kid(x,'stroke'); S['rect_stroke'][json.dumps(st[1:]) if st else None]+=1
        fl=kid(x,'fill'); S['rect_fill'][json.dumps(fl[1:]) if fl else None]+=1
    for x in kids(t,'wire'):
        st=kid(x,'stroke'); S['wire_stroke'][json.dumps(st[1:])]+=1
    for x in kids(t,'sheet'):
        for p in kids(x,'property'):
            if p[1] in('Sheetname','Sheet name'): EX['sheetname'].append(p[2])
            if p[1] in('Sheetfile','Sheet file'): EX['sheetfile'].append(p[2])
        for pn in kids(x,'pin'): S['sheetpin_type'][pn[2]]+=1
    for x in kids(t,'symbol'):
        lib=kid(x,'lib_id')[1]; S['lib'][lib]+=1; S['libprefix'][lib.split(':')[0]]+=1
        a=at(x); props={p[1]:p for p in kids(x,'property')}
        ref=props.get('Reference',[0,0,'?'])[2]
        if a: S['sym_rot'][a[2] if len(a)>2 else 0]+=1; S['sym_grid127'][ongrid(a[0],1.27) and ongrid(a[1],1.27)]+=1
        if kid(x,'mirror'): S['mirror'][kid(x,'mirror')[1]]+=1
        if ref.startswith('#'):
            if ref.startswith('#PWR'): S['power_net'][props['Value'][2]]+=1
            elif ref.startswith('#FLG'): S['pwrflag']+=C.Counter({'n':1})
            continue
        dnp=kid(x,'dnp'); S['dnp'][dnp[1] if dnp else None]+=1
        ib=kid(x,'in_bom'); S['in_bom'][ib[1] if ib else None]+=1
        for n,p in props.items():
            S['prop_name'][n]+=1
            if not hidden(p) and n not in('Reference','Value'): S['prop_visible'][n]+=1
            if n in('Reference','Value'): S['prop_size_'+n][fsize(p)]+=1
        pre=re.match(r'[A-Z]+',ref); pre=pre.group(0) if pre else ref
        S['refprefix'][pre]+=1
        fp=props.get('Footprint',[0,0,''])[2]
        if pre in('R','C','L','FB','D'): S['fp_'+pre][fp.split(':')[-1][:30]]+=1
        if pre in('R','C','L'):
            S['val_'+pre][props.get('Value',[0,0,''])[2]]+=1
            S['passive_lib'][lib]+=1
            # ref/value placement relative to body for rotation
            r=a[2] if a and len(a)>2 else 0
            pr=props.get('Reference'); pv=props.get('Value')
            if a and pr and pv:
                ra=at(pr); va=at(pv)
                S['refval_layout_rot%d'%r][(round(ra[0]-a[0],2),round(ra[1]-a[1],2),round(va[0]-a[0],2),round(va[1]-a[1],2))]+=1
        if pre in('U','J','IC'): 
            if len(EX['ic'])<300: EX['ic'].append((ref,props.get('Value',[0,0,''])[2],lib))
out={k:[(str(a),b) for a,b in v.most_common(60)] for k,v in S.items()}
if jout:
    json.dump(out,open(jout,'w'),indent=0); json.dump(EX,open(jout+'.examples.json','w'),indent=0)
print('%d unique sheets' % len(files))
for k,v in out.items():
    tot=sum(b for a,b in v) or 1
    print('%-24s %s' % (k, ' | '.join('%s=%d (%d%%)' % (a,b,100*b//tot) for a,b in v[:TOP])))
