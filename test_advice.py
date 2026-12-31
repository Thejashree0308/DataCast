import unittest
from unittest.mock import patch
import pandas as pd
from advice import actions, advice_for, business_plan, definition, prioritize
from streamlit.testing.v1 import AppTest


class AdviceTests(unittest.TestCase):
    def test_terms(self):
        for q in ["what is gross sales?", "Explain gross sales in simple terms", "how is gross sales calculated?", "gross sales meaning"]:
            self.assertIn("recorded unit prices",definition(business_plan(q),True))
        self.assertEqual(business_plan("gross vs net sales")["terms"],["gross sales","net sales"])
        for q in ["What were gross sales in 2010?", "What is the total gross sales?", "plot gross sales by month"]:
            self.assertIsNone(business_plan(q))

    def test_evidence(self):
        s=pd.Series([1.]*7+[3.]*7,index=pd.date_range("2020-01-01",periods=14))
        rows=actions(s,"sales",None,False)
        self.assertIn("7.00",rows[0][1])
        self.assertIn("21.00",rows[0][1])
        items,note=advice_for(business_plan("give recommendations for the last week"),s,"rentals",None,False)
        self.assertIn("08 Jan 2020",note)
        self.assertNotIn("order",str(items))
        self.assertFalse(advice_for(business_plan("advice for 1990"),s,"sales",None,False)[0])

    def test_ranker(self):
        rows=[("a","b","c"),("d","e","f")]
        for result,expected in [({"priority":1},(1,True)),({"priority":42},(0,False)),(None,(0,False))]:
            with patch("advice.generate",return_value=result):
                self.assertEqual(prioritize(rows,"what should we do?"),expected)

    @patch.dict("os.environ", DATACAST_HOSTED="1")
    def test_spoken_definition(self):
        app=AppTest.from_file("app.py",default_timeout=150).run()
        self.assertNotIn("Use local Qwen", [c.label for c in app.checkbox])
        for q in ["What should we do next?", "What is gross sales?"]:
            app.text_input[0].input(q)
            next(b for b in app.button if b.label=="Ask").click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.session_state["answers"][0][2].startswith(b"RIFF"))
        next(b for b in app.button if b.label=="Generate podcast").click().run()
        self.assertFalse(app.exception)
        self.assertIn("Gross sales are",app.text_area[0].value)
        self.assertIn("My recommendation",app.text_area[0].value)
