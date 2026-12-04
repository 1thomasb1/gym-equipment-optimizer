"""Optional app checks; run when the Streamlit deployment dependency is installed."""

import importlib.util
from pathlib import Path
import unittest


HAS_STREAMLIT = importlib.util.find_spec("streamlit") is not None
if HAS_STREAMLIT:
    from streamlit.testing.v1 import AppTest


@unittest.skipUnless(HAS_STREAMLIT, "Optional Streamlit dependency is not installed")
class StreamlitTests(unittest.TestCase):
    def make_app(self):
        app_path = Path(__file__).resolve().parents[1] / "streamlit_app.py"
        return AppTest.from_file(str(app_path), default_timeout=30).run()

    def test_initial_scenario_renders_and_uses_real_solver(self):
        app = self.make_app()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.error), 0)
        metrics = {metric.label: metric.value for metric in app.metric}
        self.assertIn("Demand covered", metrics)
        self.assertGreater(float(metrics["Demand covered"].rstrip("%")), 0)
        floor_widget = next(widget for widget in app.slider if widget.key == "minimum_coverage")
        self.assertEqual(floor_widget.value, 50)

    def test_impossible_budget_replaces_results_with_actionable_error(self):
        app = self.make_app()
        budget_widget = next(widget for widget in app.number_input if widget.key == "budget_usd")
        budget_widget.set_value(1000).run()
        self.assertEqual(len(app.exception), 0)
        self.assertTrue(any("minimum equipment costs" in error.value for error in app.error))
        self.assertNotIn("Demand covered", [metric.label for metric in app.metric])

    def test_zero_demand_explains_coverage_convention(self):
        app = self.make_app()
        visits_widget = next(widget for widget in app.number_input if widget.key == "visits")
        visits_widget.set_value(0).run()
        self.assertEqual(len(app.exception), 0)
        self.assertTrue(any("100% by convention" in note.value for note in app.info))


if __name__ == "__main__":
    unittest.main()
