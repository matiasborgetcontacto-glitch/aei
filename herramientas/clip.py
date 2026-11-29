# Pipeline local de clips (sin Higgsfield). Ver GUIA_CLIPS.md.
# Uso:
#   python3 clip.py words SRC.mp4 OUT.json            -> transcribe (palabras con tiempos)
#   python3 clip.py cut SRC.mp4 SRC.json NAME '[[a,b],...]'   -> NAME.mp4 + NAME.json
#   python3 clip.py compose SRC.mp4 SRC.json NAME '[[a,b,"full:X"],[a,b,"split:XTOP:XBOT"]]'  -> vertical ya armado (usar fx con --vf scale=1080:1920)
#   python3 clip.py fx NAME 'TITULO *ROJO*' OUT.mp4 [--crop W:H:X:Y] [--split TOPCROP BOTCROP] [--ty 1074] [--card img --card-at 4.3] [--nozoom] [--vf FILTRO_PROPIO] [--logo-y EXPR (ej. 960-h/2 para dos cámaras)]
import json, sys, subprocess, os, math
from PIL import Image
H = os.path.dirname(os.path.abspath(__file__))
FPS = 30000/1001

def words(src, out):
    from faster_whisper import WhisperModel
    m = WhisperModel("small", device="cpu", compute_type="int8")
    wav = out + '.wav'
    subprocess.run(['ffmpeg','-v','error','-y','-i',src,'-ac','1','-ar','16000',wav], check=True)
    import numpy as np
    raw = subprocess.run(['ffmpeg','-v','error','-i',wav,'-f','f32le','-ac','1','-ar','16000','-'],capture_output=True).stdout
    seg,_ = m.transcribe(np.frombuffer(raw,np.float32), language='es', word_timestamps=True)
    w = [[x.start, x.end, x.word] for s in seg for x in s.words]
    json.dump(w, open(out,'w')); os.remove(wav); print(out, len(w))

def cut(src, srcjson, name, segs):
    w = json.load(open(srcjson)); out=[]; off=0; parts=[]
    for i,(a,b) in enumerate(segs):
        pp='%s_p%d.mp4'%(name,i)
        subprocess.run(['ffmpeg','-v','error','-y','-ss',str(a),'-to',str(b),'-i',src,'-vf','fps=30','-af','afade=t=in:d=0.03,afade=t=out:st=%.3f:d=0.03'%(b-a-0.03),'-c:v','libx264','-preset','veryfast','-crf','14','-threads','2','-c:a','aac','-b:a','192k','-ar','48000',pp],check=True)
        parts.append(pp)
        out += [[s-a+off,e-a+off,t] for s,e,t in w if a<=s<b]; off += b-a
    open(name+'_l.txt','w').write(''.join("file '%s'\n"%p for p in parts))
    subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',name+'_l.txt','-c','copy',name+'.mp4'],check=True)
    for p in parts: os.remove(p)
    json.dump(out, open(name+'.json','w')); print(name, round(off,2))

def compose(src, srcjson, name, parts):
    # parts: [[a,b,'full:X'] o [a,b,'split:XTOP:XBOT']] -> video vertical 1080x1920 ya armado
    w = json.load(open(srcjson)); out=[]; off=0; pp=[]
    for i,(a,b,m) in enumerate(parts):
        k=m.split(':')
        if k[0]=='vf': vf=m[3:]
        elif k[0]=='full': vf="crop=608:1080:%s:0,scale=1080:1920"%k[1]
        else: vf="split[x][y];[x]crop=820:728:%s:60,scale=1080:960[t];[y]crop=820:728:%s:60,scale=1080:960[u];[t][u]vstack,drawbox=x=0:y=956:w=1080:h=8:color=white:t=fill"%(k[1],k[2])
        f='%s_q%d.mp4'%(name,i)
        subprocess.run(['ffmpeg','-v','error','-y','-ss',str(a),'-to',str(b),'-i',src,'-filter_complex','[0:v]fps=30,'+vf+',setsar=1[v]','-map','[v]','-map','0:a','-af','afade=t=in:d=0.03,afade=t=out:st=%.3f:d=0.03'%(b-a-0.03),'-c:v','libx264','-preset','veryfast','-crf','14','-threads','2','-c:a','aac','-b:a','192k','-ar','48000',f],check=True)
        pp.append(f); out += [[s-a+off,e-a+off,t] for s,e,t in w if a<=s<b]; off += b-a
    open(name+'_l.txt','w').write(''.join("file '%s'\n"%p for p in pp))
    subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',name+'_l.txt','-c','copy',name+'.mp4'],check=True)
    for p in pp: os.remove(p)
    json.dump(out, open(name+'.json','w')); print(name, round(off,2))

