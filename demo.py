from pathlib import Path
import subprocess
import tempfile
import wave
import io

from playwright.sync_api import sync_playwright
from imageio_ffmpeg import get_ffmpeg_exe
from podcast import speech

lines = [
    "DataCast turns spreadsheets into a spoken briefing. Here, over a million retail transactions become daily gross sales in pounds. The figures exclude cancellations.",
    "The diamonds flag unusual days for review. The dashed line shows a historical projection. We test three methods over four weeks, always training on earlier days.",
    "Compare months, weekdays, and the distribution of daily sales. Stripes mark partial months, so you can spot comparisons that need extra care.",
    "Ask a question in everyday language. Local Qwen selects an operation and dates. Python calculates the result. You can inspect that plan and hear the answer.",
    "Generate a two voice briefing. DataCast checks the proposed numbers against each fact before speaking. Download the audio or transcript and review the evidence."
]


def record():
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as engine:
        tmp = Path(folder)
        browser = engine.chromium.launch(channel="msedge",headless=True,args=["--mute-audio"])
        page = browser.new_page(viewport={"width":1440,"height":900})
        page.set_default_timeout(180000)
        page.goto("http://127.0.0.1:8517")
        page.get_by_text("Days observed",exact=True).wait_for()
        page.locator(".js-plotly-plot").first.wait_for()
        page.wait_for_timeout(2500)
        seq = 0

        def capture(n):
            nonlocal seq
            for _ in range(n):
                page.screenshot(path=tmp/f"{seq:04d}.jpg",type="jpeg",quality=89)
                seq += 1
                page.wait_for_timeout(150)

        def tab(title):
            page.get_by_role("tab",name=title,exact=True).click()
            page.wait_for_timeout(2000)

        capture(24)
        page.get_by_text("Forecast validation",exact=True).click()
        page.mouse.move(990,650)
        page.mouse.wheel(0,480)
        page.wait_for_timeout(500)
        capture(24)
        tab("Patterns")
        page.mouse.wheel(0,200)
        page.wait_for_timeout(500)
        capture(24)
        tab("Ask your data")
        page.mouse.wheel(0,-900)
        page.get_by_placeholder("What would you like to know?").fill("Give me the 2010 daily mean")
        capture(6)
        page.get_by_role("button",name="Ask",exact=True).click()
        page.locator("audio").first.wait_for()
        page.locator(".js-plotly-plot:visible").first.wait_for(timeout=25000)
        page.wait_for_timeout(1800)
        page.mouse.wheel(0,440)
        page.wait_for_timeout(600)
        capture(18)
        page.get_by_role("button",name="Generate podcast",exact=True).click()
        page.get_by_text("Transcript",exact=True).click()
        page.wait_for_timeout(1400)
        page.mouse.wheel(0,1500)
        page.wait_for_timeout(2000)
        capture(24)
        browser.close()
        pcm = []
        for index, line in enumerate(lines):
            wav = speech([("Host" if index % 2 == 0 else "Analyst","demo",line)])
            with wave.open(io.BytesIO(wav)) as w:
                rate = w.getframerate()
                assert w.getsampwidth()==2 and w.getnchannels()==1
                audio = w.readframes(w.getnframes())
                if len(audio)>rate*23:
                    (tmp/"line.wav").write_bytes(wav)
                    audio = subprocess.check_output([get_ffmpeg_exe(),"-loglevel","error","-i",str(tmp/"line.wav"),
                            "-af",f"atempo={len(audio)/(rate*22.5)}","-f","s16le","-"])
                pcm.append(audio[:rate*24].ljust(rate*24,b"\0"))
        (tmp/"speech.raw").write_bytes(b"".join(pcm))
        subprocess.run([get_ffmpeg_exe(),"-y","-loglevel","error","-framerate","2","-i",str(tmp/"%04d.jpg"),
                        "-f","s16le","-ar",str(rate),"-ac","1","-i",str(tmp/"speech.raw"),
                        "-c:v","libx264","-pix_fmt","yuv420p","-r","24","-preset","veryfast",
                        "-c:a","aac","-movflags","+faststart","-t","60","demo.mp4"],check=True)
        for i in [8,34,55,87,110]:
            from PIL import Image
            image = Image.open(tmp/f"{i:04d}.jpg")
            image.thumbnail((360,225))
            if i==8:
                sheet = Image.new("RGB",(360,1125))
            sheet.paste(image,(0,[8,34,55,87,110].index(i)*225))
        sheet.save("preview.jpg")


if __name__ == "__main__":
    record()
