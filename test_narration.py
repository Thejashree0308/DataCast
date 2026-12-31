from unittest.mock import patch
import io
import unittest
import wave
from streamlit.testing.v1 import AppTest
from narration import listener_dialogue
import test_visuals


class NarrativeTests(unittest.TestCase):
    def test_charts(self):
        sample=test_visuals.ChartTests()
        sample.setUp()
        for question in ["pie and donut","line","horizontal bar","area","histogram","violin","box","heatmap","bubble cost sales units","scatter sales cost","waterfall","table","treemap","funnel","radar","sunburst","stacked bar chart monthly sales by region"]:
            answer,charts=sample.ask(question)
            self.assertGreater(len(listener_dialogue(answer,charts)),len(answer),question)

    @patch.dict("os.environ", DATACAST_HOSTED="1")
    def test_episode(self):
        app=AppTest.from_file("app.py",default_timeout=120).run()
        self.assertNotIn("Use local Qwen", [c.label for c in app.checkbox])
        app.text_input[0].input("Show a donut and bar chart for monthly sales in 2010")
        next(b for b in app.button if b.label=="Ask").click().run()
        next(b for b in app.button if b.label=="Generate podcast").click().run()
        self.assertFalse(app.exception)
        transcript=app.text_area[0].value
        for piece in ["November 2010","14.9 percent","Each bar","distribution chart","weekday chart","dashed line","Striped bars"]:
            self.assertIn(piece,transcript)
        _,turns,_,audio=app.session_state["result"]
        self.assertEqual(turns[-1][0],"Analyst")
        with wave.open(io.BytesIO(audio)) as wav:
            self.assertGreater(wav.getnframes(),wav.getframerate()*10)
