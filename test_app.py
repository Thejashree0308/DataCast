import io
import unittest
import wave
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from analysis import clean, anomalies, forecast, evidence
from podcast import episode, validate, speech


class Tests(unittest.TestCase):
    def setUp(self):
        self.s, self.removed, self.invalid = clean(pd.read_csv("example.csv"), "date", "sales", True)

    def test_arrow_roundtrip(self):
        import numpy as np
        import pyarrow as pa
        frame = pd.DataFrame({"date": self.s.index, "total": self.s.to_numpy(dtype=np.float64)})
        restored = pa.Table.from_pandas(frame, preserve_index=False).to_pandas()
        pd.testing.assert_frame_equal(frame, restored)

    def test_clean(self):
        self.assertEqual((len(self.s), self.removed, self.invalid), (180, 1, 2))
        self.assertAlmostEqual(self.s.sum(), 176884.24)
        self.assertIn(self.s.idxmax(), anomalies(self.s).index)

    def test_forecast(self):
        future, scores, name = forecast(self.s)
        self.assertGreater(future.index.min(), self.s.index.max())
        self.assertEqual(len(future), 7)
        self.assertEqual(scores.shape,(4,3))
        self.assertEqual(name,scores.mean().idxmin())
        self.assertAlmostEqual(scores.iloc[-1,0], abs(self.s.values[-14:-7]-self.s.values[-7:]).mean())
        self.assertIsNone(forecast(self.s.drop(self.s.index[20])))
        self.assertIsNone(forecast(self.s.iloc[:40]))

    def test_grounding(self):
        facts = evidence(self.s, anomalies(self.s), forecast(self.s))
        with patch("podcast.draft", return_value={"peak":"Was the peak 99?"}):
            turns, _ = episode(facts)
        self.assertNotIn("99?", str(turns))
        turns[1] = ("Analyst", "overview", "Sales were 123.")
        with self.assertRaises(ValueError):
            validate(turns, facts)

    def test_voice_roles_and_pronunciation(self):
        from neural_speech import engine, spoken
        self.assertEqual(engine()[1], {"Host": 95, "Analyst": 107})
        self.assertEqual(spoken("2011-12: \u00a31,250.05, -2%"),
                         "December 2011: 1250 pounds and 5 pence, minus 2 percent")

    @unittest.skipUnless(__import__("sys").platform == "win32", "Windows voices")
    def test_original_voices(self):
        from neural_speech import windows_speech
        lines = [("Host", "", "What changed?"), ("Analyst", "", "Sales increased.")]
        with wave.open(io.BytesIO(windows_speech(lines))) as wav:
            self.assertGreater(wav.getnframes(), wav.getframerate())

    def test_neural_audio(self):
        from neural_speech import piper_speech
        import audioop
        data = piper_speech([("Analyst","test","The average was ten pounds."),
                       ("Host","test","What changed?")])
        with wave.open(io.BytesIO(data)) as wav:
            self.assertGreater(wav.getnframes(),wav.getframerate())
            self.assertGreater(audioop.rms(wav.readframes(wav.getnframes()),wav.getsampwidth()),0)

    def test_speech(self):
        wav = speech(episode({"overview":"Total sales were 60."}, False)[0])
        with wave.open(io.BytesIO(wav)) as recording:
            self.assertGreater(recording.getnframes(), recording.getframerate())

    def test_retail(self):
        df = pd.read_csv("retail.csv")
        s, removed, invalid = clean(df, "date", "Gross sales GBP", False)
        self.assertEqual((removed, invalid), (0, 0))
        self.assertEqual(str(s.index.max().date()), "2011-12-09")
        self.assertEqual(str(s.index.min().date()), "2009-12-01")
        self.assertTrue((s > 0).all())
        calendar = s.iloc[:-1].asfreq("D", fill_value=0)
        predicted, scores, method = forecast(calendar)
        print(len(calendar), calendar.sum(), scores.mean(), method, predicted.sum())
        self.assertEqual(str(predicted.index.min().date()), "2011-12-09")

    @patch.dict("os.environ", DATACAST_HOSTED="1")
    def test_template_ui(self):
        app = AppTest.from_file("app.py", default_timeout=220).run()
        app.selectbox[0].select("Synthetic sales").run()
        self.assertNotIn("Use local Qwen", [c.label for c in app.checkbox])
        self.assertTrue(next(c for c in app.checkbox if c.label=="Remove identical rows").value)
        next(b for b in app.button if b.label == "Generate podcast").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["result"][2], "Template")
        self.assertIn("176,884.24", app.text_area[0].value)

    def test_periods(self):
        from questions import route, execute
        app = AppTest.from_file("app.py",default_timeout=90).run()
        for periods in ["2010 and 2011","2010-01 and 2011-12","2010-01-01 and 2011-12-31"]:
            app.text_input[0].input("difference between "+periods+" average?")
            next(b for b in app.button if b.label=="Ask").click().run()
            self.assertFalse(app.exception)
            _,result,clip,plan = app.session_state["answers"][0]
            print(result)
            self.assertTrue(clip.startswith(b"RIFF"))
            self.assertEqual(plan["operation"],"compare_means")
            self.assertIn("No difference calculated" if "31" in periods else "(partial)",result)
        reply,plan = route("2010 vs 2011 mean",self.s,"sales",{},False)
        self.assertEqual(reply, execute(plan,self.s,"sales",{}))

    def test_comparison_stats(self):
        from questions import route, execute
        sample = pd.Series([0.,4.,10.,16.], index=pd.to_datetime(["2020-01-01","2020-01-02","2021-01-01","2021-01-02"]))
        for name, expected in [("total","+22.00"), ("average","+11.00"), ("maximum","+12.00"),
                               ("minimum","+10.00"), ("percentage change","+550.00%")]:
            text,plan=route(f"difference between 2020 and 2021 {name}?",sample,"sales",{},True)
            self.assertIn(expected,text)
            self.assertEqual(text,execute(plan,sample,"sales",{}))
        self.assertIn("unavailable",route("2020-01-01 vs 2021-01-01 total",sample,"sales",{},False)[0])

    def test_plain_answers(self):
        from insights import plan_for, explain, style
        df = pd.DataFrame({"date":self.s.index, "sales":self.s.values, "region":["North","South"]*90})
        flags = anomalies(self.s)
        outlook = forecast(self.s)
        for q in ["Highest sales day","Average in January 2025","Show the trend","Monthly sales",
                  "Which weekday was busiest?", "sales by region","forecast","unusual days","distribution",
                  "why did sales change?","compare 2025-01 and 2025-02 totals","show missing data"]:
            plan = plan_for(q,self.s,"sales",{},False,df,"date")
            text,fig = explain(plan,self.s,"sales",df,"date",False,flags,outlook)
            self.assertIsNotNone(fig,q)
            self.assertTrue(style(fig).data)
            self.assertNotIn("operation",text)
        plan = plan_for("profit by region",self.s,"sales",{},False,df,"date")
        self.assertIsNone(explain(plan,self.s,"sales",df,"date",False,flags,outlook)[1])

    def test_natural_briefings(self):
        from insights import plan_for, explain
        df = pd.DataFrame({"date":self.s.index,"sales":self.s.values})
        def ask(question, previous=None):
            plan=plan_for(question,self.s,"sales",{},False,df,"date",previous)
            reply,chart=explain(plan,self.s,"sales",df,"date",False,None,None)
            self.assertNotIn("Try asking",reply)
            return plan,reply,chart
        for words,kind in [("summarize","summary"),("summarise this dataset","summary"),
                           ("give me a brief","brief"),("detail explanation","detail"),
                           ("give me the gist","brief"),("explain the KPI cards","kpi")]:
            plan,text,chart=ask(words)
            self.assertEqual(plan["operation"],kind)
            self.assertIn("176,884.24",text)
            self.assertTrue(chart.data)
        plan,brief,_=ask("brief me about January 2025")
        _,detail,_=ask("tell me more",plan)
        self.assertGreater(len(detail),len(brief))
        self.assertIn("31 January 2025",detail)
        self.assertIn("31 January 2025",brief)
        self.assertIn("28 February 2025",ask("summarise from January 2025 to February 2025")[1])
        self.assertIsNone(ask("give me a brief about profit")[2])
        self.assertIn("no records", ask("summarize 1990")[1])

    def test_router(self):
        from questions import route
        intent = dict(operation="mean",start_date="2025-01-01", end_date="2025-12-31")
        with patch("questions.generate",return_value=intent):
            reply, plan = route("Give me the 2025 daily mean",self.s,"sales",{},True)
            self.assertEqual(plan,intent)
            self.assertIn("982.69",reply)
        with patch("questions.generate",return_value={**intent,"extra":1}):
            reply, plan = route("Average in 2025",self.s,"sales",{},True)
            self.assertIsNone(plan)
            self.assertIn("982.69",reply)

    def test_guard(self):
        row = {"overview":{"host":"What is the daily average?", "analyst":"The daily average was 120."}}
        with patch("podcast.draft",return_value=row):
            log = {}
            turns,_ = episode({"overview":"The daily average was 12."},True,log)
            self.assertEqual(log["numeric"],["overview"])
            self.assertEqual(turns[1][2],"The daily average was 12.")

    def test_questions(self):
        app = AppTest.from_file("app.py", default_timeout=220).run()
        app.text_input[0].input("Which day was highest?")
        next(b for b in app.button if b.label == "Ask").click().run()
        self.assertIn("27 September 2010", app.session_state["answers"][0][1])
        self.assertTrue(app.session_state["answers"][0][2].startswith(b"RIFF"))
        self.assertEqual(len(app.get("audio")), 1)
        self.assertIn("20,332,803.32", app.get("html")[0].proto.body)
        next(b for b in app.button if b.label == "Generate podcast").click().run()
        self.assertEqual(app.session_state["result"][1][-2][2], "Which day was highest?")
        self.assertIn("27 September 2010", app.text_area[0].value)
        app.selectbox[0].select("Synthetic sales").run()
        self.assertFalse(app.session_state["answers"])

    def test_multiple_uploads(self):
        def upload(name, data):
            obj = io.BytesIO(data)
            obj.size = len(data)
            obj.name = name
            return obj

        a = upload("a.csv", b"date,sales\n2025-01-01,10\n")
        x = io.BytesIO()
        pd.DataFrame({"Sales":[10,20],"Date":["2025-01-01","2025-01-02"]}).to_excel(x,index=False)
        b = upload("b.xlsx", x.getvalue())
        with patch("streamlit.file_uploader", return_value=[a,b]) as uploader:
            app = AppTest.from_file("app.py", default_timeout=220).run()
            self.assertTrue(uploader.call_args.kwargs["accept_multiple_files"])
            self.assertEqual(len(app.selectbox[0].options), 2)
            app.radio[0].set_value("Combine").run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("plotly_chart")), 4)
            self.assertIn("40.00", app.get("html")[0].proto.body)
            app.checkbox[0].check().run()
            self.assertIn("30.00", app.get("html")[0].proto.body)
            self.assertEqual(len(app.session_state["scope"][0]), 2)
        c = upload("weather.csv", b"date,rain\n2025-01-02,4\n")
        with patch("streamlit.file_uploader", return_value=[a,c]):
            app = AppTest.from_file("app.py", default_timeout=220).run()
            self.assertFalse(app.radio)
            app.selectbox[0].select("2. weather.csv").run()
            self.assertIn("4.00", app.get("html")[0].proto.body)

    def test_ui(self):
        app = AppTest.from_file("app.py", default_timeout=220).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.get("plotly_chart")), 4)
        self.assertTrue(any("GBP" in el.value for el in app.text))
        next(b for b in app.button if b.label == "Generate podcast").click().run()
        self.assertFalse(app.exception)
        _, turns, status, wav = app.session_state["result"]
        print(status, turns[0], len(wav))
        self.assertTrue(wav.startswith(b"RIFF"))
        self.assertEqual(len(turns), 10)
        self.assertEqual(len(app.get("download_button")), 4)
