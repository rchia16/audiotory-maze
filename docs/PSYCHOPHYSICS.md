# Geometry, trial generation and acoustic checks

The listener faces +x at (0,0). Positive y points to the listener's
left. All units are metres except the angular opening extent in degrees.
Only the ray callback is supplied to the unchanged identity encoder.
The observer is stationary. Tasks use two possible responses.

| Task | Standard levels | Geometry and answer |
|---|---|---|
| side | 0.40, 0.25, 0.10 | Move the midline of a 2 m corridor by the specified magnitude. Choose nearer wall. |
| width | 1.00, 0.60, 0.30 | Compare widths c ± difference/2 at constant 5 m forward clearance. Choose wider interval. |
| depth | 1.00, 0.60, 0.30 | Compare frontal radii c ± difference/2. Choose nearer interval. |
| opening | 30, 20, 10 | Mirror an opening with inner edge 11° from centre, wall plane x=2, recess to x=4. Choose side of opening. |

Level indices specify order in the JSON. Labels easy to hard are
hypotheses. Generate an even number R of repetitions per level.
The scored count equals R times [4(side levels + width levels) +
5(depth levels + opening levels)]. R=2 gives 108. Each level balances
answers 1 and 2. A paired trial shares the same seed across intervals.
Reference centres alternate with (zero-based level + floor(rep/2))
modulo the number of centres. Default width centres are 1.85, 2.15.
Depth centres are 2.10, 2.30. At R=2 there is one centre per level,
so level and reference are partially confounded. Use four repetitions
to cross both centres within each level. Avoid interpreting a fitted
slope from the feasibility screen.

A flat end wall initially produced identical steering cues at different
depths. The final depth surface is the front half of an ellipse with
fixed lateral radius 1.35, sampled at one-degree increments. Its
forward radius varies within [1.5,3] so E stays aligned and drop
intervals can differ. Shape curvature co-varies with depth. E therefore
provides restricted forward clearance information. An initial narrow
opening between scan bearings also produced identical C stimuli.
The revised aperture spans 15° eccentricity at all default extents.
These changes modify task geometry while leaving synthesis unchanged.
Side and width are omitted for E. The opening is a local recess and
does not establish passage to a distant goal.

For each task, level and reference pair, render the two alternative
scenes using matched seeds 53, 77 and 95. Inspect exact equality,
silence, digital RMS per scene, RMS difference, finite samples, peak
and clipping. The validator flags equality or silence and stops on
clipping or invalid geometry. The actual session also pre-renders
its own seeded waveforms. These checks detect gross failures only.
Inspect large level differences, temporal cues, sensor saturation
and salience by ear. A nonzero difference need not be audible.
The validator does not estimate human thresholds or equalise loudness.
In E, pitch, gain and pan vary with direction. The smallest opening
can yield the most audible flute. Do not assume monotonically
increasing difficulty without human results.

Intervals are configured in 50 ms increments, at least 1.75 seconds.
Default 3.5 s supports two D snapshots and seven C sweeps. C's final
20 ms tone starts at 3.49 s and its last 10 ms are truncated at the
window boundary. The same fixed cutoff applies to other sound tails.
The 0.5 s silence separates two intervals. The uniform jitter of
0.75–1.25 s follows scored responses before the next spoken prompt.
RT is measured from the host request for the response tone. Actual
sound onset requires loopback. Decisions can begin well before this
request. Check latency and keyboard auto-repeat on the target device.

The data record can support a later psychophysical design. Prior work
on interval bias (Yeshurun et al., 2008, doi:10.1016/j.visres.2008.05.008)
motivates checking order. Wichmann and Hill (2001,
doi:10.3758/BF03194544) discuss fitting and sampling considerations.
Neither validates this pilot dose or auditory geometry.
