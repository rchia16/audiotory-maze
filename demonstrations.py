"""Fixed instructional scenes. Never loaded into experimental map bank."""
import csv
import json
import math
from config import ROOT, MODES, save_json
from maze import load_maps, Pose

BASE=ROOT/"demonstrations"
MEDIA=BASE/"media"
MAP=ROOT/"maps/demonstration_maps.json"
SCAN_MODES=("centre","pan","hrtf")

def demo_key(mode, spatialisation="pan"):
    if mode=="C_scan" and spatialisation!="centre":
        return mode+"_"+spatialisation
    return mode

def demo_spatialisation(cfg):
    return cfg["C_scan"].get("spatialisation","centre")

SCAN_GUIDES={
    "centre":"Both ears hear the same tones. Timing indicates direction.",
    "pan":"The sound moves from left ear to right ear as the scan proceeds. The start is left, the middle ahead, and the end right.",
    "hrtf":"The sound is filtered to approximate the sampled bearing using generic head-related filters. The start is left, the middle ahead, and the end right. Apparent direction varies by listener."
}

SCENES=("boundary_distance","corridor_width","lateral_position",
        "doorway","turning","obstacle","L_maze","brief")
TITLES=("Depth probe","Liquid texture","Left-to-right scan",
        "Click and return","Local path guidance")
GUIDES=[
"Listen for short pulses. A brighter, louder pulse means a nearer surface. A muffled, quieter pulse means more distance. The apparent sound direction tells you where the surface was sampled. Straight ahead is checked most often. Turn slowly to compare a wall with an opening.",
"Compare the bubbles on your left and right. Stronger bubbles generally mean closer surfaces. More frequent bubbles mean more of that region is within sensing range. Listen to the whole texture. Turn slowly and compare both sides. Quiet areas can be beyond range.",
"A new sweep begins every half second. Both ears hear the same tones. Timing tells you direction. The start is left, the middle is straight ahead, and the end is right. High pitch means near. Low pitch means far. High, low, high can mean walls to either side with more space ahead. Listen for several sweeps before moving.",
"Each click takes a snapshot. Early pops mean nearby surfaces, later pops mean more distance. Listen for which ear hears the stronger return. Many pops may overlap. Surfaces beyond three metres give no return. Pause after turning and listen for the next click.",
"Turn towards the flute to explore locally open space. The side tells you which way to turn. Higher pitch means a larger angle. The flute fades as you line up. Listen for water drops when nearly aligned. Faster drops mean less room straight ahead. Slower drops mean more room. A quiet flute does not mean you reached the goal. This cue cannot plan a route or guarantee a clear passage."]
CAPTIONS=[
"Brighter and louder means closer. The centre is sampled more often.",
"Strength follows proximity. Bubble rate follows the fraction in range.",
"Early tones represent left, late tones right. Higher pitch means nearer.",
"Early returns mean nearby surfaces. Each click captures a new scene.",
"Turn towards the flute. Faster drops mean less room straight ahead."]
SCENE_TEXT=[
"Approach the end wall from three metres to half a metre.",
"Compare narrow, medium and wide corridors from the centre.",
"Move from the centre towards the left wall, then towards the right.",
"Compare three openings at the same distance, from narrow to wide.",
"Compare three right turns of increasing angle, then face each exit.",
"Compare a clear corridor, a central obstacle, then a clear corridor.",
"Follow the first corridor, turn right and approach the end wall.",
"Approach the wall, shift left, then explore an opening."]

def load_demonstration_catalog():
    return json.loads((BASE/"catalog.json").read_text())

def get_protocol_description(mode, spatialisation="pan"):
    key=demo_key(mode,spatialisation)
    return (BASE/"instructions"/(key+".md")).read_text().strip()

def build_demo_scenario(scene):
    maps=load_maps([MAP])
    with (BASE/"trajectories"/(scene+".csv")).open() as f:
        rows=[(maps[r["map"]],Pose(*map(float,(r["x"],r["y"],r["heading"]))))
              for r in csv.DictReader(f)]
    for m,p in rows:
        if not m.valid([p.x,p.y],.15):
            raise ValueError((scene,m.id,p))
    return rows

