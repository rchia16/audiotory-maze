"""Generate investigator-only concatenated video previews."""
from pathlib import Path
import subprocess
import tempfile
from config import MODES
from demonstrations import MEDIA

def concat(paths,output):
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/"files.txt"
        f.write_text("".join("file '%s'\n"%p.resolve() for p in paths))
        subprocess.run(["ffmpeg","-v","error","-y","-f","concat","-safe","0",
            "-i",str(f),"-c","copy","-movflags","+faststart",str(output)],
            check=True)

def render(out):
    out=Path(out)
    out.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as d:
        centre=Path(d)/"centre.mp4"
        subprocess.run(["ffmpeg","-v","error","-y","-i",
            str(MEDIA/"C_scan/L_maze.mp4"),"-vf",
            "drawtext=text='C0\\: identical channels':x=786:y=467:"
            "fontsize=24:fontcolor=white","-c:v","libx264","-threads","2",
            "-preset","ultrafast","-crf","19","-c:a","copy",str(centre)],
            check=True)
        concat([centre,*[MEDIA/("C_scan_"+v)/"L_maze.mp4"
               for v in ("pan","hrtf")]],out/"scan_comparison.mp4")
    concat([MEDIA/"boundary_contact"/m/"L_maze.mp4" for m in MODES],
           out/"boundary_contact.mp4")

if __name__=="__main__":
    import sys
    render(sys.argv[1])
