"""Bounded PortAudio transport and a deterministic, device-free test clock."""

import time
from collections import deque
from queue import Empty, Queue

import numpy as np

from audio_recorder import AudioSegment, clock_fields

from .stimuli import FS, N


class StopVisit(Exception):
    pass


class Keypad:
    def __init__(self, recorder):
        import tkinter as tk

        self.rec = recorder
        self.root = tk.Tk()
        self.root.title("AudioMaze")
        self.root.geometry("480x240")
        self.root.configure(background="black")
        self.events = []
        self.stop = False
        self.root.bind("<KeyPress>", lambda e: self.edge(e, True))
        self.root.bind("<KeyRelease>", lambda e: self.edge(e, False))
        self.root.protocol("WM_DELETE_WINDOW", self.abort)
        self.root.bind("<FocusOut>", lambda e: self.edge(None, False))
        self.root.focus_force()

    def abort(self):
        self.stop = True

    def edge(self, e, down):
        ns = time.perf_counter_ns()
        key = e.keysym.lower() if e else "focus_loss"
        self.rec.record("input", "key", monotonic_ns=ns, key=key, down=down)
        self.events.append((ns, key, down))
        if key == "escape":
            self.stop = True

    def poll(self):
        self.root.update()
        if self.stop:
            raise StopVisit()

    def wait(self, allowed, deadline=None):
        while deadline is None or time.perf_counter_ns() <= deadline:
            self.poll()
            while self.events:
                ns, key, down = self.events.pop(0)
                if (
                    down
                    and key in allowed
                    and (deadline is None or ns <= deadline)
                ):
                    return key, ns
            time.sleep(0.002)
        return None, None


class Player:
    """One gapless stream per trial. Render, record and poll outside callback."""

    def __init__(self, rec, folder, gain, keys=None, device=None):
        self.rec, self.folder = rec, folder
        self.gain, self.keys, self.device = gain, keys, device
        self.virtual_ns = time.perf_counter_ns()

    def play(self, parts, tick=None):
        # parts: (kind, number of blocks, producer, optional static trace).
        segments = []
        queue = Queue(2)
        sent = deque()
        stream = None
        error = None
        complete = False
        total = sum(count for _, count, _, _ in parts)
        if self.keys:
            import sounddevice as sd

            def callback(out, frames, clock, status):
                stamp = clock_fields(clock, status)
                try:
                    item = queue.get_nowait()
                except Empty:
                    out.fill(0)
                    sent.append(None)
                    raise sd.CallbackAbort
                out[:] = item[0]
                sent.append((item, stamp))
                if item[-1]:
                    raise sd.CallbackStop

            stream = sd.OutputStream(
                device=self.device,
                samplerate=FS,
                channels=2,
                dtype="float32",
                blocksize=N,
                callback=callback,
            )
        try:
            for kind, count, _, trace in parts:
                segment = AudioSegment(
                    self.rec, self.folder, kind, FS, gain=self.gain
                )
                if trace:
                    segment.static_trace = {
                        r["source_sample"]: r for r in trace
                    }
                segments.append(segment)

            def produce():
                index = 0
                for seg, (_, count, block, _) in zip(segments, parts):
                    for i in range(count):
                        audio, info = block(i)
                        audio = np.asarray(audio * self.gain, dtype="f")
                        if (
                            not np.isfinite(audio).all()
                            or abs(audio).max() > 0.95
                        ):
                            raise ValueError("Invalid output level")
                        index += 1
                        yield audio, info, seg, i * N, index == total

            source = produce()
            delivered = prepared = 0
            started = False
            while delivered < total:
                if self.keys:
                    self.keys.poll()
                while sent:
                    entry = sent.popleft()
                    if entry is None:
                        raise RuntimeError("Output queue dropout")
                    (audio, info, seg, sample, _), stamp = entry
                    ns = stamp["estimated_dac_monotonic_ns"]
                    seg.write(
                        audio,
                        dict(info, **stamp, frames=N, delivered_sample=sample),
                    )
                    if ns is None or stamp["portaudio_status"]:
                        raise RuntimeError("Invalid playback clock or status")
                    delivered += 1
                if tick:
                    tick(
                        segments,
                        time.perf_counter_ns() if stream else self.virtual_ns,
                    )
                if prepared < total and not queue.full():
                    item = next(source)
                    prepared += 1
                    if stream:
                        queue.put_nowait(item)
                        if not started and prepared == min(2, total):
                            stream.start()
                            started = True
                    else:
                        sent.append(
                            (
                                item,
                                dict(
                                    callback_monotonic_ns=self.virtual_ns,
                                    estimated_dac_monotonic_ns=self.virtual_ns,
                                    portaudio_status="",
                                    simulated=True,
                                ),
                            )
                        )
                        self.virtual_ns += 50_000_000
                elif stream and delivered < total:
                    if not stream.active and not sent:
                        raise RuntimeError("PortAudio stopped early")
                    time.sleep(0.002)
            if stream:
                while (
                    stream.active or time.perf_counter_ns() < segments[-1].last
                ):
                    self.keys.poll()
                    if tick:
                        tick(segments, time.perf_counter_ns())
                    time.sleep(0.002)
            complete = True
            return segments
        except StopVisit:
            raise
        except Exception as exc:
            error = repr(exc)
            raise
        finally:
            if stream:
                if not complete:
                    stream.abort()
                stream.close()
            for seg in segments:
                seg.close(not complete, error)


def static(kind, audio, trace=None):
    if len(audio) % N:
        raise ValueError("Incomplete block")
    return (
        kind,
        len(audio) // N,
        lambda i: (audio[i * N : (i + 1) * N], {}),
        trace,
    )
