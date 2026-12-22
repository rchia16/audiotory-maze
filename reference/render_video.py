"""Render each source event against its actual sampled pose and depth."""
from pathlib import Path
import json
import math
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from render_candidates import (read_replay, raycast, MODES, TITLE, SUB,
                               RAYS, EDGES, DT, OUT)

W,H,FPS=1280,720,30
BG='#f3f5f6'; INK='#143344'; MUTED='#526975'; TEAL='#006f75'
AMBER='#c66b25'; BLUE='#345baa'; GRID='#dce6e9'; PURPLE='#7956a7'
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans'
def font(size,bold=False):
    try:return ImageFont.truetype(FONT+('-Bold' if bold else '')+'.ttf',size)
    except OSError:return ImageFont.truetype('DejaVuSans.ttf',size)
F={s:font(s) for s in (14,16,18,20,22,25,29)}
B={s:font(s,True) for s in (15,17,19,24,32)}
NOTES = {
 'A_probe':('Centre is sampled more often; nearer surfaces sound brighter/louder.',
             '11 nonuniform rays  |  100 ms slots  |  measured KEMAR HRIR'),
 'B_liquid':('Bubble population follows in-range density; strength follows mean depth.',
             '9 horizontal sectors  |  0–3.5 m  |  measured KEMAR HRIR'),
 'C_scan':('The order of the sound is left to right; pitch falls with distance.',
             '11 depth samples  |  500 ms sweep  |  diotic audio'),
 'D_click_pop':('A click launches a snapshot; delayed pops identify detected surfaces.',
             '30×30 rays  |  1.75 s probe cadence  |  3 m range  |  stereo pan'),
 'E_path_control':('Flute indicates turning; water drops indicate forward clearance.',
             'Local maximum of smoothed clearance  |  not a target or route oracle'),
}
SHORT = {'A_probe':'Active depth probe','B_liquid':'Liquid texture',
         'C_scan':'Serial scan','D_click_pop':'Click–pop','E_path_control':'Path cue'}

def circle(d,p,r,fill=None,outline=None,width=1):
    d.ellipse((p[0]-r,p[1]-r,p[0]+r,p[1]+r),fill=fill,outline=outline,width=width)
def arrow(d,a,b,c,w=3):
    d.line((a,b),fill=c,width=w)
    angle=math.atan2(b[1]-a[1],b[0]-a[0]);s=11
    d.polygon([b,(b[0]-s*math.cos(angle-.55),b[1]-s*math.sin(angle-.55)),
               (b[0]-s*math.cos(angle+.55),b[1]-s*math.sin(angle+.55))],fill=c)
def text(d,xy,s,size=18,fill=INK,bold=False,anchor=None):
    d.text(xy,s,font=(B if bold else F)[size],fill=fill,anchor=anchor)
def lerp_color(x):
    # Near = warm, far = cool. Range not audio intensity.
    v=float(np.clip((x-.4)/3.1,0,1))
    a=np.array([202,96,41]); b=np.array([52,119,160])
    return tuple(map(int,a*(1-v)+b*v))

