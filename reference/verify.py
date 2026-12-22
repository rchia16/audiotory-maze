"""Verify geometry, audio metadata and AAC synchronization for each demo."""
import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np
from scipy.signal import correlate
from render_candidates import read_replay,raycast,MODES,OUT,DATA,FS,DT,TAIL

poses,poly=read_replay()
assert len(poses)==33
import csv
with (DATA/'replay.csv').open() as f:
    rows=list(csv.DictReader(f))
computed=np.stack([raycast(p,[90,0,-90],poly) for p in poses])
recorded=np.array([[float(r[k]) for k in
    ('left_range_m','front_range_m','right_range_m')] for r in rows])
# Recorded original range values can be censored; compare uncensored.
valid=np.array([[not int(r[k]) for k in
    ('left_censored','front_censored','right_censored')] for r in rows])
err=float(np.max(abs(computed[valid]-recorded[valid])))
assert err<1e-6,(err,computed[valid],recorded[valid])
hrir=np.load(DATA/'kemar.npz'); az=hrir['azimuth']; h=hrir['hrir']
left=np.sqrt(np.sum(h[np.argmin(abs(az-90))]**2,axis=-1))
right=np.sqrt(np.sum(h[np.argmin(abs(az-270))]**2,axis=-1))
assert left[0]>left[1] and right[1]>right[0],(left,right)
report={'geometry_max_abs_range_error_m':err,'pose_count':len(poses),
        'pose_interval_s':DT,'audio_duration_s':len(poses)*DT+TAIL,
        '90deg_left_hrir_rms':left.tolist(),
        '90deg_right_hrir_rms':right.tolist(),'videos':{}}
def decode(path):
    a=subprocess.check_output(['ffmpeg','-v','error','-i',str(path),
         '-map','0:a:0','-f','f32le','-ac','2','-ar',str(FS),'pipe:1'])
    return np.frombuffer(a,dtype=np.float32).reshape(-1,2)
for mode in MODES:
    base=OUT/mode;wav=decode(base.with_suffix('.wav'))
    mp4=decode(base.with_suffix('.mp4'))
    n=len(wav)
    a=wav[:,0];b=mp4[:n,0]
    corr=correlate(b,a,mode='full',method='fft')
    center=len(a)-1; window=2400
    lag=int(np.argmax(corr[center-window:center+window+1])-window)
    assert abs(lag)<=1, (mode, lag)
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error',
       '-show_streams','-show_format','-of','json',str(base.with_suffix('.mp4'))]))
    vid=next(x for x in probe['streams'] if x['codec_type']=='video')
    audio=next(x for x in probe['streams'] if x['codec_type']=='audio')
    assert (vid['width'],vid['height'],audio['channels'],int(audio['sample_rate']))==(1280,720,2,48000)
    assert vid['r_frame_rate']=='30/1'
    assert abs(float(vid['duration'])-float(audio['duration']))<=1/30+1e-3
    assert np.max(np.abs(wav))<.75
    report['videos'][mode]={'video_seconds':float(vid['duration']),
        'audio_seconds':float(audio['duration']),'video_frames':int(vid['nb_frames']),
        'audio_channels':audio['channels'],'audio_sample_rate_hz':int(audio['sample_rate']),
        'wav_peak_dbfs':float(20*np.log10(abs(wav).max())),
        'wav_rms_dbfs':float(20*np.log10(np.sqrt(np.mean(wav**2)))),
        'aac_waveform_correlation':float(np.corrcoef(a,b)[0,1]),
        'aac_lag_samples':lag}
(OUT/'verification.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
