"""Regression checks for the static audit charts without writing SVG files."""

import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

import history_charts


SVG = {"svg": "http://www.w3.org/2000/svg"}


class MonthlyHistoryChartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(Path, "write_text", autospec=True) as write_text:
            history_charts.charts()
        monthly_svg, = (
            call.args[1] for call in write_text.call_args_list
            if call.args[0].name == "monthly.svg"
        )
        cls.monthly = ElementTree.fromstring(monthly_svg)

    def test_monthly_subtitle_starts_in_january_2010(self):
        subtitle = self.monthly.find("svg:desc", SVG).text
        self.assertTrue(subtitle.startswith("January 2010"), subtitle)

    def test_monthly_axis_preserves_empty_calendar_months(self):
        bar_x = {}
        for bar in self.monthly.findall(".//svg:rect[svg:title]", SVG):
            month = bar.find("svg:title", SVG).text.split(":", 1)[0]
            bar_x[month] = float(bar.attrib["x"])
        tick_x = {
            label.text: float(label.attrib["x"])
            for label in self.monthly.findall(".//svg:text[@y='525']", SVG)
        }

        month_step = bar_x["2010-03"] - bar_x["2010-02"]
        with self.subTest(gap="January 2010"):
            self.assertAlmostEqual(
                (tick_x["2011"] - tick_x["2010"]) / month_step, 12, places=2,
            )
        with self.subTest(gap="October through December 2012"):
            self.assertAlmostEqual(
                (bar_x["2013-01"] - bar_x["2012-09"]) / month_step, 4, places=2,
            )


if __name__ == "__main__":
    unittest.main()
