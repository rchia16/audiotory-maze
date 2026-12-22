# Demonstration library 0.4.1

Use python run.py demo --protocol C --scene brief. The five pilot clips use 600 poses at 50 ms intervals. Each has three ten-second segments for the approach, lateral movement and opening. The remaining 35 standard clips and 16 alternate scan clips are optional. Five additional L-maze contact clips show blocked motion. Pilot narration follows questionnaire.py. The following longer descriptions belong to the original investigator library. See PILOT.md for the visit.

## What participants hear

### A | Depth probe 

Listen for short pulses. A brighter, louder pulse means a nearer surface. A muffled, quieter pulse means more distance. The apparent sound direction tells you where the surface was sampled. Straight ahead is checked most often. Turn slowly to compare a wall with an opening.

### B | Liquid texture 

Compare the bubbles on your left and right. Stronger bubbles generally mean closer surfaces. More frequent bubbles mean more of that region is within sensing range. Listen to the whole texture. Turn slowly and compare both sides. Quiet areas can be beyond range.

### C | Left-to-right scan 

A new sweep begins every half second. By default (C1), the sound sweeps from left ear to right ear. Timing and stereo position convey direction. The start is left, the middle is straight ahead, and the end is right. High pitch means near. Low pitch means far. High, low, high can mean walls to either side with more space ahead. Listen for several sweeps before moving.

### D | Click and return 

Each click takes a snapshot. Early pops mean nearby surfaces, later pops mean more distance. Listen for which ear hears the stronger return. Many pops may overlap. Surfaces beyond three metres give no return. Pause after turning and listen for the next click.

### E | Local path guidance 

Turn towards the flute to explore locally open space. The side tells you which way to turn. Higher pitch means a larger angle. The flute fades as you line up. Listen for water drops when nearly aligned. Faster drops mean less room straight ahead. Slower drops mean more room. A quiet flute does not mean you reached the goal. This cue cannot plan a route or guarantee a clear passage.

## How to read the visualisation

Orange represents near range and blue far range. The scale saturates at
0.4 and 3.5 m. Green marks the current listener and local steering arrow.
The listener can move between sensing and playback. Active rays remain
attached to the sampled pose. Silence or a quiet cue does not establish
that passage is safe. This software is for virtual research tasks only.

| Protocol | Audio and visual link |
|---|---|
| A | At each 100 ms slot, show the sampled bearing to the wall. Label raw range and the inverse-distance gain. Brightness also follows the low-pass cutoff. |
| B | Sector edges and central spokes end at the sector mean in-range distance. They need not hit the actual wall at their endpoints. Bars show bubble onsets per frame, capped at ten. Rate depends on coverage and strength on proximity. |
| C | Each 500 ms snapshot schedules 11 tones. Early is left, late is right. C1 pans between ears; C0 is identical in both ears; C2 uses KEMAR filters. The active bearing marker and tone pitch follow actual sample order. The panel shows raw range even where pitch saturates. |
| D | A ring marks the click. Projected rays flash as returns arrive. Multiple elevations at one bearing can overlap. The latest displayed return reports slant distance. The 450 ms/m delay is an artificial mapping. |
| E | The green arrow shows the selected local bearing, capped at 3.5 m. The drop ray shows forward range when a drop sounds. The displayed angle is geometric. Audio panning uses three times that angle. The arrow can persist when the flute is very quiet. |

E samples a restricted forward field of ±29 degrees. It selects the
largest seven-ray smoothed clearance, with a preference for smaller
absolute angles on ties. It has no route planner or goal input.
A wall can cause an oblique steering suggestion. The flute's pitch
rises with absolute steering angle and gain drops near alignment.
Drops are gated below 10 degrees. Their interval is 0.5 s at or below
1.5 m, 1 s at 2 m and 2 s at or beyond 3.5 m, interpolated in between.
Compare navigation and transfer with E as an action-oriented control.
Its drops also communicate forward distance. Treat the amount of
spatial information as a confound in mechanistic comparisons.


## Alternate scan and contact videos (v0.4.1)

C0 (`media/C_scan/`) is the preserved original centred scan. C1
(`media/C_scan_pan/`) is the default; C2 (`media/C_scan_hrtf/`)
uses generic KEMAR filters. Each has the same eight trajectories.
New videos label the active scan spatialisation. C0's historical
overlay is unchanged. The three conditions differ in the stereo
rendering, not which depth ray is sampled or in tone pitch/schedule.

`media/boundary_contact/{protocol}/L_maze.mp4` uses the original
L_000 geometry with an identical simulated blocked-forward, release,
retry, rotate and continue sequence. The red ring appears on the first
video frame overlapping the knock; the label identifies blocked motion,
not a spatialised location. Geometry and contact state are produced by
the navigation and mixer code, not manually assigned animation.
Each contains two knocks, with the underlying spatial encoder running.
Each folder includes full WAV, event list, simulated trajectory and
contact log; manifests contain hashes. The standalone knock waveform
is `media/boundary_contact/knock.wav`. See `contact_demo.py` for
regeneration. Videos are investigator teaching material, not mandatory
additional exposure for the participant.

Combined investigator previews are in media/comparison/. Run
`python comparison_demo.py demonstrations/media/comparison` to recreate
using FFmpeg with drawtext. The original C0 clip is labelled in the
combined preview without modifying its archived master. Individual
clips include depth-ray events; use the individual WAVs for analysis.
