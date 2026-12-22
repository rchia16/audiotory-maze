# Verification of v0.4.2

See [RELEASE_VALIDATION_v0.4.2.md](RELEASE_VALIDATION_v0.4.2.md) for the
current release gates and logs. The following is the historical v0.4.1
verification record.

# Verification of v0.4.1

Run `python -m pytest -q` and `python run.py demo-check` after
extraction. The release passed 51 software tests (one third-party
pytest deprecation warning), including the prior 45 and six additional
tests: hold/retry/cooldown, discrete/disabled/censoring, stereo knock
headroom and carryover, scan orientation/timing/C0 exact waveform,
callback mixing across underrun with exact PCM reconstruction, and
actual L-maze geometry for contact demonstrations. The existing
140-step mocked visit and configuration/recovery tests also passed.
No participant data are included.

The 40 original spatial WAV masters exactly match the v0.4.0 archive.
Original demo manifests now point to immutable copies of original
sound design source and configuration. 16 new scan clips (eight each
for C1/C2) passed exact frame-count versus samples and stereo 48 kHz
container checks. Five contact clips (two contacts each) had matching
frame counts, no renderer clipping, and maximum absolute sample
amplitudes A=.391, B=.277, C1=.203, D=.262, E=.237. The isolated
knock peaked at .18 FS; RMS .0350 FS (about -29.1 dBFS) over 100 ms
at output gain 1. At .5 the waveform is 6.02 dB quieter digitally.
These are not physical SPL or evidence of noticeability.

C0/C1/C2 each passed 12 task-level conditions, each evaluated at
three seeds (108 comparisons across scan renderers). See
examples/qc_C_scan_*_v041.json. The default full stimulus validation also passed all 54 task-level
conditions at three seeds (162 comparisons), see
examples/qc_default_v041.json. Prior QC files are historical. A/B/D/E
encoder branches and original stationary stimuli are unchanged. These tests do not
establish human discriminability or comparable subjective loudness.
A separate combined scan video lasts 135 s; contact preview 53.5 s.
Individual clips and PCM masters are preferred for sample precision.

The previous v0.4.0 reports and synthetic data are historical;
their study hashes and centre-scan settings should not be interpreted
as v0.4.1 data. Re-run stimulus validation after changes. Before use,
verify installation, headphone physical SPL, stereo channel order,
actual acoustic latency and timing, collision detection, knock
audibility in each protocol, fatigue, keyboard focus and accessible
operation. No physical audio device, display, participant, EEG or MRI
was available for validation in this workspace. No EEG acquisition
or physical clock synchronisation is implemented. Do not interpret
digital audio output as guaranteed heard sound.
