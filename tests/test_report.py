import unittest
from html.parser import HTMLParser

from lab.report import render


def sample():
    a = {"frames": 300, "fps": 20.0, "seconds": 15}
    b = {"frames": 300, "fps": 25.0, "seconds": 12}
    return {
        "title": "VP9 · 1080p",
        "label_a": "Baseline",
        "label_b": "Candidate",
        "mode": "demo",
        "cooldown_s": 0,
        "thermal": "unknown",
        "screen": "unknown",
        "summary": {
            "frames": 300,
            "pairs": 1,
            "a": {"median": 20.0, "min": 20.0, "max": 20.0},
            "b": {"median": 25.0, "min": 25.0, "max": 25.0},
            "delta_pct": 25.0,
        },
        "rounds": [{"order": "BA", "a": a, "b": b}],
    }


class CheckOffline(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag in {"script", "iframe", "link", "img"}:
            raise AssertionError(f"Unexpected tag {tag}")
        for key, _ in attrs:
            if key in {"src", "href"} or key.startswith("on"):
                raise AssertionError(f"Unexpected attribute {key}")


class ReportTests(unittest.TestCase):
    def test_summary_one_pair(self):
        report = render(sample())
        self.assertIn("Synthetic demo", report)
        self.assertIn("B → A", report)
        self.assertEqual(report.count("+25.00%"), 2)
        self.assertIn('class="b dots"', report)
        self.assertIn("20.000", report)
        self.assertIn("25.000", report)

    def test_escapes_labels_and_metadata(self):
        data = sample()
        data["mode"] = "android"
        for key in ("title", "label_a", "label_b", "screen", "thermal"):
            data[key] = '</title><script>alert("bad")</script>'
        data["rounds"][0]["order"] = "<img src='file'>"
        report = render(data)
        self.assertIn("Android · ADB", report)
        self.assertNotIn("Synthetic demo", report)
        self.assertIn("&lt;script&gt;", report)
        CheckOffline().feed(report)

    def test_many_equal_pairs(self):
        data = sample()
        data["rounds"][0]["b"] = data["rounds"][0]["a"]
        data["rounds"] *= 70
        data["summary"].update(pairs=70, delta_pct=0, b=data["summary"]["a"])
        report = render(data)
        self.assertEqual(report.count('<th scope="row">'), 70)
        self.assertNotIn('class="b dots"', report)
        self.assertIn("0.00%", report)

    def test_live_hashes_exclude_private_arguments(self):
        data = sample()
        data.update(mode="harmony", source_sha256="a" * 64, warmup_pairs=2,
                    variants={k: {"executable_sha256": k * 64, "args": ["private"]}
                              for k in ("a", "b")})
        report = render(data)
        self.assertIn("b" * 64, report)
        self.assertNotIn("private", report)
        self.assertIn("HarmonyOS", report)
