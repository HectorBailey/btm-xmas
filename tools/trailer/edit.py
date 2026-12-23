"""Cuts the trailer from the filmed scenes: titles, the game's sliding panel, the music and the sounds. See README.md here."""
import sys,os,re,subprocess,io,wave
from pathlib import Path
HERE=Path(__file__).resolve().parent; REPO=HERE.parents[1]; sys.path.insert(0,str(REPO))
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from scipy.ndimage import distance_transform_edt as edt,gaussian_filter as blur
from xmas import audio,gamedata,gaf
D=Path(os.environ.get("TRAILER_WORK",REPO/"out/trailer")); OUT=sys.argv[1]; SOUND=len(sys.argv)==3; A,B=(int(sys.argv[2]),int(sys.argv[3])) if len(sys.argv)==4 else (0,0)
W,H,FPS=1920,1080,30; BAR=3*60/121.3677
# scene, crop width, first frame, bars
SHOTS=[(1,960,60,3),(2,480,86,3),(3,480,120,3),(4,640,170,3),(5,480,90,4),(6,384,100,3),(7,640,206,3),(9,480,100,3)]
b=np.cumsum([0]+[s[3] for s in SHOTS]); cuts=[round(k*BAR*FPS) for k in b]; END=cuts[-1]+round(3.4*FPS)
# shot: when the panel comes up in it and when it goes (seconds), and its words
WHEN={1:(.1,4.15,"Santa Commanders"),2:(.1,4.15,"Elf builders"),3:(.1,4.15,"Tracks in the snow"),4:(.1,5.6,"Snowball fight"),5:(.1,4.15,"New unit: Snowman"),6:(.1,4.15,"Everyone gets presents"),7:(.1,4.0,"D-Gun: Ho Ho Ho")}
ns=gamedata.Namespace(Path(os.environ.get("TA_DIR",Path.home()/".rwe/Data"))); PAL=np.frombuffer(ns.read("palettes/palette.pal")[:1024],np.uint8).reshape(256,4)[:,:3].astype(np.float32)
book=gaf.Gaf(ns.read("anims/hattfont12.gaf")); FACE=list(book.sequences)[0]
SMALL=gaf.Gaf(ns.read("anims/hattfont11.gaf"))
def label(text,k,x,y,centre=False,book=book):
    """The game's own lettering, k times its size, with a hard shadow."""
    g=[book.frame(FACE,ord(c)) if c!=" " else None for c in text]; wide=sum(f.width if f else 4 for f in g); up=max(f.y for f in g if f); high=up+max(f.height-f.y for f in g if f)
    a=np.zeros((high,wide),np.float32); rgb=np.zeros((high,wide,3),np.float32); at=0
    for f in g:
        if f is None: at+=4; continue
        for j,row in enumerate(f.pixels):
            for i,v in enumerate(row):
                if v is not None: a[up-f.y+j,at+i]=1; rgb[up-f.y+j,at+i]=PAL[v]
        at+=f.width
    a=a.repeat(k,0).repeat(k,1); rgb=rgb.repeat(k,0).repeat(k,1); x=(W-a.shape[1])//2 if centre else x
    return a[:,:,None],rgb,x,y,max(2,k//2)
K=5
_g=gaf.Gaf(ns.read("anims/commongui.gaf")); _f=_g.frame("LIGHTBAR",1); LB=np.array([[-1 if v is None else v for v in row] for row in _f.pixels]); LH=LB.shape[0]
FONT=str(HERE/"font/Anton-Regular.ttf"); LAMP=np.array((-.5,-.68,.54))
def mask(text,size,gap):
    """Letters drawn large and brought down, so their edges are smooth."""
    f=ImageFont.truetype(FONT,size*2); xs=[]; x=0
    for c in text: xs.append(x); x+=f.getlength(c)+gap*2
    top,low=f.getbbox("CHM")[1],f.getbbox("gyM")[3]; im=Image.new("L",(int(x-gap*2)+8,low-top+8)); d=ImageDraw.Draw(im)
    for c,at in zip(text,xs): d.text((at+4,4-top),c,font=f,fill=255)
    return np.asarray(im.resize((im.width//2,im.height//2),Image.LANCZOS)).astype(np.float32)/255
def relief(a,deep,soft=.8):
    """How a raised shape catches a lamp at its top left: about 1 on the flat."""
    z=np.minimum(edt(a>.5),deep); z=blur(z.astype(np.float32),soft); gy,gx=np.gradient(z); n=np.stack([-gx,-gy,np.ones_like(z)*.8],2); n/=np.linalg.norm(n,axis=2,keepdims=True)
    return (n@LAMP)/LAMP[2]
BAYER=np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]],np.float32)/16-.47
def coarse(rgb,cover,k,spread=22):
    """Brought down to k screen pixels a dot and to the game's palette, dithered as its own art is."""
    h,w=cover.shape; h2,w2=h//k,w//k; box=lambda v:v[:h2*k,:w2*k].reshape(h2,k,w2,k,-1).mean((1,3))
    c=box(rgb.astype(np.float32)); m=box(cover[:,:,None].astype(np.float32))[:,:,0]; c=c+np.tile(BAYER,(h2//4+1,w2//4+1))[:h2,:w2,None]*spread
    flat=c.reshape(-1,3); near=np.concatenate([((flat[i:i+4096,None]-PAL[None])**2).sum(2).argmin(1) for i in range(0,len(flat),4096)]); c=PAL[near].reshape(h2,w2,3)
    return c.repeat(k,0).repeat(k,1),np.round(m*6).repeat(k,0).repeat(k,1)/6
def dirt(h,w,seed):
    """What years in the field do to metal: blotches, streaks that ran down, pits and scratches. How bright it leaves it, and how rusty."""
    g=np.random.default_rng(seed); n=lambda a:(lambda v:v/v.std())(blur(g.normal(0,1,(h,w)),a))
    blotch=np.clip(.55*n(26)+.45*n(8)+.2,0,2); runs=np.clip(n((38,2.2))-.5,0,2); pits=(n(1.5)>2.1).astype(np.float32)
    light=1-.24*blotch-.17*runs-.3*blur(pits,.8); rust=np.clip(.30*np.clip(n(17)-.55,0,2)+.22*runs*np.clip(n(30),0,1.5),0,.65)
    im=Image.new("L",(w,h)); d=ImageDraw.Draw(im)
    for _ in range(w*h//5200): x,y,l,t=g.uniform(0,w),g.uniform(0,h),g.uniform(10,70),g.normal(.35,.5); d.line([(x,y),(x+l*np.cos(t),y+l*np.sin(t))],fill=int(g.uniform(60,200)),width=1)
    return np.clip(light+np.asarray(im)/255*.3,.25,1.3),rust
def steel(text,size,gap,deep,pad=60,k=3):
    """Words of worn metal in the game's own pale brass, with a dark edge and a shadow: colour and cover, with room round them."""
    a=np.pad(mask(text,size,gap),pad); h,w=a.shape; y=np.clip((np.arange(h)-pad)/(h-2*pad),0,1)[:,None]
    tone=np.interp(y,[0,.48,.52,1],[1.12,.93,.80,1.0]); grain=blur(np.random.default_rng(3).normal(0,1,(h,w)),(.5,5)); grain/=grain.std()
    light,rust=dirt(h,w,len(text)); face=np.array((190,184,146),np.float32)*(1-rust[:,:,None])+np.array((128,78,42),np.float32)*rust[:,:,None]
    face=face*(tone*np.clip(relief(a,deep),.30,1.5)*(1+.05*grain)*light)[:,:,None]
    edge=np.clip(edt(a<=.5),0,99); rim=np.clip(max(3,size/34)+1-edge,0,1); shade=blur(np.roll(a,(int(size*.05),int(size*.04)),(0,1)),size*.05)*.8
    cover=1-(1-a)*(1-rim)*(1-shade); base=np.zeros((h,w,3),np.float32)+np.array((17,16,13)); rgb=(face*a[:,:,None]+base*(1-a[:,:,None])*1)
    rgb,cover=coarse(rgb,cover,k); return cover[:,:,None].astype(np.float32),rgb.astype(np.float32),pad
def at(fr,l,x,y,alpha=1):
    a,rgb,_=l; h,w=a.shape[:2]; y0,x0=max(0,-y),max(0,-x); y1,x1=min(h,H-y),min(w,W-x)
    q=fr[y+y0:y+y1,x+x0:x+x1]; c=a[y0:y1,x0:x1]*alpha; q[:]=q*(1-c)+rgb[y0:y1,x0:x1]*c
def middle(fr,l,y,alpha=1): at(fr,l,(W-l[0].shape[1])//2,y-l[2],alpha)
def panel(text):
    """The game's own panel, the one that slides up while Space is held, as wide as its words."""
    a=mask(text,50,2.6); h,w=a.shape; wide=max(170,(w+44*K)//K); left=LB[:,:wide//2]; right=LB[:,LB.shape[1]-(wide-wide//2):]
    ix=np.concatenate([left,right],1); solid=(ix>=0).astype(np.float32)[:,:,None].repeat(K,0).repeat(K,1); pic=PAL[np.maximum(ix,0)].repeat(K,0).repeat(K,1)
    light,_=dirt(h,w,wide); ink=np.array((196,191,150),np.float32)*(np.clip(relief(a,3,.6),.6,1.3)*(.35+.65*light))[:,:,None]
    ink,b=coarse(np.pad(ink,((0,h%2),(0,w%2),(0,0))),np.pad(a,((0,h%2),(0,w%2))),2,14); a=b; h,w=a.shape; x,y=22*K,(LH*K-int(50*.88))//2-1
    q=pic[y:y+h,x:x+w]; q[:]=q*(1-a[:,:,None])+ink*a[:,:,None]
    return solid,pic
def santa(size):
    """A Santa hat, drawn large: cloth that flops to the right, a fur brim and a bobble."""
    k=3; n=size*k; rng=np.random.default_rng(12); g=lambda pts:[(x*n,y*n) for x,y in pts]
    def shape(draw): im=Image.new("L",(int(1.5*n),int(1.25*n))); draw(ImageDraw.Draw(im)); return np.asarray(im).astype(np.float32)/255
    def curve(*p):
        out=[]
        for i in range(0,len(p)-1,3):
            for t in np.linspace(0,1,40): out.append(tuple((1-t)**3*np.array(p[i])+3*(1-t)**2*t*np.array(p[i+1])+3*(1-t)*t*t*np.array(p[i+2])+t**3*np.array(p[i+3])))
        return out
    cloth=shape(lambda d:d.polygon(g(curve((.20,.88),(.20,.52),(.34,.14),(.62,.12),(.92,.10),(1.16,.30),(1.22,.66),(1.13,.62),(1.06,.52),(.98,.47),(1.00,.60),(1.00,.76),(.98,.88))),fill=255))
    def fur(d):
        for _ in range(420): x=rng.uniform(.13,1.05); y=.93+rng.normal(0,.035); q=rng.uniform(.035,.06); d.ellipse(g([(x-q,y-q),(x+q,y+q)]),fill=255)
    def bob(d):
        for _ in range(300): t,q=rng.uniform(0,6.28),rng.uniform(.03,.05); e=.085*np.sqrt(rng.uniform()); x,y=1.20+e*np.cos(t),.74+e*np.sin(t); d.ellipse(g([(x-q,y-q),(x+q,y+q)]),fill=255)
    brim,ball=shape(fur),shape(bob); h,w=cloth.shape; rgb=np.zeros((h,w,3),np.float32); cover=np.zeros((h,w),np.float32)
    yy,xx=np.mgrid[0:h,0:w]/n; folds=1+.10*np.sin((xx*1.0+yy*.55)*17)*np.clip((yy-.1)*2,0,1)
    tuft=blur(rng.normal(0,1,(h,w)),n*.011); tuft/=tuft.std()
    for m,col,deep,extra in ((cloth,(205,22,26),.20*n,folds),(brim,(240,242,246),.07*n,1+.07*tuft),(ball,(244,246,250),.10*n,1+.07*tuft)):
        lit=np.clip(relief(m,deep,n*.02),.32,1.35)*extra; rgb=rgb*(1-m[:,:,None])+np.clip(np.array(col,np.float32)*lit[:,:,None],0,255)*m[:,:,None]; cover=np.maximum(cover,m)
    rim=np.clip(5*k-edt(cover<=.5),0,1); shade=blur(np.roll(cover,(int(.03*n),int(.03*n)),(0,1)),.03*n)*.7; total=1-(1-cover)*(1-rim)*(1-shade)
    rgb=rgb*cover[:,:,None]+np.array((20,10,10))*(1-cover[:,:,None])
    im=Image.fromarray(np.dstack([np.clip(rgb,0,255),total*255]).astype(np.uint8),"RGBA").rotate(13,Image.BICUBIC,expand=True); im=im.resize((im.width//k,im.height//k),Image.LANCZOS); q=np.asarray(im).astype(np.float32)
    light,_=dirt(q.shape[0],q.shape[1],5); c,m=coarse(q[:,:,:3]*(.42+.55*light)[:,:,None],q[:,:,3]/255,3); return m[:,:,None].astype(np.float32),c.astype(np.float32),0
def slide():
    """How far up it is in each frame, as the game moves it."""
    at,out=0,[]
    while at>-31: at-=max(1,(at+31)//3); out.append(min(31,-at))
    return out
STEPS=slide()
def show(fr,pic,up):
    a,rgb=pic; n=min(up*K+2*K if up>=31 else up*K,a.shape[0]); n=min(a.shape[0],round(a.shape[0]*up/31))
    if n<=0: return
    q=fr[H-n:H,:a.shape[1]]; q[:]=q*(1-a[:n])+rgb[:n]*a[:n]
HAT=["......kkkkk....","....kkrrrrrkk..","...krrrrrrrrdk.","..krrrrrrrdddrk","..krrrrrrddkkdk",".krrrrrrddk.kkk",".krrrrrrddkkwwk",".krrrrrrrdkkwwk","kwwwwwwwwwwkkk.","kwwwwwwwwwgk...",".kggggggggk...."]
INK={"k":(24,14,14),"r":(214,28,24),"d":(140,14,16),"w":(246,248,252),"g":(178,186,200)}
def hat(fr,k,x,y):
    for j,row in enumerate(HAT):
        for i,c in enumerate(row):
            if c!=".": fr[y+j*k:y+(j+1)*k,x+i*k:x+(i+1)*k]=INK[c]
def big(fr,l):
    """Large letters: a thin dark edge and a shadow."""
    a,rgb,x,y,_=l; h,w=a.shape[:2]; e=5
    for dx,dy in ((-e,0),(e,0),(0,-e),(0,e),(e,e),(-e,-e),(e,-e),(-e,e),(2*e,2*e),(3*e,3*e)): q=fr[y+dy:y+dy+h,x+dx:x+dx+w]; q*=1-(.9 if abs(dx)<=e else .45)*a
    q=fr[y:y+h,x:x+w]; q[:]=q*(1-a)+rgb*a
R=44100; N=int(END/FPS*R)
logical=dict((a.strip().lower(),c.strip().lower()) for a,c in re.findall(r"(?is)\[([^\]]+)\]\s*\{[^}]*?sound\s*=\s*([^;]*);",ns.read("gamedata/allsound.tdf").decode("latin-1")))
snd={}
def sound(n):
    n=n.lower().removesuffix(".wav"); n=logical.get(n,n)
    if n not in snd:
        p=D/f"snd/sounds/{n}.wav"
        try: r,x=audio.read_wav(p.read_bytes() if p.exists() else ns.read(f"sounds/{n}.wav")); snd[n]=audio.resample(x,r,R) if len(x) else x
        except (KeyError,ValueError): snd[n]=np.zeros(0)
    return snd[n]
if SOUND:
    fx=np.zeros(N+R); duck=np.ones(N+R); ho=0
    for i,(s,_,first,_) in enumerate(SHOTS):
        last=cuts[i+1] if i+1<len(SHOTS) else END
        for f,name in re.findall(r"(?m)^frame (\d+) sound \d+ (?:play|play_file) (.+?) -?\d+ - - -",(D/f"c{s}/log").read_text()):
            k=int(f)-first
            if not 0<=k<last-cuts[i]: continue
            at=int((cuts[i]+k)/FPS*R); x=sound(name)
            if "disigun1" in name.lower(): ho+=1; audio.add(fx,x,at,1.05); duck[at:at+int(1.55*R)]=.4
            elif len(x): e=int(last/FPS*R)-at; y=x[:max(0,e)].copy(); m=min(len(y),int(.05*R)); y[len(y)-m:]*=np.linspace(1,0,m); audio.add(fx,y,at,.40 if s in(5,6) else .5)
    for k,(a,_,_) in WHEN.items():
        at=int((cuts[k]/FPS+a)*R); audio.add(fx,sound("PANEL"),at,.62); audio.add(fx,sound("OPTIONS"),at+int(len(STEPS)/FPS*R),.5)
    w=wave.open(io.BytesIO((D/"music.wav").read_bytes())); mu=np.frombuffer(w.readframes(w.getnframes()),"<i2").reshape(-1,2)/32768
    k=int(.12*R); duck=np.convolve(duck,np.ones(k)/k,"same"); mix=mu[:N]*.68*duck[:N,None]+fx[:N,None]; t=np.arange(N)/R
    mix*=np.minimum(1,np.minimum(t/.15,(N/R-t)/1.3))[:,None]; mix=audio.limit(mix,R,.93); (D/"mix.wav").write_bytes(audio.write_wav(mix,R)); print("ho count",ho,"cuts",cuts,END,"loud",round(audio.loudness(mix,R),1)); sys.exit()
WORDS={k:panel(t) for k,(_,_,t) in WHEN.items()}
T1=steel("CHRISTMAS MOD",250,9,9); T2=steel("FOR TOTAL ANNIHILATION",92,6,4); T3=steel("MERRY CHRISTMAS",230,8,8); HATP=santa(230)
enc=subprocess.Popen(["ffmpeg","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-","-c:v","libx264","-preset","fast","-crf","19","-pix_fmt","yuv420p",OUT],stdin=subprocess.PIPE)
for f in range(END*A//B,END*(A+1)//B):
    i=max(k for k in range(len(SHOTS)) if cuts[k]<=f); s,w_,first,_=SHOTS[i]; t=(f-cuts[i])/FPS; h=w_*9//16
    im=Image.open(D/f"c{s}/frame-{first+f-cuts[i]:05}.png").convert("RGB").crop((608-w_//2,302-h//2,608+w_//2,302+h//2)); fr=np.asarray(im.resize((W,H),Image.NEAREST)).astype(np.float32).copy()
    if i==0: middle(fr,T1,300,np.clip((t-.3)/.25,0,1)); middle(fr,T2,575,np.clip((t-.75)/.25,0,1))
    a,b_,_=WHEN.get(i,(99,99,0)); n=round((t-a)*FPS); m=round((t-b_)*FPS)
    if n>=0: show(fr,WORDS[i],STEPS[min(n,len(STEPS)-1)] if m<0 else 31-STEPS[min(m,len(STEPS)-1)])
    if f>=cuts[-1]-6:
        al=min(1,(f-cuts[-1]+7)/7); middle(fr,T3,250,al); at(fr,HATP,(W-T3[0].shape[1])//2+T3[2]-120,250-238,al)
    left=(END-1-f)/FPS
    if left<.5: fr*=left/.5
    enc.stdin.write(np.clip(fr,0,255).astype(np.uint8).tobytes())
enc.stdin.close(); print("ffmpeg",enc.wait())
