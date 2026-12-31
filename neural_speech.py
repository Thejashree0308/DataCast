import calendar
import io
import json
import re
import subprocess
import sys
import tempfile
import threading
import wave
from datetime import date
from functools import lru_cache
from pathlib import Path

MODEL = Path(__file__).parent / "voices" / "en_GB-vctk-medium.onnx"
SPEAKERS = {"Host": "p226", "Analyst": "p225"}
_lock = threading.Lock()


@lru_cache(maxsize=1)
def engine():
    import onnxruntime as ort
    from piper import PiperVoice
    from piper.config import PiperConfig

    config = json.loads(Path(str(MODEL) + ".json").read_text(encoding="utf-8"))
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    options.enable_cpu_mem_arena = False
    session = ort.InferenceSession(str(MODEL), sess_options=options, providers=["CPUExecutionProvider"])
    voice = PiperVoice(session=session, config=PiperConfig.from_dict(config))
    return voice, {role: config["speaker_id_map"][name] for role, name in SPEAKERS.items()}


def spoken_date(match):
    year, month, day = match.groups()
    try:
        d = date(int(year), int(month), int(day or 1))
    except ValueError:
        return match.group()
    suffix = "th" if 11 <= d.day <= 13 else {1:"st", 2:"nd", 3:"rd"}.get(d.day % 10, "th")
    return f"{calendar.month_name[d.month]} " + (f"{d.day}{suffix}, " if day else "") + year


def pounds(match):
    whole, fraction = match.groups()
    pennies = int((fraction or "").ljust(2, "0"))
    result = whole + (" pound" if whole == "1" else " pounds")
    if pennies:
        result += f" and {pennies} " + ("penny" if pennies == 1 else "pence")
    return result


def spoken(text):
    text = re.sub(r"[\[\]]", " ", text)
    text = re.sub(r"\b(\d{4})-(\d{2})(?:-(\d{2}))?\b", spoken_date, text)
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(r"(?:\u00a3|GBP\s*)(\d+)(?:\.(\d{1,2}))?(?!\d|\.\d)", pounds, text)
    text = re.sub(r"(?<!\w)-(?=\d)", "minus ", text).replace("%", " percent")
    text = text.replace("GBP", "pounds").replace("KPI", "K P I")
    return " ".join(text.split())


def phrases(text):
    for sentence in re.split(r"(?<=[.!?])\s+", spoken(text)):
        while len(sentence) > 175:
            cut = sentence.rfind(", ", 80, 175)
            cut = cut + 1 if cut >= 0 else sentence.rfind(" ", 1, 175)
            if cut < 1:
                cut = 175
            yield sentence[:cut]
            sentence = sentence[cut:].strip()
        if sentence:
            yield sentence


def windows_speech(turns):
    script = Path(__file__).with_name("voice.ps1").read_text(encoding="utf-8")
    lines = [{"role": role, "text": text} for role, _, text in turns]
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "lines.json").write_text(json.dumps(lines), encoding="utf-8")
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                       cwd=root, creationflags=subprocess.CREATE_NO_WINDOW, check=True,
                       capture_output=True, timeout=120)
        return (root / "episode.wav").read_bytes()


def speech(turns):
    if sys.platform == "win32":
        turns = list(turns)
        try:
            return windows_speech(turns)
        except (OSError, subprocess.SubprocessError):
            pass
    return piper_speech(turns)


def piper_speech(turns):
    from piper import SynthesisConfig

    output = io.BytesIO()
    with _lock, wave.open(output, "wb") as wav:
        voice, ids = engine()
        rate = voice.config.sample_rate
        wav.setparams((1, 2, rate, 0, "NONE", "NONE"))
        for role, _, text in turns:
            config = SynthesisConfig(speaker_id=ids[role], length_scale=1.18 if role == "Analyst" else 1.08,
                                     noise_scale=0.45, noise_w_scale=0.42, volume=0.88)
            for phrase in phrases(text):
                for chunk in voice.synthesize(phrase, syn_config=config):
                    wav.writeframesraw(chunk.audio_int16_bytes)
                    wav.writeframesraw(bytes(2 * int(rate * 0.18)))
            wav.writeframesraw(bytes(2 * int(rate * 0.29)))
    return output.getvalue()