def fx(name, title, outp, opts):
    D = float(subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',name+'.mp4'],capture_output=True,text=True).stdout)-0.05
    w = json.load(open(name+'.json')) if os.path.exists(name+'.json') else []
    ty = int(opts.get('ty',1074))
    # titulo
    tpng = name+'_title.png'
    subprocess.run(['python3',os.path.join(H,'titulo_gancho.py'),title,tpng],check=True)
    T = Image.open(tpng).convert('RGBA'); W,Hh = T.size
    d = name+'_tf'; os.makedirs(d, exist_ok=True)
    TOUT=3.8; n=int((TOUT+0.5)*FPS)+1
    for i in range(n):
        t=i/FPS; f=Image.new('RGBA',(W,Hh),(0,0,0,0))
        if t<0.25:
            p=t/0.25; s=0.85+0.15*(1-(1-p)**3)
            im=T.resize((int(W*s),int(Hh*s)),Image.LANCZOS)
            im.putalpha(im.getchannel('A').point(lambda v:int(v*p)))
            f.alpha_composite(im,((W-im.size[0])//2,(Hh-im.size[1])//2))
        elif t<TOUT: f=T
        else:
            p=min((t-TOUT)/0.5,1); A=60*p
            for y in range(Hh):
                dx=int(A*math.sin(y/6.0+t*40)*(1 if (y//8)%2 else -1))
                row=T.crop((0,y,W,y+1)); r=row.copy(); r.putalpha(row.getchannel('A').point(lambda v:int(v*(1-p))))
                if dx>=0:
                    if dx<W: f.alpha_composite(r,(dx,y))
                else: f.alpha_composite(r.crop((-dx,0,W,1)),(0,y))
        f.save('%s/%04d.png'%(d,i))
    # zoom
    if 'zoom' not in opts or 'split' in opts or 'vf' in opts:  # sin zoom salvo --zoom
        ex='1'
    else:
        pts=[0.6]; last=0.6
        for s,e,t in w:
            t=t.strip()
            if t and t[-1] in '.,?!' and e-last>=3.5 and D-e>2.0: last=e; pts.append(round(e,2))
        lv=[1.12 if i%2==0 else 1.24 for i in range(len(pts))]
        sm=lambda x:"(%s)*(%s)*(3-2*(%s))"%(x,x,x)
        ex="(1+0.12*%s)"%sm("min(it/0.6,1)")
        for i in range(1,len(pts)):
            x="min((it-%.2f)/0.35,1)"%pts[i]
            ex="if(lt(it,%.2f),%s,%s)"%(pts[i],ex,"(%.3f+(%.3f)*%s)"%(lv[i-1],lv[i]-lv[i-1],sm(x)))
        ex="(%s)*(1+0.03*it/%.1f)"%(ex,D)
    if 'vf' in opts:
        base="[0:v]%s,setsar=1,fps=30000/1001[b]"%opts['vf']
    elif 'split' in opts:
        top,bot = opts['split']
        base="[0:v]split[sa][sb];[sa]crop=%s,scale=1080:1300[st];[sb]crop=%s,scale=1080:620[su];[st][su]vstack,drawbox=x=0:y=1296:w=1080:h=8:color=white:t=fill,setsar=1,fps=30000/1001[b]"%(top,bot)
    else:
        cw,ch,cx,cy=[int(float(v)) for v in opts.get('crop','608:1080:656:0').split(':')]
        if abs(cw/ch-0.5625)>0.005:  # nunca estirar: forzar 9:16 centrado
            nw=int(round(ch*0.5625/2))*2; cx+= (cw-nw)//2; cw=nw
        opts['crop']='%d:%d:%d:%d'%(cw,ch,cx,cy)
        base="[0:v]crop=%s,scale=1080:1920:flags=lanczos,setsar=1,zoompan=z='%s':x='iw/2-(iw/zoom/2)':y='ih*0.30-(ih/zoom*0.30)':d=1:s=1080x1920:fps=30000/1001[b]"%(opts.get('crop','608:1080:656:0'),ex)
    fc=base+";[b][1:v]overlay=0:%d:eof_action=pass[b1]"%ty
    inp=['-i',name+'.mp4','-framerate','30000/1001','-i',d+'/%04d.png']
    last='b1'; k=2
    if 'card' in opts:
        at=float(opts.get('card-at',4.3))
        inp+=['-loop','1','-i',opts['card']]
        fc+=";[%d:v]format=rgba,fade=in:st=%.2f:d=0.2:alpha=1[c];[b1][c]overlay=(W-w)/2:1185:shortest=1:enable='gte(t,%.2f)'[b2]"%(k,at,at); last='b2'; k+=1
    inp+=['-loop','1','-i',os.path.join(H,'kick_logo.png'),'-i',os.path.join(H,'click.mp3')]
    fc+=";[%s][%d:v]overlay=(W-w)/2:%s:shortest=1,format=yuv420p[v];[0:a]afade=t=out:st=%.2f:d=0.25[a0];[%d:a]volume=0.9[ck];[a0][ck]amix=inputs=2:duration=first:normalize=0[au]"%(last,k,opts.get("logo-y","35"),D-0.25,k+1)
    subprocess.run(['ffmpeg','-nostdin','-v','error','-y']+inp+['-filter_complex',fc,'-map','[v]','-map','[au]','-t','%.2f'%D,'-c:v','libx264','-preset','medium','-crf','18','-threads','2','-c:a','aac','-b:a','192k','-movflags','+faststart',outp],check=True)
    print('ok',outp)

if __name__=='__main__':
    c=sys.argv[1]
    if c=='words': words(sys.argv[2],sys.argv[3])
    elif c=='compose': compose(sys.argv[2],sys.argv[3],sys.argv[4],json.loads(sys.argv[5]))
    elif c=='cut': cut(sys.argv[2],sys.argv[3],sys.argv[4],json.loads(sys.argv[5]))
    elif c=='fx':
        a=sys.argv[5:]; o={}; i=0
        while i<len(a):
            k=a[i][2:]
            if k in ('nozoom','zoom'): o[k]=1; i+=1
            elif k=='split': o[k]=(a[i+1],a[i+2]); i+=3
            else: o[k]=a[i+1]; i+=2
        fx(sys.argv[2],sys.argv[3],sys.argv[4],o)
