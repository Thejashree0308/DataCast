import json
import re
from neural_speech import speech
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
