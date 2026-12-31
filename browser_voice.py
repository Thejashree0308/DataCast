import json

from streamlit.components.v1 import html


def windows_playback(turns):
    lines = json.dumps([(role, text) for role, _, text in turns]).replace("<", "\\u003c")
    html("""<style>
    body{margin:0;font:14px system-ui;color:#ddd}
    button{background:#202020;color:#fff;border:1px solid #777;border-radius:7px;
           padding:8px 12px;cursor:pointer;font:inherit}
    </style>
    <button hidden type="button">Play with David and Zira</button>
    <span role="status"></span>
    <script>
    const lines = """ + lines + """;
    const synth = window.speechSynthesis, button = document.querySelector('button');
    const statusText = document.querySelector('span');
    let pair = {}, current = null;
    function findVoices() {
        const local = synth.getVoices().filter(v => v.localService);
        for (const [role, name] of [['Host','David'],['Analyst','Zira']]) {
            pair[role] = local.find(v => v.name.startsWith('Microsoft '+name+' Desktop'))
                     || local.find(v => v.name.startsWith('Microsoft '+name+' '));
        }
        button.hidden = !(pair.Host && pair.Analyst);
    }
    function finish() {
        current = null;
        button.textContent = 'Play with David and Zira';
    }
    function play(i) {
        if (i === lines.length) return finish();
        const [role,text] = lines[i];
        const part = new SpeechSynthesisUtterance(text);
        current = part;
        part.voice = pair[role];
        part.lang = part.voice.lang;
        part.rate = role === 'Host' ? 1 : 1.08;
        part.onend = () => { if (current === part) play(i+1); };
        part.onerror = () => {
            if (current === part) {
                finish();
                statusText.textContent = 'Windows voices unavailable. Use the audio player.';
            }
        };
        synth.speak(part);
    }
    function stop() {
        if (current) { finish(); synth.cancel(); }
    }
    if (synth) {
        findVoices();
        synth.addEventListener('voiceschanged',findVoices);
        window.addEventListener('pagehide',stop);
        button.onclick = () => {
            if (current) return stop();
            statusText.textContent = '';
            button.textContent = 'Stop playback';
            play(0);
        };
    }
    </script>""", height=40)
