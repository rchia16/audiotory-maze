"""Run from repository root with PYTHONPATH=. and the v0.3.0 Git tag."""
import subprocess
import types
import wave
from demo_events import *

original=types.ModuleType("original")
exec(subprocess.check_output(["git","show","v0.3.0:sound_design.py"]),
     original.__dict__)
cfg=load_config()
cfg["C_scan"]["spatialisation"]="centre"
for mode in MODES:
 for scene in SCENES:
  enc=original.Encoder(cfg,mode,3110+SCENES.index(scene))
  with wave.open(str(MEDIA/mode/(scene+'.wav'))) as w:
   for m,p in build_demo_scenario(scene):
    y,b=enc.render(lambda a:m.raycast(p,a))
    assert w.readframes(2400)==pcm24(y)
  print(mode,scene,'PCM24 identical',flush=True)
