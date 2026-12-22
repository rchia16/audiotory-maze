"""Questions and speech assets for supervised keyboard testing."""
from pathlib import Path

from config import MODES
from demonstrations import MEDIA, SCAN_GUIDES

SPEECH=MEDIA/"pilot"
PROMPTS=dict(
    nav_cues="Listen for the ready sound, then the rising success chime.",
    contact_cue="A short knock means your movement was blocked. Release the movement key, turn or move away. The knock is not a direction cue.",
    side="Which wall is closer? Left or right?",
    width="Which corridor is wider? First or second?",
    depth="Which surface is closer? First or second?",
    opening="Which side has the opening? Left or right?",
    controls="Left and right keys mean left and right, or first and second. After the ready sound, press space to begin. Wait for the response tone before answering. Escape stops the session.",
    intro="Approach a wall. Shift left. Then explore an opening.",
    replay="Space to continue. R to repeat once.",
    again="Practice only. Listen to the explanation again.",
    correct="Correct.",one="The answer was left.",two="The answer was right.",
    scale="Use keys one to seven. One means very low and seven means very high.",
    ease="How easy were the sounds to understand?",
    confidence="How confident were you in your answers?",
    effort="How much mental effort did you exert?",
    comfort="How comfortable were the sounds?",
    fatigue="How tired did you feel?",
    usability="How easy was it to navigate? Rate from one to seven.",
    preference="Which sound did you prefer? One for pulses, two bubbles, three scan, four pops, five flute.",
    strategy="How did you interpret the sounds when deciding where surfaces or openings were located? Tell the investigator.",
    rest="Take a break. Press space when ready for navigation.",
    smooth="Hold up to move forward, down for back, left and right to rotate. Release to stop.",
    discrete="Tap up to move forward, down for back, left and right to rotate.",
    door="Find the end of the corridor, through the doorway. Press space after the ready sound.",
    bend="Find the end of the corridor around a corner. Press space after the ready sound.",
    done="Session complete. Thank you.")
SCRIPTS=[
"Short pulses measure surfaces. Brighter, louder means closer. A quieter, muffled pulse means farther away. Listen to the direction of each pulse. Straight ahead is sampled most often.",
"Listen to the bubbles on both sides. Stronger bubbles generally mean nearer surfaces. More frequent bubbles mean more of that region is within range. Listen to the whole pattern.",
"A sweep repeats every half second. The start represents left, the middle straight ahead and the end right. Both ears hear the same sound. Higher pitch means nearer surfaces. Lower pitch means farther away.",
"Each click takes a snapshot. Early pops indicate nearer surfaces. Later pops mean greater distance. The stronger ear suggests the direction. Distant surfaces beyond three metres give no return.",
"Turn towards the flute for locally open space. Higher pitch means a larger turn. The flute fades when aligned. Faster water drops mean less room ahead. Slower drops mean more room. This sound cannot plan a route."]
PROMPTS.update(zip(MODES,SCRIPTS))
for mode,guide in SCAN_GUIDES.items():
    PROMPTS["C_scan_"+mode]=("A sweep repeats every half second. "+guide+
        " Higher pitch means nearer surfaces. Lower pitch means farther away.")
PROMPTS.update(tutorial="Practice the two response buttons.",
               left="Press left.",right="Press right.")
PROMPTS.update({"name_"+m:name for m,name in zip(MODES,
    ["Pulses","Bubbles","Scan","Click and pop","Flute"])})

def generate_speech():
    from speech_audio import Readout, render_readouts

    readouts = [Readout(text, Path(f"{key}.wav"), Path(f"{key}.txt"))
                for key, text in PROMPTS.items()]
    return render_readouts(SPEECH, readouts, Path("speech_manifest.json"))

if __name__=="__main__":
    generate_speech()
