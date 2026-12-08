import re
import shutil
import tempfile
import unittest
from pathlib import Path

from report_kit import kit
from tools import render_report
from tools.render_html import Report, collected_platforms, counted

ROOT = Path(__file__).resolve().parent.parent
PILOT = ROOT / "runs" / "blue-tokai-2026-11-29"
PILOT_AVAILABLE = PILOT.is_dir()


@unittest.skipUnless(PILOT_AVAILABLE, "Blue Tokai pilot is not present")
class RenderingTests(unittest.TestCase):
    def test_same_prevalence_dots_spread_in_both_directions_inside_plot(self):
        points = [{"label": f"B{i:02}", "x": 1, "y": 0, "n": 1, "of": 1,
                   "color": "#345678", "class_label": "Thin sample"} for i in range(1, 15)]
        svg = str(kit.quadrant(points))
        positions = [(float(x), float(y)) for x, y in re.findall(
            r'<circle cx="([\d.]+)" cy="([\d.]+)"', svg)]
        self.assertEqual(len(positions), 14)
        self.assertEqual(len(set(positions)), 14)
        self.assertGreater(len({x for x, _ in positions}), 1)
        self.assertGreater(len({y for _, y in positions}), 1)
        self.assertTrue(all(74 <= x <= 722 and 215 <= y <= 353 for x, y in positions))

    def test_matrix_uses_table_for_thin_sample_and_only_present_legend(self):
        report = Report(PILOT)
        matrix = report.matrix()
        self.assertTrue(matrix["compact"])
        self.assertIsNone(matrix["svg"])
        self.assertEqual([v["label"] for v in matrix["legend"]], ["Thin sample"])
        report.decisions_data = {"parameter_decisions": [
            {"parameter": f"B{i:02}", "option": "Option", "market": {"n": i, "of": 20},
             "brand": {"n": 0}, "evidence_class": "differentiator",
             "confidence": "medium"} for i in range(1, 13)]}
        dense = report.matrix()
        self.assertFalse(dense["compact"])
        self.assertIn("<svg", dense["svg"])
        self.assertEqual([v["label"] for v in dense["legend"]], ["Differentiator"])

    def test_close_groups_on_right_edge_do_not_overlap(self):
        points = [{"label": f"B{i:02}", "x": x, "y": 1, "n": 1, "of": 1,
                   "color": "#345678", "class_label": "Thin sample"}
                  for i, x in enumerate((0.98, 0.98, 0.99, 0.99, 1.0, 1.0), 1)]
        svg = str(kit.quadrant(points))
        positions = [(float(x), float(y)) for x, y in re.findall(
            r'<circle cx="([\d.]+)" cy="([\d.]+)"', svg)]
        self.assertEqual(len(positions), len(set(positions)))
        self.assertTrue(all(74 <= x <= 722 and 46 <= y <= 183 for x, y in positions))
        self.assertTrue(all(abs(x - u) >= 22 or abs(y - v) >= 22
                            for i, (x, y) in enumerate(positions)
                            for u, v in positions[i + 1:]))

    def test_cover_platforms_and_gaps_come_from_collected_creatives(self):
        report = Report(PILOT)
        self.assertEqual(collected_platforms(report.creatives.values()), ["Instagram", "Facebook"])
        self.assertNotIn("YouTube", report.cover()["meta"][-1]["text"])
        self.assertIn("YouTube: not collected", report.competitors()["gaps"])
        self.assertEqual(collected_platforms([{"platform": "Meta", "placement": "Feed"}]), [])
        self.assertEqual(collected_platforms([{"platform": "Meta", "placement": "Page reel",
                                               "link": "https://www.instagram.com/reel/example"}]), ["Instagram"])

    def test_duration_and_singular_labels(self):
        report = Report(PILOT)
        video = next(c for c in report.creative_notes()["items"] if c["id"] == "C1-1")
        self.assertIn({"label": "Length", "text": "10.6 s"}, video["facts"])
        self.assertEqual(counted(1, "organic post"), "1 organic post")
        self.assertEqual(counted(2, "organic post"), "2 organic posts")
        report.creatives = {"C1-1": report.creatives["C1-1"]}
        labels = [s["label"] for s in report.brief_section()["stats"]]
        self.assertIn("creative analysed", labels[1])
        self.assertIn("1 organic post", labels[2])
        self.assertIn("1 version", report.signal({"versions": 1}))

    def test_markdown_duration_keeps_a_decimal(self):
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder) / "pilot"
            shutil.copytree(PILOT, run)
            render_report.render(run)
            self.assertIn("10.6 s", (run / "creative_notes.md").read_text(encoding="utf-8"))

    def test_badges_hints_and_compact_matrix_render(self):
        report = Report(PILOT)
        html = kit.render("pincon_benchmark_summary.html.j2", report.context(False))
        self.assertIn("Priority: high", html)
        self.assertIn("Class: adjacent", html)
        self.assertNotIn("Class: proven", html)
        self.assertIn("HEART: adoption", html)
        self.assertIn("The brand does it, and it is unbacked or risky", html)
        self.assertIn("A small or thin sample is shown as a table.", html)
        context = report.context(False)
        context["competitors"]["match_total"] = 1
        one = kit.render("pincon_benchmark_summary.html.j2", context)
        self.assertIn("1 competitor creative", one)

    def test_repaired_pilot_keeps_54_rows_and_evidence_bound_copy(self):
        report = Report(PILOT)
        content = report.content
        self.assertEqual(len(content["business_table"]["rows"]), 29)
        self.assertEqual(len(content["style_table"]["rows"]), 25)
        self.assertEqual(content["decisions"]["stop"], report.syn["decision_summary"]["stop"])
        self.assertEqual([t["class"] for t in report.syn["test_candidates"]],
                         ["adjacent", "adjacent", "experimental"])
        self.assertIn("Two of three", content["findings"]["items"][1]["key_line"])
        self.assertNotIn("roasted this week", str(report.recs).lower())
        self.assertEqual([i["type"] for i in content["ideas"]["items"][:2]],
                         ["Fill a gap", "New funnel stage or format"])

    def test_unverified_claims_are_marked_in_idea_cards(self):
        report = Report(PILOT)
        report.recs[0]["claims"] = [{
            "text": "The pack was roasted this week.",
            "status": "needs_verification",
        }]
        html = kit.render("pincon_benchmark_summary.html.j2", report.context(False))
        self.assertIn("Verify before publishing", html)
        self.assertIn("The pack was roasted this week.", html)

    def test_print_restores_counters_bars_and_details(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Playwright Python not installed")
        report = Report(PILOT)
        html = kit.render("pincon_benchmark_detailed.html.j2", report.context(True))
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(channel="chrome", headless=True)
            except Exception as exc:
                self.skipTest(f"Chrome unavailable: {exc}")
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.set_content(html, wait_until="domcontentloaded")
                page.emulate_media(media="print")
                result = page.evaluate("""() => {
                    const item = document.querySelector('details.rk-creative');
                    const wasOpen = item.open;
                    window.dispatchEvent(new Event('beforeprint'));
                    const counts = [...document.querySelectorAll('[data-count]')].every(
                        el => el.textContent === el.getAttribute('data-count'));
                    const visible = [...document.querySelectorAll('[data-anim]')].every(
                        el => el.classList.contains('is-in'));
                    const bar = document.querySelector('.rk-bar-fill');
                    const printed = { counts, visible, open: item.open,
                        sidebar: getComputedStyle(document.querySelector('.rk-side')).display,
                        filters: getComputedStyle(document.querySelector('.rk-filters')).display,
                        transform: getComputedStyle(bar).transform };
                    window.dispatchEvent(new Event('afterprint'));
                    return { ...printed, restored: item.open === wasOpen };
                }""")
                self.assertTrue(result["counts"])
                self.assertTrue(result["visible"])
                self.assertTrue(result["open"])
                self.assertTrue(result["restored"])
                self.assertEqual(result["sidebar"], "none")
                self.assertEqual(result["filters"], "none")
                self.assertEqual(result["transform"], "none")
                script = (ROOT / "report_kit" / "kit.js").read_text(encoding="utf-8")
                page.set_content('<div class="rk-filters"><span class="rk-filter-count"></span></div>'
                                 '<article data-filterable></article><script>' + script + '</script>')
                self.assertEqual(page.locator(".rk-filter-count").inner_text(), "1 of 1 creative")
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