def render(mode,poses,poly,manifest):
    events=json.loads((OUT/(mode+'.events.json')).read_text())
    ets=np.array([e['time_s'] for e in events])
    n=len(poses); dur=manifest[mode]['duration_s']; dt=DT
    first_hd=poses[0,2]
    fw=np.array([np.cos(first_hd),np.sin(first_hd)])
    basis=np.stack(([fw[1],-fw[0]],fw))
    center=poses[0,:2]
    def loc(p):return (np.asarray(p)-center)@basis.T
    q=loc(poly); lo=q.min(0); hi=q.max(0); mid=(lo+hi)/2
    scale=min(670/(hi[0]-lo[0]+1.8),470/(hi[1]-lo[1]+1.8))
    def screen(p):
        z=(loc(p)-mid)*scale; return (float(397+z[0]),float(379-z[1]))
    def endpoint(i,a,r):
        th=poses[i,2]+math.radians(a)
        return screen(poses[i,:2]+r*np.array([math.cos(th),math.sin(th)]))
    def get_event(t, cue=None):
        j=np.searchsorted(ets,t,side='right')-1
        while j>=0:
            e=events[j]
            if cue is None or e['cue']==cue:return e
            j-=1
        return None
    depth=np.stack([raycast(p,RAYS,poly) for p in poses])
    sector=np.empty((n,len(EDGES)-1,2))
    for i,p in enumerate(poses):
        for j,(a,b) in enumerate(zip(EDGES[:-1],EDGES[1:])):
            de=raycast(p,np.arange(a+.5,b,1.),poly); h=de<=3.5
            sector[i,j]=[de[h].mean() if h.any() else 3.5,h.mean()]
    dense=np.arange(43.5,-45,-3)
    echoes=np.stack([raycast(p,dense,poly) for p in poses])
    base=Image.new('RGB',(W,H),BG);d=ImageDraw.Draw(base)
    text(d,(34,22),TITLE[mode],32,bold=True)
    text(d,(36,70),SUB[mode],18,MUTED)
    d.rounded_rectangle((28,116,765,633),radius=14,fill='white',outline=GRID,width=2)
    d.rounded_rectangle((787,116,1253,633),radius=14,fill='white',outline=GRID,width=2)
    d.polygon([screen(v) for v in poly],fill='#eaf1f3')
    d.line([screen(v) for v in poly],fill=INK,width=5,joint='curve')
    text(d,(48,135),'L_000_r1  •  exact original pose replay',17,MUTED,bold=True)
    for i,label in [(0,'Start'),(-1,'End')]:
        p=screen(poses[i,:2]);circle(d,p,6,'white',MUTED,2)
        text(d,(p[0]+13,p[1]+7),label,14,MUTED)
    text(d,(34,651),NOTES[mode][0],18)
    text(d,(34,681),NOTES[mode][1],16,MUTED)
    text(d,(810,136),'Auditory depth display' if mode!='E_path_control' else 'Auditory guidance',24,bold=True)
    text(d,(810,170),'Near',16,AMBER);text(d,(1228,170),'Far',16,BLUE,anchor='ra')
    for j in range(220):
        v=j/219;d.line((916+j,176,916+j,187),fill=lerp_color(.4+3.1*v))
    # Right panel fixed axes. Depth profile shows capped samples for
    # probe/scan, density bars and actual pulse events for liquid.
    text(d,(811,214),{
         'A_probe':'Angular samples (depth, m)',
         'B_liquid':'Sector mean depth / hit density',
         'C_scan':'Scan snapshot (depth, m)',
         'D_click_pop':'Projected rays (last snapshot)',
         'E_path_control':'Local path decision'}[mode],19,bold=True)
    text(d,(811,572),'Latest sound / event',17,MUTED,bold=True)
    d.line((808,556,1230,556),fill=GRID,width=2)
    path=OUT/(mode+'.mp4')
    # PNG frames avoid short-packet rawvideo pipe failures.
    cmd=['ffmpeg','-y','-v','error','-f','image2pipe','-framerate',str(FPS),
         '-vcodec','png','-i','pipe:0','-i',str(OUT/(mode+'.wav')),
         '-map','0:v','-map','1:a','-c:v','libx264','-threads','2',
         '-preset','veryfast','-crf','19','-pix_fmt','yuv420p',
         '-c:a','aac','-b:a','320k','-ar','48000','-movflags','+faststart',
         str(path)]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    import io
    for frame in range(math.ceil(FPS*dur)):
        t=frame/FPS; i=min(n-1,int((t+1e-8)/dt)); p=screen(poses[i,:2])
        img=base.copy();d=ImageDraw.Draw(img)
        if i:d.line([screen(v[:2]) for v in poses[:i+1]],fill='#8ba8b7',width=3)
        current=get_event(t)
        if mode in ('A_probe','C_scan'):
            snap=i if current is None else current['frame']
            active=None
            if current and t-current['time_s'] <= (.10 if mode=='A_probe' else .07):
                active=(current['azimuth_deg'] if mode=='A_probe'
                        else current['scan_angle_deg'])
            # all displayed rays use pose of the actual sampled scene.
            for a,r in zip(RAYS,depth[snap]):
                pp=screen(poses[snap,:2]); end=endpoint(snap,a,min(r,3.5))
                d.line((pp,end),fill='#a1b4bf',width=1)
                if r<=3.5:circle(d,end,3,lerp_color(r))
                if active is not None and a==active:
                    arrow(d,pp,end,TEAL,4);circle(d,end,7,outline=TEAL,width=3)
            # bars in angle order, colour encodes physical range.
            for j,(a,r) in enumerate(zip(RAYS,depth[snap])):
                yy=250+j*25
                text(d,(812,yy),f'{a:+3d}°',14)
                d.rounded_rectangle((876,yy+2,876+min(r,3.5)*80,yy+15),radius=3,fill=lerp_color(r))
                text(d,(1228,yy),f'{r:.2f}' if r<=3.5 else '>3.5',14,MUTED,anchor='ra')
                if active is not None and a==active:
                    d.rectangle((805,yy-2,1232,yy+20),outline=TEAL,width=2)
            if current:
                snd=(f"{active:+.0f}° • {current['cutoff_hz']:.0f} Hz cutoff"
                     if mode=='A_probe' and active is not None else
                     f"{current.get('pitch_hz',0):.0f} Hz • timed scan" if mode=='C_scan'
                     else 'Waiting for next sample')
            else:snd='Waiting for next sample'
        elif mode=='B_liquid':
            recent=events[np.searchsorted(ets,t-.08):np.searchsorted(ets,t,side='right')]
            counts={}
            for e in recent:
                key=e['sector_lo'];counts[key]=counts.get(key,0)+1
            for j,(lo,hi) in enumerate(zip(EDGES[:-1],EDGES[1:])):
                r,rho=sector[i,j]; a=(lo+hi)/2
                for angle in (lo,hi):
                    d.line((p,endpoint(i,angle,min(r,3.5))),fill='#b2c4cb',width=1)
                if rho>0:
                    dest=endpoint(i,a,r);d.line((p,dest),fill=lerp_color(r),width=2)
                    circle(d,dest,4+min(10,counts.get(int(lo),0)/5),fill=lerp_color(r))
                yy=254+j*30
                text(d,(811,yy),f'{lo:+d}…{hi:+d}°',14)
                d.rounded_rectangle((925,yy+1,925+210*rho,yy+15),radius=3,fill=lerp_color(r))
                text(d,(1228,yy),f'{r:.2f} m' if rho else 'No hit',14,MUTED,anchor='ra')
            snd=f'{len(recent)} bubbles in last 80 ms'
        elif mode=='D_click_pop':
            click=get_event(t,'click');snap=i if click is None else click['frame']
            pp=screen(poses[snap,:2])
            for a,r in zip(dense,echoes[snap]):
                target=endpoint(snap,a,min(3,r));d.line((pp,target),fill='#b3c5cc',width=1)
                if r<=3:circle(d,target,3,lerp_color(r))
            recent=events[np.searchsorted(ets,t-.08):np.searchsorted(ets,t,side='right')]
            # 30 elevations collapse to the same top-down ray: display one
            # marker per angle, not misleading overlapping 3D markers.
            by_angle={}
            for e in recent:
                if e['cue']=='pop':by_angle[e['azimuth_deg']]=e
            for a,e in by_angle.items():
                q=endpoint(e['frame'],a,e['horizontal_range_m']);circle(d,q,6,fill=AMBER)
            if click and t-click['time_s']<.12:circle(d,pp,22,outline=TEAL,width=3)
            for j,(az,dd) in enumerate(zip(dense,echoes[snap])):
                xx=813+j*13.7; ht=220*min(dd,3)/3
                d.rectangle((xx,509-ht,xx+9,509),fill=lerp_color(dd) if dd<=3 else GRID)
                if az in by_angle:d.rectangle((xx-1,509-ht,xx+10,509),outline=INK,width=2)
            text(d,(812,527),'Left',14,MUTED);text(d,(1228,527),'Right',14,MUTED,anchor='ra')
            snd=f"{sum(e['cue']=='pop' for e in recent)} returns in last 80 ms"
        else:
            f=[e for e in events if e['cue']=='flute' and e['frame']==i][0]
            a=f['path_angle_deg'];end=endpoint(i,a,min(f['range_m'],3.5))
            arrow(d,p,end,PURPLE,5)
            text(d,(812,265),f'Best local direction: {a:+.0f}°',25)
            text(d,(812,310),f'Flute bearing: {3*a:+.0f}°',20)
            text(d,(812,355),f'Best local clearance: {f["range_m"]:.2f} m',20)
            front=min(3.5,depth[i,5]); interval=np.interp(front,[1.5,2,3.5],[.5,1,2])
            text(d,(812,390),f'Forward clearance: {front:.2f} m',20)
            text(d,(812,425),f'Drop interval: {interval:.2f} s',20)
            text(d,(812,475),'No global goal or maze ID used',16,MUTED)
            snd='Flute / turn' if abs(a)>=10 else 'Intermittent water drop / forward'
        # Actual listener, not an interpolated unsounded pose.
        arrow(d,p,endpoint(i,0,.55),INK,4);circle(d,p,9,INK,'white',2)
        text(d,(811,603),snd,18)
        # status/time displayed outside data panel
        text(d,(1238,70),f'{t:04.1f} / {dur:.1f} s',18,MUTED,anchor='ra')
        d.rounded_rectangle((35,103,1245,108),radius=2,fill=GRID)
        d.rounded_rectangle((35,103,35+max(2,1210*t/dur),108),radius=2,fill=TEAL)
        if frame==60:img.save(OUT/(mode+'_preview.png'))
        buf=io.BytesIO();img.save(buf,format='PNG',compress_level=1)
        proc.stdin.write(buf.getvalue())
    proc.stdin.close()
    if proc.wait():raise RuntimeError('ffmpeg failed')
    print(path.name,flush=True)

if __name__=='__main__':
    poses,poly=read_replay()
    manifest=json.loads((OUT/'audio_manifest.json').read_text())
    import sys
    for mode in (sys.argv[1:] or MODES):render(mode,poses,poly,manifest)
