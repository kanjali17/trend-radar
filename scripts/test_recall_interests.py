import json
import unittest
from recall_interests import suggestions


class RecallTests(unittest.TestCase):
    def test_only_repeated_browser_labels_leave_helper(self):
        row = dict(kind="screen", app="Safari", windowTitle="private", snippet="private",
                   url="https://private.example", time="2026-12-11T00:00:00Z")
        later = dict(row, time="2026-12-11T00:31:00Z")
        for hit in [row, dict(later, kind="audio"), dict(later, app="Mail"),
                    dict(later, windowTitle="Since"), dict(later, windowTitle="The Signal · Since"),
                    dict(later, windowTitle="Trend Radar"), dict(later, url="https://trend-radar.example")]:
            self.assertEqual(suggestions(lambda _: [row, hit])["topics"], [])
        profile = suggestions(lambda word: [row, dict(later, windowTitle="What changed since yesterday")] if word == "python" else [])
        self.assertEqual(profile, {"version": 1, "topics": ["python"]})
        self.assertNotIn("private", json.dumps(profile))


if __name__ == "__main__":
    unittest.main()
