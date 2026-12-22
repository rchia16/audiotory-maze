# L-maze auditory depth candidates — reconstruction notes
17 December 2026 • version 2 • synthetic demonstration, not participant data

## Shared geometry and signal path

All videos use the original L_000_r1, 1.849376 m corridor width, one
right-angle turn, and identical 33 off-centre position/heading samples from
auditory-maze-v0.1.zip. Poses held 350 ms (no invented head motion), with
120 ms final tail. Audio 11.67 s, video 351 frames at 30 fps (11.70 s).
Visual orientation rotated so initial heading is up; positive egocentric
azimuth is left. Depth is first intersection with polygon edges.
The display shows geometry sampled by the encoding, including snapshot
lag in the serial and click-pop encoders. This is an identical-path
passive replay, not an active navigation trial.

48 kHz stereo. A/B use measured KEMAR horizontal HRIRs linearly
interpolated between neighboring azimuths and convolved; see
build/data/ATTRIBUTION.md. These are not individualized HRTFs or room
impulse responses. C is diotic, D/E equal-power stereo pan.

Constant condition-specific gain calculated from a fixed 1 m reference
field (E alternates uniform and angled clearance to exercise both
carriers), reference RMS target −30 dBFS. No channelwise, framewise or
per-maze normalization, limiting, or imposed balance correction.
Equalizes numerical reference, NOT perceived loudness or cue
discriminability. Begin listening at comfortable low volume; actual
experimental headset requires SPL calibration.

## Ranked designs and source-to-implementation differences

### 1. Foveated active depth probe (A_probe)

