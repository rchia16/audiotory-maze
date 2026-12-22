"""Evidence-led L_000_r1 auditory depth mapping demonstrations.
All coordinates SI; positive azimuth left. Offline, 48-kHz stereo.
"""
from pathlib import Path
import csv
import hashlib
import json
import math
import subprocess
import numpy as np
from scipy.signal import fftconvolve, lfilter, butter, sosfilt
from scipy.io import wavfile

HERE = Path(__file__).resolve().parent
FS = 48000
DT = .35
TAIL = .12
SEED = 20261217
RAYS = np.array([50, 30, 15, 10, 5, 0, -5, -10, -15, -30, -50])
EDGES = np.array([-60, -35, -20, -10, -5, 5, 10, 20, 35, 60])
MODES = ['A_probe', 'B_liquid', 'C_scan', 'D_click_pop', 'E_path_control']
TITLE = {
    'A_probe': '1 / Foveated active depth probe',
    'B_liquid': '2 / Sectorised liquid depth texture',
    'C_scan': '3 / Serial depth-profile scan',
    'D_click_pop': '4 / Stereosonic click–pop reconstruction',
    'E_path_control': 'Control / Traversable-path cue',
}
SUB = {
    'A_probe': 'Maimon 2024 + EyeCane / acoustic touch • proposed hybrid',
    'B_liquid': 'Spagnol 2018 • published synthesis, foveated horizontal adaptation',
    'C_scan': 'The vOICe temporal principle • proposed depth-to-pitch adaptation',
    'D_click_pop': 'Massiceti 2018 • reported grid and cadence, reconstructed sounds',
    'E_path_control': 'Hu 2020 • published Table 3 mappings, synthetic carriers',
}
DATA = HERE / 'data'
OUT = HERE.parent / 'outputs'

def read_replay():
    with (DATA/'replay.csv').open() as f:
        rows = list(csv.DictReader(f))
    pose = np.array([[float(r[k]) for k in ('x_m','y_m','heading_rad')]
                     for r in rows])
    polygon = np.array(json.loads((DATA/'maze.json').read_text())['polygon'])
    return pose, polygon

def raycast(p, angles, polygon):
    """First intersection of ray with explicit polygon boundary."""
    theta = p[2] + np.deg2rad(angles)
    v = np.stack([np.cos(theta), np.sin(theta)], axis=-1)
    a, b = polygon[:-1], polygon[1:]
    w = b-a
    def cross(u, v):
        return u[...,0]*v[...,1]-u[...,1]*v[...,0]
    den = cross(v[:,None,:], w[None,:,:])
    delta = a-p[:2]
    with np.errstate(divide='ignore', invalid='ignore'):
        t = cross(delta,w)[None,:]/den
        u = cross(delta[None,:,:],v[:,None,:])/den
    valid = (t>1e-7)&(u>=-1e-9)&(u<=1+1e-9)&(abs(den)>1e-10)
    return np.min(np.where(valid,t,np.inf),axis=1)

