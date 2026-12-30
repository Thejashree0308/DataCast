import json
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

MODEL = "qwen2.5:3b-instruct"
QUESTIONS = {
    "overview": "What do the daily totals tell us?",
    "peak": "Which day stands out at the top?",
    "change": "How does the latest week compare with the previous week?",
    "review": "What should we investigate before drawing conclusions?",
    "forecast": "What does the forecast suggest, and how reliable is it?",
}


from jsonschema import validate as check_schema, ValidationError
import sys


def generate(prompt, schema, limit=850, temperature=0.4):
    payload = dict(model=MODEL, prompt=prompt, format=schema, stream=False,
                   options=dict(temperature=temperature, num_ctx=2048, num_predict=limit, num_gpu=0))
    req = Request("http://127.0.0.1:11434/api/generate", json.dumps(payload).encode(),
                  {"Content-Type": "application/json"})
    with urlopen(req, timeout=180) as response:
        return json.loads(json.load(response)["response"])


def object_schema(properties):
    return dict(type="object", properties=properties, required=list(properties), additionalProperties=False)


def script_schema(facts):
    line = object_schema({k: dict(type="string", minLength=1, maxLength=n)
                          for k, n in [("host", 156), ("analyst", 950)]})
    return object_schema(dict.fromkeys(facts, line))


def draft(facts):
    prompt = ("Write English radio dialogue by topic. host: rephrase the cue as a short open question "
              "starting What, How or Which without numbers or claims. analyst: rewrite the fact in natural "
              "speech with a short transition. Copy ALL numeric strings exactly in order, including signs, "
              "decimals, commas, dates and percentages. Keep all caveats and units. No new facts, causes, "
              "numbers or role labels. " + json.dumps({k:[QUESTIONS[k],v] for k,v in facts.items()}))
    if len(facts) > 1:
        examples = {"overview":{"host":"How did the period look overall?", "analyst":"Well, here is the big picture. Across 15 recorded days, the total was 400.00."},
                    "peak":{"host":"Which day had the highest total?", "analyst":"This is the standout day. The highest daily total was 60.00 on March 18, 2020."}}
        prompt = ("Write a dialogue. host asks an open question, analyst begins with a short conversational "
                  "transition then reads the supplied fact verbatim. Follow this style example only: "
                  + json.dumps(examples) + " Now use ONLY the actual data below. Vary the opening phrase "
                  "in each analyst reply. Keep all figures, dates and caveats exactly in order. "
                  "No number words or digits in host lines. No causes or weather. "
                  + json.dumps({k:{"question_idea":QUESTIONS[k],"fact":v} for k,v in facts.items()}))
    return generate(prompt, script_schema(facts))


def valid_question(q):
    return (isinstance(q, str) and re.fullmatch(r"[A-Za-z ,'-]{8,155}\?", q)
            and re.match(r"(?i)(what|which|how|where|when|can|could|do|are|is|did)\b", q)
            and not re.search(r"(?i)\b(zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|\w+ty|hundred|thousand|million|billion|half|double|triple|percent)\b", q))


TOKENS = re.compile(r"[+-]?\d+(?:,\d{3})*(?:\.\d+)?%?|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion|half|double|triple|percent|january|february|march|april|may|june|july|august|september|october|november|december)\b", re.I)


def numbers(text):
    return TOKENS.findall(text.lower())


def grounded(text, fact):
    if text == fact:
        return True
    if "?" in text or not text.strip() or numbers(text) != numbers(fact):
        return False
    anchors = ["gross", "pounds", "returns", "average", "highest", "flag", "forecast",
               "projection", "error", "ridge", "holt", "repeat last week", "previous week"]
    return (all(a not in fact.lower() or a in text.lower() for a in anchors)
            and not re.search(r"\b(because|caused|guaranteed|definitely)\b", text.lower())
            and not ("+" in fact and re.search(r"declin|decreas|fell|drop", text.lower())))


def validate(turns, facts):
    if len(turns) != 2*len(facts):
        raise ValueError("Missing evidence.")
    for i, (key, fact) in enumerate(facts.items()):
        host, analyst = turns[2*i:2*i+2]
        if (host[:2] != ("Host",key) or not valid_question(host[2]) or
                analyst[:2] != ("Analyst",key) or not grounded(analyst[2],fact)):
            raise ValueError("Script does not match evidence.")