EyeCane uses active narrow (<5°) range sampling and faster pulses for
nearer objects (https://doi.org/10.1371/journal.pone.0126307).
Maimon et al. (2024) compared ecologically aligned gain and high-frequency
attenuation against a learned swapped mapping for depth
(https://doi.org/10.1371/journal.pone.0310033; data
https://doi.org/10.17605/OSF.IO/7K26C). Their methods use low-pass cutoff
anchors 24 kHz, 5 kHz, 800 Hz and Q 1, 1, 0.7 with spoken labels;
this demo extracts the filtering principle, not original stimuli.
FAD/acoustic touch provides precedent for prioritising repeated central
object cues; the foveated field is proposed, not a validated protocol.

Implementation: 11 rays at 0, ±5, ±10, ±15, ±30, ±50 degrees. Slots
100 ms, centre every 300 ms, other slots cycle near and outer rays.
87 ms repeatable broadband noise (180–15,000 Hz), windowed.
For x=clip(d,0.4,3.5), interpolate log(fc) between (0.4,24000),
(1.95,5000), (3.5,800); fc capped below Nyquist (23,520 Hz);
Q linearly interpolated at same anchors; amplitude g=0.4/x.
KEMAR direction. Ranges beyond 3.5 m use far endpoint, not silence.
Distance anchors, interpolation, gain, schedule and carrier are project
choices, not validated Maimon or EyeCane parameters.
Future active scan control is possible; this video replays heading.

### 2. Sectorised liquid depth texture (B_liquid)

Spagnol et al. (2018), Blind wayfinding with physically-based liquid
sounds, Int. J. Human-Computer Studies 115, 9–19,
https://doi.org/10.1016/j.ijhcs.2018.02.002.
Manuscript: https://air.iuav.it/bitstream/11578/312818/1/IJHCS_2018.pdf
Original divides depth image into 3×5 sectors: obstacle density
determines bubble rate; mean obstacle depth determines bubble
depth/intensity; elevation determines bubble radius. Sound of Vision
evaluated audio-haptic spatial awareness
(https://pmc.ncbi.nlm.nih.gov/articles/PMC6133230/).

Implementation follows published bubble-model equations:
rho = fraction of horizontal 1° rays <=3.5 m; mean depth dbar of hits;
lambda = 500*rho^2 bubbles/s; Dmax = ((3.5-dbar)/3.5)^2.
Each bubble radius r ~ Uniform(0.001,0.005) m, D~Uniform(0,Dmax).
f0=3/r Hz; damping zeta=0.13/r+0.0072/r^1.5;
pressure model D*r^1.5*exp(-zeta*t)*sin(2*pi*f0*(t+0.5*s*t^2)),
where s=0.5*zeta for D>0.5 else zero (rising pitch).
Finite duration 7 damping time constants, 220 ms maximum.
Bernoulli p=lambda/48000, correcting the dimensionally inconsistent
literal probability printed in the manuscript; seed 20261217.
Each bubble spatialised at sector centre.

Adaptation: middle-elevation radius range only; nine sectors
[-60,-35,-20,-10,-5,+5,+10,+20,+35,+60] degrees rather than uniform
3×5. Angular hit fraction substitutes for in-range pixel fraction;
no vertical cues, original voice bank or camera. Update 2.86 Hz
because original replay, not live-device rate. Mathematical
reimplementation, not original executable or recordings. Original
wayfinding experiment: 14 blindfolded sighted participants; caution
about generalisation to BLV.

### 3. Serial depth-profile scan (C_scan)

Meijer (1992), An experimental system for auditory image
representations, https://doi.org/10.1109/10.121642. vOICe scans image
columns, vertical position → pitch, pixel intensity → amplitude.
Here only serial principle and logarithmic pitch range retained.

Freeze 11-ray snapshot every 0.5 s; left-to-right 20 ms windowed sines.
Onset within scan = 0.01+0.48*(50−az)/100 s.
Frequency = 500*10^(1−clip((d−0.4)/3.1,0,1)) Hz; near is high pitch.
Direction encoded by onset, not stereo; denser central rays.
Final incomplete sweep omitted. Pitch-depth and shortened-scan
parameters are proposed and untested, NOT the vOICe algorithm.

### 4. Stereosonic click-pop reconstruction (D_click_pop)

Massiceti, Hicks and van Rheede (2018), Stereosonic vision:
Exploring visual-to-auditory sensory substitution mappings in an
immersive virtual reality navigation paradigm,
https://doi.org/10.1371/journal.pone.0199389.
Reported 900 rays over 90°×90°, 3° increments, 1.75 s click cadence,
3 m limit, delayed stereo pops for distance. Published continuous
hum was faster than simulated echolocation in that study.
Original supplementary video https://www.youtube.com/watch?v=WFHEJ8pOego.

Implementation: 30×30 directions at ±43.5° horizontal and vertical,
extrude polygon as infinite-height walls, omit floor and ceiling.
Horizontal depth d at elevation el gives range d/cos(el), only if
<=3 m. Freeze scene at click. Delay 0.45 s/m; amplitude
0.35+0.65*(1−range/3); equal-power pan; 6 ms click and 55 ms
damped chirped pop. Delay, gain and carriers are explicitly chosen
estimates, not author-specified numerical curves/asset files.
Seven probe snapshots; all pops complete within clip.
Time-stretched coded depth display, NOT natural echolocation, wave
propagation or binaural room impulse response. The review's proposed
physical room-echo variant remains a separate future condition
requiring room height, materials and source/receiver impulse response.

### Control. Traversable path (E_path_control)

Hu et al. (2020), A Comparative Study in Real-Time Scene Sonification
for Visually Impaired People, https://doi.org/10.3390/s20113222,
Section 3.4 and Table 3. Local direction determined by peak of
seven-point-smoothed clearance; flute indicates turn, water-drop
tempo forward clearance when heading is near that direction.

59 horizontal rays (-29..+29°), capped 3.5 m, seven-point moving mean,
ties choose closest forward. 2D surrogate for RGB-D traversable ground
curve, not global destination or path planner. With local best angle a:
flute azimuth=3*a, pitch=440*2^(abs(a)/30) Hz, gain dB interpolated
at (-30,0),(-10,-20),(-5,-70),(5,-70),(10,-20),(30,0).
Drop gain interpolated at (-10,-70),(-5,0),(5,0),(10,-70) dB;
only if abs(a)<10°. Inter-onset interval interpolated at
(1.5m,0.5s), (2m,1s), (3.5m,2s), held at endpoints.
Synthesized flute-like harmonics and droplet-like glides, not authors'
recordings. High-level action comparator, not full spatial map;
not a safety indicator for real-world mobility.

## Quality assurance / reproducibility

- Original recorded uncensored left/front/right ranges agree with
  re-cast geometry within floating-point error.
- Masters are PCM 24-bit stereo 48 kHz; MP4 H.264 1280×720 at 30 fps
  with AAC stereo 48 kHz, nominal 320 kb/s.
- Verification checks left/right KEMAR orientation at ±90°, no clipping,
  video/audio durations within one frame, zero measured sample lag
  between decoded AAC and PCM.
- Numerical reference does not match perceived loudness, complexity,
  information capacity or usability. D is quieter because sparse returns.
- Event JSON stores onsets, pose index, range, angle, carrier parameters,
  and duration before reference gain in audio_manifest.json.
- All sounds synthetic, not author-supplied stimuli or exact complete
  system reproductions; candidates for accessible co-design and
  psychophysical screening, not validated in BLV.

## Running the code

Python 3.10+ with numpy, scipy, Pillow, ffmpeg/ffprobe on PATH.
From extracted archive root:

    python build/render_candidates.py
    python build/render_video.py
    python build/verify.py

Use render_video.py A_probe (etc.) for individual clips.
Archive includes all master WAVs, events, geometry, measured horizontal
HRIRs, QA and gain manifests; MP4s separately supplied.
build/read_hrir.py is optional original SOFA extraction utility;
the included KEMAR NPZ is sufficient to render.
