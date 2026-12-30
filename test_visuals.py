import unittest
import pandas as pd
from visuals import chart_plan, render


class ChartTests(unittest.TestCase):
    def setUp(self):
        self.s = pd.Series([2.,5.,10.,9.],index=pd.to_datetime(["2010-01-01","2010-01-02","2010-02-01","2011-01-01"]))
        self.df = pd.DataFrame(dict(date=self.s.index,sales=self.s.values,region=["A","B","B","A"],cost=[1,2,3,4],units=[2,3,4,5]))

    def ask(self,q,last=None,**kw):
        self.plan = chart_plan(q,last,self.df,"date","sales")
        return render(self.plan,self.s,"sales",self.df,"date",False,**kw)

    def test_multiple(self):
        text,plots=self.ask("Show pie and bar charts for monthly sales in 2010")
        self.assertEqual([p.data[0].type for p in plots],["pie","bar"])
        self.assertEqual(list(plots[1].data[0].y),[7,10])
        _,plots=self.ask("make that a donut",self.plan)
        self.assertEqual(list(plots[0].data[0].values),[7,10])
        self.assertGreater(plots[0].data[0].hole,0)

    def test_compare(self):
        text,plots=self.ask("Bar chart comparing January 2010 and January 2011 averages")
        self.assertEqual(list(plots[0].data[0].y),[3.5,9])

    def test_groups(self):
        _,plots=self.ask("stacked bar chart monthly sales by region")
        self.assertEqual(plots[0].layout.barmode,"stack")
        self.assertEqual(len(plots[0].data),2)
        _,plots=self.ask("scatter plot cost vs sales")
        self.assertEqual(list(plots[0].data[0].x),[1,2,3,4])

    def test_grouped_line(self):
        _,plots=self.ask("monthly sales by region as a line graph")
        self.assertEqual([t.name for t in plots[0].data],["A","B"])
        self.assertEqual(plots[0].data[1].y[0],5)
        self.assertFalse(self.ask("pie chart of profit",self.plan)[1])

    def test_missing(self):
        for q in ["pie chart of profit","line chart 2020","candlestick chart","world map","sankey diagram"]:
            self.assertFalse(self.ask(q)[1],q)

    def test_forecast(self):
        _,plots=self.ask("bar chart of forecast",outlook=(self.s.tail(2),None,None))
        self.assertEqual(list(plots[0].data[0].y),[10,9])

    def test_types(self):
        for q in ["histogram","box plot","violin","heat map","correlation matrix","tree map","sunburst","radar","waterfall","funnel","table","area","line","bubble cost sales units","heatmap monthly sales by region"]:
            text,plots=self.ask(q)
            self.assertTrue(plots,q)
            plots[0].to_json()
