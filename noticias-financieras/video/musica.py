"""Música de fondo original (sintetizada aquí mismo, sin derechos de terceros).
Am-F-C-G a 104 BPM: pads, bajo, arpegio y batería suave."""

import numpy as np

SR = 48000
TEMA = None  # perfil musical del tema: None | "navidad" | "festivo" | "sobrio"


def componer(dur: float) -> np.ndarray:
    """Devuelve audio estéreo (N, 2) en float, normalizado a 0.8 de pico."""
    BPM = {"sobrio": 84, "festivo": 112}.get(TEMA, 104); beat = 60 / BPM; bar = 4 * beat
    N=int(dur*SR); L=np.zeros(N); R=np.zeros(N)
    rng=np.random.default_rng(3)
    def m2f(m): return 440*2**((m-69)/12)
    prog=[[57,60,64],[53,57,60],[48,52,55,60],[55,59,62]]  # Am F C G
    bass=[45,41,36,43]
    if TEMA in ("navidad", "festivo"):  # tono mayor y luminoso: C Am F G
        prog=[[60,64,67],[57,60,64],[53,57,60,65],[55,59,62,67]]
        bass=[36,45,41,43]

    def add(sig,start,pan=0.0,gain=1.0):
        i=int(start*SR); j=min(N,i+len(sig))
        if i>=N: return
        s=sig[:j-i]*gain
        L[i:j]+=s*np.sqrt(0.5*(1-pan)); R[i:j]+=s*np.sqrt(0.5*(1+pan))

    def tone(f,d,harm=(1,0.5,0.25),att=0.01,dec=None,detune=0.0):
        t=np.arange(int(d*SR))/SR; s=np.zeros_like(t)
        for k,a in enumerate(harm,1):
            s+=a*np.sin(2*np.pi*f*k*t*(1+detune))
        env=np.minimum(1,t/att)
        env*=np.exp(-t/dec) if dec else np.minimum(1,(d-t)/0.3)
        return s*env

    def lowpass(x,a):  # one-pole, vectorised via cumulative trick is hard; use FFT filter
        X=np.fft.rfft(x); f=np.fft.rfftfreq(len(x),1/SR); X*=1/(1+(f/a)**2); return np.fft.irfft(X,len(x))

    nb=int(dur/bar)+1
    for b in range(nb):
        t0=b*bar; ch=prog[b%4]
        # pad (two detuned layers)
        for m in ch:
            p=tone(m2f(m),bar+0.4,harm=(1,0.35,0.15,0.08),att=0.5)
            add(p,t0,pan=-0.4,gain=0.06); add(tone(m2f(m),bar+0.4,harm=(1,0.35,0.15),att=0.5,detune=0.004),t0,pan=0.4,gain=0.06)
        # bass on beats 1 and 3 (+ pickup)
        for k,bt in enumerate([0,2,3.5]):
            add(tone(m2f(bass[b%4]),beat*1.2,harm=(1,0.6,0.2),att=0.005,dec=0.35),t0+bt*beat,gain=0.22 if k<2 else 0.12)
        if TEMA == "sobrio":
            continue
        # pluck arpeggio, 8th notes
        arp=ch+[ch[0]+12,ch[1]+12]
        for e in range(8):
            n=arp[[0,2,1,3,2,4,3,1][e]]+12
            add(tone(m2f(n),0.5,harm=(1,0.3,0.12),att=0.003,dec=0.16),t0+e*beat/2,pan=(-0.3 if e%2 else 0.3),gain=0.09)
        if TEMA == "sobrio":
            continue  # solo colchón armónico y bajo: sin arpegio rápido ni batería
        # drums
        for bt in (0,2):
            t=np.arange(int(0.35*SR))/SR
            kick=np.sin(2*np.pi*(50*t+60*(1-np.exp(-t*30))/30*1))*np.exp(-t*9)
            add(kick,t0+bt*beat,gain=0.35)
        for bt in (1,3):
            sn=rng.standard_normal(int(0.2*SR))*np.exp(-np.arange(int(0.2*SR))/SR*22)
            add(sn,t0+bt*beat,gain=0.06)
        for e in range(8):
            hh=rng.standard_normal(int(0.05*SR)); hh=np.diff(hh,prepend=0)*np.exp(-np.arange(len(hh))/SR*90)
            add(hh,t0+e*beat/2,pan=0.2,gain=0.05 if e%2 else 0.03)

        if TEMA == "festivo":
            # palmas en 2 y 4 + campanitas
            for bt in (1,3):
                t=np.arange(int(0.12*SR))/SR
                pal=rng.standard_normal(len(t))*np.exp(-t*45); pal=np.diff(pal,prepend=0)
                add(pal,t0+bt*beat,pan=0.15,gain=0.05)
            motivo=[(0,ch[-1]+24),(1.5,ch[1]+24),(2,ch[0]+24),(3,ch[-1]+24)]
            for bt,m in motivo:
                f=m2f(m); t=np.arange(int(1.0*SR))/SR
                cel=(np.sin(2*np.pi*f*t)+0.35*np.sin(2*np.pi*f*2.76*t)*np.exp(-t*6))*np.exp(-t*3)
                add(cel*np.minimum(1,t/0.002),t0+bt*beat,pan=0.35,gain=0.04)
        if TEMA == "navidad":
            # cascabeles: parciales agudos inarmónicos + brillo de ruido, en corcheas
            for e in range(8):
                t=np.arange(int(0.18*SR))/SR
                cas=sum(np.sin(2*np.pi*f*t+rng.uniform(0,6)) for f in (2630,3810,5240,6970))*np.exp(-t*38)
                cas+=0.6*rng.standard_normal(len(t))*np.exp(-t*60)
                add(cas,t0+e*beat/2+rng.uniform(-0.008,0.008),pan=-0.35,gain=0.018 if e%2 else 0.028)
            # campanitas (celesta): motivo original sobre las notas del acorde
            motivo=[(0,ch[-1]+24),(1,ch[1]+24),(2,ch[0]+24),(3,ch[1]+24),(3.5,ch[-1]+24)]
            for bt,m in motivo:
                f=m2f(m); t=np.arange(int(1.2*SR))/SR
                cel=(np.sin(2*np.pi*f*t)+0.35*np.sin(2*np.pi*f*2.76*t)*np.exp(-t*6)+0.15*np.sin(2*np.pi*f*5.4*t)*np.exp(-t*12))*np.exp(-t*2.6)
                add(cel*np.minimum(1,t/0.002),t0+bt*beat,pan=0.35,gain=0.05)

    corte = {"navidad": 12000, "festivo": 12000, "sobrio": 5000}.get(TEMA, 9000)
    L=lowpass(L,corte); R=lowpass(R,corte)
    mix=np.stack([L,R],1); mix/=np.abs(mix).max()/0.8
    return mix