def generate_demo_trajectory():
    specs=[]
    def add(name,poly,center,obs=()):
        specs.append(dict(maze_id=name,polygon=poly,centerline=center,
                          obstacles=obs))
    for i,w in enumerate((.6,1,1.5,1)):
        obs=[[[4,-.35],[4.5,-.35],[4.5,.35],[4,.35]]] if i==3 else []
        add("hall"+str(i),[[0,-w],[6,-w],[6,w],[0,w]],[[0,0],[6,0]],obs)
    for i,w in enumerate((.4,.6,.8)):
        add("door"+str(i),[[0,-1.5],[3,-1.5],[3,-w],[3.2,-w],
            [3.2,-1.5],[6,-1.5],[6,1.5],[3.2,1.5],[3.2,w],
            [3,w],[3,1.5],[0,1.5]],[[0,0],[6,0]])
    for i,deg in enumerate((45,90,135)):
        a=math.radians(deg)
        x,y=4+4*math.cos(a),-4*math.sin(a)
        def side(w):
            return [[0,w],[4+w*math.tan(a/2),w],
                    [x+w*math.sin(a),y+w*math.cos(a)]]
        add("bend"+str(i),side(-.7)+side(.7)[::-1],[[0,0],[4,0],[x,y]])
    from maze import load_maps
    orig=load_maps()["L_000"]
    specs.append(orig.spec)
    save_json(MAP,specs)
    import numpy as np
    with (ROOT/"examples/replay.csv").open() as f:
        ref=np.array([[float(r[k]) for k in ("x_m","y_m","heading_rad")]
                      for r in csv.DictReader(f)])
    ref[:,2]=np.unwrap(ref[:,2])
    for scene in SCENES:
        with (BASE/"trajectories"/(scene+".csv")).open("w") as f:
            writer=csv.writer(f)
            writer.writerow(["sample","map","x","y","heading"])
            if scene=="brief":
                for j in range(600):
                    t=j/20
                    if t<10:
                        pose=["hall1",3+.23*t,0,0]
                    elif t<20:
                        pose=["hall1",3,.4*min(1,(t-10)/6),0]
                    else:
                        pose=["door1",1.25+.16*(t-20),0,.4*max(0,1-(t-20)/6)]
                    writer.writerow([2400*j,*pose])
                continue
            for j in range(900 if scene=="L_maze" else 210):
                k=j//70
                u=min(1,max(0,(j%70-12)/45))
                if scene=="L_maze":
                    pose=["L_000",*[np.interp(j/899*32,range(33),v)
                                     for v in ref.T]]
                else:
                    pose=dict(boundary_distance=["hall1",np.interp(j,
                        [0,65,130,209],[3,4,5,5.5]),0,0],
                        corridor_width=["hall"+str(k),2,0,0],
                        lateral_position=["hall1",2,np.interp(j,
                            [0,50,95,170,209],[0,0,.3,-.3,-.3]),0],
                        doorway=["door"+str(k),1.5,0,0],
                        turning=["bend"+str(k),4,0,-(k+1)*math.pi/4*u],
                        obstacle=["hall3" if k==1 else "hall1",2,0,0])[scene]
                writer.writerow([2400*j,*pose])
        build_demo_scenario(scene)

if __name__=="__main__":
    generate_demo_trajectory()
    for mode,guide in zip(MODES,GUIDES):
        (BASE/"instructions"/(mode+".md")).write_text(guide+"\n")
    save_json(BASE/"catalog.json",dict(protocols=dict(zip(MODES,TITLES)),
              scenarios=dict(zip(SCENES,SCENE_TEXT))))

PROMPTS=dict(zip(SCENES,SCENE_TEXT))
PROMPTS.update({
    "controls":"Space starts each trial after the ready sound. Use up and down to move forward and back. Left and right turn. Escape stops the trial. In smooth mode hold and release. In discrete mode tap once per step. Listen for ready, then the rising goal chime.",
    "guided":"Guided practice. Face forward. Move through the narrow opening. Pause and turn to compare both walls. Return to face down the corridor and continue to the end.",
    "independent":"Independent practice. Find the end of the corridor. Explore the corner using the sound.",
    "next":"Press space for the next example, R to repeat, or escape to stop.",
    "done":"Demonstrations complete.",
    "limit":"Replay limit reached. Press space to continue.",
    "question":"Which sound indicates a nearer surface ahead? Press one for the first answer, or two for the second.",
    "A_probe":"One, a brighter and louder pulse. Two, a muffled and quieter pulse.",
    "B_liquid":"One, weaker bubbles. Two, stronger bubbles, given the same surface coverage.",
    "C_scan":"One, lower pitch. Two, higher pitch.",
    "D_click_pop":"One, earlier pops. Two, later pops.",
    "E_path_control":"One, slower water drops. Two, faster water drops.",
    "correct":"Correct.",
    "again":"Review the explanation with the investigator before continuing."})

def narrate():
    from pathlib import Path
    from speech_audio import Readout, render_readouts

    shared = Path("spoken")
    readouts = [Readout(value, shared / f"{key}.wav", shared / f"{key}.txt")
                for key, value in PROMPTS.items()]
    for key in (*MODES, "C_scan_pan", "C_scan_hrtf"):
        script = BASE / "instructions" / f"{key}.md"
        readouts.append(Readout(script.read_text(encoding="utf-8"),
                                Path(key) / "introduction.wav"))
    return render_readouts(MEDIA, readouts, shared / "speech_manifest.json")