def episode(facts, ai=True, audit=None):
    log = {} if audit is None else audit
    log.update(schema=False, numeric=[], fallback=[], raw=None)
    data = {}
    if ai:
        try:
            log["raw"] = draft(facts)
            check_schema(log["raw"], script_schema(facts))
            data = log["raw"]
            log["schema"] = True
        except (OSError, ValueError, KeyError, TypeError, ValidationError) as exc:
            log["error"] = type(exc).__name__
    turns = []
    for key, fact in facts.items():
        row = data.get(key,{})
        host, reply = row.get("host",""), row.get("analyst","")
        if row and (re.search(r"\d", host) or numbers(reply) != numbers(fact)):
            log["numeric"].append(key)
        if not valid_question(host):
            log["fallback"].append(key+".host")
            host = QUESTIONS[key]
        if not grounded(reply, fact):
            log["fallback"].append(key+".analyst")
            reply = fact
        turns.extend([("Host",key,host),("Analyst",key,reply)])
    validate(turns, facts)
    status = "Template"
    if ai:
        status = (f"Local Qwen / {len(turns)-len(log['fallback'])} of {len(turns)} lines accepted" if data
                  else "Using verified templates. Local generation failed validation or was unavailable.")
    return turns, status


def linux_speech(turns):
    import io
    import wave
    output = io.BytesIO()
    with tempfile.TemporaryDirectory() as folder, wave.open(output,"wb") as dest:
        filename = str(Path(folder)/"line.wav")
        for i,(role,_,text) in enumerate(turns):
            voice = "en-us+f3" if role=="Host" else "en-gb+m3"
            subprocess.run(["espeak-ng","-v",voice,"-s","160","-b","1","-w",filename,"--stdin"],
                           input=text.encode("utf8"),timeout=25,check=True,capture_output=True)
            with wave.open(filename,"rb") as src:
                if not i:
                    dest.setparams(src.getparams())
                dest.writeframes(src.readframes(src.getnframes()))
    return output.getvalue()


def speech(turns):
    if sys.platform.startswith("linux"):
        import shutil
        if shutil.which("espeak-ng"):
            return linux_speech(turns)
    if sys.platform != "win32":
        return portable_voice(turns)
    try:
        return windows_voice(turns)
    except (OSError, subprocess.SubprocessError):
        return portable_voice(turns)


def portable_voice(turns):
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder)/"voice.wav"
        subprocess.run([sys.executable, str(Path(__file__).resolve()), str(output)],
                       input=json.dumps(turns).encode(), timeout=90, check=True, capture_output=True)
        return output.read_bytes()


def render_sapi(turns):
    from win32com.client import Dispatch
    speaker = Dispatch("SAPI.SpVoice")
    voices = speaker.GetVoices()
    stream = Dispatch("SAPI.SpFileStream")
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "speech.wav"
        stream.Open(str(output), 3, False)
        try:
            speaker.AudioOutputStream = stream
            for i, (_, _, text) in enumerate(turns):
                speaker.Voice = voices.Item((i % 2) % voices.Count)
                speaker.Rate = i % 2
                speaker.Speak(text, 16)
        finally:
            stream.Close()
        return output.read_bytes()


def render_portable(turns):
    if sys.platform == "win32":
        return render_sapi(turns)
    try:
        import pyttsx3
        import wave
        import io
        import aifc
        import audioop
        engine = pyttsx3.init()
        voices = engine.getProperty("voices")
        out = io.BytesIO()
        with tempfile.TemporaryDirectory() as folder, wave.open(out,"wb") as dest:
            dest.setparams((1,2,22050,0,"NONE","PCM"))
            for i, (_,_,line) in enumerate(turns):
                mac = sys.platform == "darwin"
                filename = str(Path(folder)/(str(i)+(".aiff" if mac else ".wav")))
                engine.setProperty("voice",voices[(i%2)%len(voices)].id)
                engine.setProperty("rate",155 + (i%2)*15)
                engine.save_to_file(line, filename)
                engine.runAndWait()
                with (aifc if mac else wave).open(filename,"rb") as src:
                    raw = src.readframes(src.getnframes())
                    if not raw or src.getsampwidth()!=2:
                        raise ValueError("Expected 16-bit audio")
                    if mac:
                        raw = audioop.byteswap(raw,2)
                    if src.getnchannels()==2:
                        raw = audioop.tomono(raw,2,0.5,0.5)
                    dest.writeframes(audioop.ratecv(raw,2,1,src.getframerate(),22050,None)[0])
        return out.getvalue()
    except Exception as exc:
        raise OSError("Check installed speech voices") from exc


def windows_voice(turns):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        (path / "lines.json").write_text(json.dumps([t[2] for t in turns]), encoding="ascii")
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                        Path(__file__).with_name("voice.ps1").read_text(encoding="utf-8-sig")],
                       cwd=folder, check=True, capture_output=True, timeout=100,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        return (path / "episode.wav").read_bytes()



if __name__ == "__main__" and len(sys.argv)==2:
    Path(sys.argv[1]).write_bytes(render_portable(json.load(sys.stdin)))
