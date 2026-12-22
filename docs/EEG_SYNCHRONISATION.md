# EEG synchronisation using Lab Streaming Layer

## Setup

Install the `pylsl` optional dependency (included in requirements.txt).
Install LabRecorder separately and use the EEG vendor's supported LSL
bridge. AML does not acquire EEG or create XDF files. Configure
`config/lsl.json` (or the corresponding file in the study settings):
`enabled: true`, `required: true` for EEG visits. The default is off
for the behavioural pilot. Raw native WAV remains mandatory; waveform
LSL is deliberately unsupported (enabling it fails validation).
Choose the prefix and active streams before locking the visit.

```bash
python run.py lsl-check
python run.py lsl-test --duration 30
python run.py timing-test
python run.py --settings ../study pilot --participant P001 --sequence 0
```

The last command prepares masters and creates visit-specific outlets.
With required LSL the console asks the operator to start LabRecorder
and select the configured AML streams plus the EEG stream. Wait for
the outlets to have consumers before the session-start marker is emitted
(default timeout 120 s). Required consumer loss is checked at clock anchors
and invalidates the recording if observed. This is a consumer check, not proof that
LabRecorder is writing a usable XDF. Set LabRecorder's XDF output to the
visit's eeg/ directory; use recording-specific names on resume. Confirm
EEG channels, nominal rate, no drops and data storage separately. Stop
LabRecorder after session-end and inspect the XDF. An optional LSL
failure is recorded as a warning; required LSL failure blocks setup
or invalidates acquisition. Do not relabel native timestamps as EEG
timestamps if no LSL anchor exists.

## Streams (one parent-owned outlet per configured stream)

| Default name | Format / rate | Content |
|---|---|---|
| AML_Markers | string, irregular | JSON native event envelope |
| AML_Pose | double64, nominal 100 Hz | sequence, attempt_sequence, x_m, y_m, heading_rad, translation_command, turn_command, pose_revision, geometry_revision |
| AML_Input | string, irregular | source key state |
| AML_AudioEvents | string, irregular | scheduled events and delivered onsets |
| AML_AudioClock | string, irregular | callbacks and sample mapping |
| AML_SpatialObservations | string, optional irregular | exact rays grouped by snapshot |

Geometry/encoding changes use the marker stream. The raw pose stream
has recording and visit IDs in its XML metadata; use sequence and
attempt_sequence to join native records. Every JSON stream uses the
same event ID, sequence and lsl_time_s in native and LSL representations.
Streams use explicit source timestamps, not outlet push time; writer
arrival order can differ from timestamp order. Markers are not guaranteed
to arrive before the event they describe. Preserve XDF clock-offset
information and sort by corrected timestamp during offline alignment.

## Markers

| Code | Name |
|---:|---|
| 100 / 101 | session_start / session_end |
| 200 / 201 | trial_start / trial_end (planned step) |
| 202 / 203 | attempt_start / attempt_end (perceptual attempt) |
| 210 / 211 | ready_onset / ready_offset |
| 300 / 301 | spatial_onset / spatial_offset |
| 310 / 311 | scan_start / scan_end (first / last scheduled tone onset delivered) |
| 400 / 401 | response_window / response |
| 402 / 403 | response_cue_onset / response_cue_offset |
| 500 / 501 | movement_start / movement_stop (direction key edges) |
| 510 / 511 | contact_start (blocked bout) / contact_onset (submitted knock) |
| 520 / 521 / 522 | goal / goal_onset / goal_offset |
| 600 / 610 | map_switch / encoding_change |
| 700 / 701 | speech_onset / speech_offset |
| 900 / 901 | interrupted / audio_error |
| 0 | informational event, use event string |

Cue onset means first submitted stream sample, including configured
leading silence. The discrete scan-end marker denotes the final tone
onset, not the end of its acoustic envelope. Audio offset is estimated
end of the last submitted block; stream abort may discard pending
hardware buffers. Mapping perturbation code is reserved for a future
manipulation; the pilot does not change mappings.

## Clock mapping and hardware validation

The native writer brackets pylsl.local_clock() between two
perf_counter_ns() reads. It retains the bracket and midpoint, updates
anchors at the configured interval during activity, and maps a source
timestamp with the latest offset. No physiological or acoustic precision
is claimed by this procedure. PortAudio currentTime and
outputBufferDacTime are a separate clock pair; callback monotonic
timestamp plus their difference estimates DAC onset. Test timing on the
actual device using a physical audio loopback recorded with an EEG aux
channel or an independent calibrated acquisition device. See
TIMING_VALIDATION.md for the required checks.

References:
- LSL time synchronisation: https://labstreaminglayer.readthedocs.io/info/time_synchronization.html
- LabRecorder: https://github.com/labstreaminglayer/App-LabRecorder
- LSL project: https://github.com/sccn/labstreaminglayer
- XDF specification: https://github.com/sccn/xdf/wiki/Specifications