def envelope(n, ramp=.008):
    m = min(int(ramp*FS), n//2)
    env = np.ones(n)
    if m:
        edge = .5-.5*np.cos(np.pi*np.arange(m)/m)
        env[:m] = edge
        env[-m:] = edge[::-1]
    return env

def tone(f, sec, harmonic=False):
    t = np.arange(round(sec*FS))/FS
    y = np.sin(2*np.pi*f*t)
    if harmonic:
        y += .17*np.sin(4*np.pi*f*t)+.08*np.sin(6*np.pi*f*t)
    return y*envelope(len(t))

def lp(x, fc, q):
    """RBJ low-pass biquad with explicit Q, below Nyquist."""
    w=2*np.pi*min(fc, .49*FS)/FS
    c=np.cos(w); a=np.sin(w)/(2*q)
    return lfilter([(1-c)/2,1-c,(1-c)/2],[1+a,-2*c,1-a],x)

class Mixer:
    def __init__(self, duration):
        self.y = np.zeros((round(duration*FS),2))
        h = np.load(DATA/'kemar.npz')
        self.az, self.h = h['azimuth'], h['hrir']
        self.events=[]
    def play(self, t, signal, az, gain, pose_idx, cue, distance=None,
             spatial='hrtf', **extras):
        if spatial=='pan':
            pan=np.clip(az/90,-1,1)
            stereo=signal[:,None]*np.sqrt([(1+pan)/2,(1-pan)/2])
        elif az is None:
            stereo=np.repeat(signal[:,None],2,axis=1)/np.sqrt(2)
        else:
            a=az%360
            j=int(np.searchsorted(self.az,a,side='right'))%len(self.az)
            i=(j-1)%len(self.az)
            frac=(a-self.az[i])%360/((self.az[j]-self.az[i])%360)
            filt=(1-frac)*self.h[i]+frac*self.h[j]
            stereo=np.column_stack([fftconvolve(signal,e) for e in filt])
        start=round(t*FS); stop=min(len(self.y),start+len(stereo))
        if stop>start:
            self.y[start:stop]+=stereo[:stop-start]*gain
            self.events.append(dict(time_s=start/FS,frame=pose_idx,
                 azimuth_deg=az,range_m=distance,gain=gain,cue=cue,
                 duration_s=(stop-start)/FS,**extras))

def render(mode, poses, poly, reference=False):
    n=len(poses); dur=n*DT+TAIL
    mix=Mixer(dur); rng=np.random.default_rng(SEED)
    def frame(t):
        return min(n-1,int((t+1e-9)/DT))
    def depths(i, angles):
        return np.ones(len(angles)) if reference else raycast(poses[i],angles,poly)
    field=np.stack([depths(i,RAYS) for i in range(n)])
    # Identical broadband carrier across A depth levels. No per-tone RMS gain.
    carrier=rng.standard_normal(round(.087*FS))
    carrier=sosfilt(butter(2,[180,15000],btype='bandpass',fs=FS,output='sos'),carrier)
    carrier=carrier/np.max(abs(carrier))*envelope(len(carrier))
    if mode=='A_probe':
        # 100-ms slots; central ray returns every 300 ms, alternating
        # intermediate and side samples. Each peripheral angle recurs.
        inner=[5,-5,10,-10,15,-15]
        outer=[30,-30,50,-50]
        # ensure all outer rays occur under the schedule
        schedule=[(outer[(k//2)%4] if k%2==0 else inner[(k+3)%6])
                  if j==2 else a for k in range(90)
                  for j,a in enumerate([0,inner[k%6],0])]
        for k,t in enumerate(np.arange(0,n*DT,.1)):
            i=frame(t); az=schedule[k]; d=depths(i,[az])[0]
            # Published cutoffs and Q anchors, interpolated continuously.
            x=np.clip(d,.4,3.5)
            fc=np.exp(np.interp(x,[.4,1.95,3.5],np.log([24000,5000,800])))
            q=np.interp(x,[.4,1.95,3.5],[1,1,.7])
            gain=.4/x
            mix.play(t,lp(carrier,fc,q),az,gain,i,'probe',
                     float(d),cutoff_hz=float(fc),q=float(q))
    elif mode=='B_liquid':
        # Spagnol et al. 2018 Eqs 2, 3, 4, 5, 7, 8, 11.
        # Use middle elevation row (1–5 mm bubble radii) only.
        # 9 foveated sectors; sample angular density at 1-degree intervals.
        for i in range(n):
            for lo,hi in zip(EDGES[:-1],EDGES[1:]):
                aa=np.arange(lo+.5,hi,1.)
                dd=depths(i,aa); hit=dd<=3.5
                rho=hit.mean()
                if not rho:
                    continue
                avg=dd[hit].mean()
                rate=500*rho*rho
                dm=((3.5-avg)/3.5)**2
                az=(lo+hi)/2
                # Bernoulli at audio rate (p=rate/fs, resolving the
                # dimensionally inconsistent literal in the printed text).
                bins=np.flatnonzero(rng.random(round(DT*FS))<rate/FS)
                for offset in bins:
                    r=rng.uniform(.001,.005); D=rng.uniform(0,dm)
                    zeta=.13/r+.0072*r**(-1.5); f0=3/r
                    rise=.5*zeta if D>.5 else 0.
                    tt=np.arange(min(round(.22*FS),int(np.ceil(7/zeta*FS))))/FS
                    signal=np.sin(2*np.pi*f0*(tt+.5*rise*tt**2))*np.exp(-zeta*tt)*D*r**1.5
                    mix.play(i*DT+offset/FS,signal,az,1,i,'bubble',
                             float(avg),sector_lo=int(lo),sector_hi=int(hi),
                             density=float(rho),bubble_rate_hz=float(rate),
                             radius_m=float(r),depth_factor=float(D))
    elif mode=='C_scan':
        # vOICe-inspired time scan, NOT the vOICe's elevation mapping.
        # Freeze one depth snapshot per 0.5-s scan, encode log-pitch.
        for start in np.arange(0,n*DT-.5+1e-9,.5):
            i=frame(start)
            for az,d in zip(RAYS,field[i]):
                t=start+.01+(.49-.01)*(50-az)/100
                # shorter than min gap (24 ms), preserving central samples
                freq=500*10**(1-np.clip((d-.4)/3.1,0,1))
                mix.play(t,tone(freq,.020),None,1,i,'scan',
                         float(d),scan_angle_deg=int(az),pitch_hz=float(freq))
    elif mode=='D_click_pop':
        # Massiceti 2018: 30x30 grid, 3-degree pitch, 90° FOV,
        # 1.75-s trigger cadence, 3-m range. Vertical wall extrusion.
        # Reported delay and level curves unspecified; explicit reconstruction.
        angles=np.arange(-43.5,45,3)
        tt=np.arange(round(.055*FS))/FS
        pop=np.sin(2*np.pi*(690*tt-1700*tt**2))*np.exp(-tt/.011)*envelope(len(tt),.0015)
        click=rng.standard_normal(round(.006*FS))*np.hanning(round(.006*FS))
        for start in np.arange(0,n*DT,1.75):
            i=frame(start); mix.play(start,click,None,18.,i,'click')
            d2=depths(i,angles)
            for az,dd in zip(angles,d2):
                for el in angles:
                    depth=dd/np.cos(np.deg2rad(el))
                    if depth>3:continue
                    # Assumed full-height vertical walls; floor and ceiling
                    # are omitted because original geometry is 2D.
                    t=start+.45*depth
                    mix.play(t,pop,float(az),(.35+.65*(1-depth/3)),
                             i,'pop',float(depth),spatial='pan',
                             elevation_deg=float(el),horizontal_range_m=float(dd))
    elif mode=='E_path_control':
        # Hu et al. 2020 Table 3, using local ray distance as surrogate
        # for detected navigable ground extent, not a routing oracle.
        aa=np.arange(-29,30)
        phase=1.; oscillator=0.
        for i in range(n):
            dd=np.minimum(depths(i,aa),3.5)
            if reference and i%2: dd=np.linspace(.4,3.5,len(aa))
            smooth=np.convolve(np.pad(dd,3,mode='edge'),np.ones(7)/7,'valid')
            candidates=np.where(np.isclose(smooth,smooth.max()))[0]
            az=float(aa[candidates[np.argmin(abs(aa[candidates]))]])
            f=440*2**(abs(az)/30)
            gain=10**(np.interp(az,[-30,-10,-5,5,10,30],[0,-20,-70,-70,-20,0])/20)
            # Continuous flute, preserving phase across frame boundaries.
            tt=np.arange(round(DT*FS))/FS
            ph=oscillator+2*np.pi*f*tt
            flute=(np.sin(ph)+.17*np.sin(2*ph)+.05*np.sin(3*ph))*envelope(len(tt),.018)
            oscillator=(oscillator+2*np.pi*f*DT)%(2*np.pi)
            mix.play(i*DT,flute,3*az,gain,i,'flute',
                     float(smooth.max()),spatial='pan',path_angle_deg=az)
            front=float(dd[len(aa)//2])
            interval=np.interp(front,[1.5,2,3.5],[.5,1,2])
            dropgain=10**(np.interp(az,[-10,-5,5,10],[-70,0,0,-70])/20)
            if abs(az)<10:
                total=phase+DT/interval
                for k in range(1,int(total)+1):
                    t=i*DT+(k-phase)*interval; t=max(i*DT,t)
                    tt=np.arange(round(.08*FS))/FS
                    drop=np.sin(2*np.pi*(520*tt+3200*tt**2))*np.exp(-tt/.02)*envelope(len(tt),.002)
                    mix.play(t,drop,None,dropgain,i,'drop',front,
                             interval_s=float(interval))
                phase=total%1
            else:phase=1.
    return mix, field

def hashfile(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    OUT.mkdir(exist_ok=True)
    poses, poly=read_replay()
    assert len(poses)==33
    # Independent reference scene: every ray at 1 m. Equal reference
    # RMS across encoders, never per-channel/per-trajectory normalization.
    mixes={}; scales={}
    for mode in MODES:
        ref,_=render(mode,poses[:10],poly,reference=True)
        rms=np.sqrt(np.mean(ref.y**2)); assert rms>1e-9
        scale=10**(-30/20)/rms
        mix,field=render(mode,poses,poly)
        scales[mode]=float(scale); mixes[mode]=mix
        print(mode,'events',len(mix.events),'ref RMS',rms,
              'scaled peak',np.max(abs(mix.y))*scale,flush=True)
    peak=max(np.max(abs(mixes[m].y))*scales[m] for m in MODES)
    common=min(1.,.75/peak)
    summary={}
    for mode,mix in mixes.items():
        audio=mix.y*scales[mode]*common
        assert np.isfinite(audio).all() and abs(audio).max()<=.750001
        # 24-bit PCM via ffmpeg from float64 input; no automatic gain.
        path=OUT/(mode+'.wav')
        subprocess.run(['ffmpeg','-y','-v','error','-f','f64le','-ar',str(FS),
                        '-ac','2','-i','pipe:0','-c:a','pcm_s24le',str(path)],
                        input=np.ascontiguousarray(audio).tobytes(),check=True)
        mix.events.sort(key=lambda e:e['time_s'])
        (OUT/(mode+'.events.json')).write_text(json.dumps(mix.events,separators=(',',':')))
        summary[mode]=dict(duration_s=len(audio)/FS,events=len(mix.events),
            scale=scales[mode],common_gain=common,peak=float(abs(audio).max()),
            rms=np.sqrt(np.mean(audio**2,axis=0)).tolist(),sha256=hashfile(path))
    (OUT/'audio_manifest.json').write_text(json.dumps(summary,indent=2))
    print('Audio complete',flush=True)
if __name__=='__main__':
    main()
