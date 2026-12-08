# Seguimiento de caras para clips de dos personas en la misma cámara.
# Uso: python3 seguir.py CLIP.mp4 [--tw 600] [--bw 640]  -> imprime el filtro --vf (izquierda arriba, derecha abajo)
#   python3 seguir.py CLIP.mp4 --one 1   -> una sola persona: recorte vertical 608x1080 que la sigue (para --vf)
# El recorte sigue suave la cara de cada uno (muestra cada 1 s, suaviza, interpola lineal).
import sys, subprocess, json, numpy as np
from insightface.app import FaceAnalysis
src=sys.argv[1]; a=sys.argv[2:]; o={a[i][2:]:a[i+1] for i in range(0,len(a),2)}
tw=int(o.get('tw',600)); bw=int(o.get('bw',640)); th=int(round(tw*960/1080/2))*2; bh=int(round(bw*960/1080/2))*2
d=float(json.loads(subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','json',src],capture_output=True,text=True).stdout)['format']['duration'])
app=FaceAnalysis(name='buffalo_l',allowed_modules=['detection']); app.prepare(ctx_id=-1,det_size=(640,640))
T=list(np.arange(0,d,1.0)); L=[];R=[]
for t in T:
    raw=subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',src,'-frames:v','1','-f','rawvideo','-pix_fmt','bgr24','-'],capture_output=True).stdout
    l=r=None
    if len(raw)!=1080*1920*3: L.append(None); R.append(None); continue
    im=np.frombuffer(raw,np.uint8).reshape(1080,1920,3)
    for f in app.get(im):
        x0,y0,x1,y1=f.bbox; c=((x0+x1)/2,(y0+y1)/2,x1-x0)
        if c[2]<80: continue  # caras chicas = cuadros/pósters de fondo
        if 'one' in o: l=c if l is None or c[2]>l[2] else l
        elif c[0]<900: l=c if l is None or c[2]>l[2] else l
        else: r=c if r is None or c[2]>r[2] else r
    L.append(l and l[:2]); R.append(r and r[:2])
def fill(v):
    v=list(v); last=next((p for p in v if p),(480,520))
    for i,p in enumerate(v):
        if p: last=p
        else: v[i]=last
    return np.array(v,float)
def smooth(a,k=3):
    p=np.pad(a,((k,k),(0,0)),mode='edge'); return np.array([p[i:i+2*k+1].mean(0) for i in range(len(a))])
def expr(ts,vs):
    e='%d'%vs[-1]
    for i in range(len(ts)-2,-1,-1):
        e="if(lt(t,%.2f),%d+(%d)*(t-%.2f)/%.2f,%s)"%(ts[i+1],vs[i],vs[i+1]-vs[i],ts[i],ts[i+1]-ts[i],e)
    return e
Ls=smooth(fill(L))
if 'one' in o:
    xs=[int(min(max(x-304,0),1920-608)) for x in Ls[:,0]]
    print("crop=608:1080:'%s':0,scale=1080:1920:flags=lanczos"%expr(T,xs).replace(',','\\,')); sys.exit()
Rs=smooth(fill(R))
cl=lambda v,lo,hi:[int(min(max(x,lo),hi)) for x in v]
lx=cl(Ls[:,0]-tw/2,0,1920-tw); ly=cl(Ls[:,1]-th*0.42,0,1080-th)
rx=cl(Rs[:,0]-bw/2,0,1920-bw); ry=cl(Rs[:,1]-bh*0.42,0,1080-bh)
q=lambda e:e.replace(',','\\,')
print("split=2[x][y];[x]crop=%d:%d:'%s':'%s',scale=1080:960[t];[y]crop=%d:%d:'%s':'%s',scale=1080:960[b];[t][b]vstack,drawbox=x=0:y=956:w=1080:h=8:color=white:t=fill"%(tw,th,q(expr(T,lx)),q(expr(T,ly)),bw,bh,q(expr(T,rx)),q(expr(T,ry))))
