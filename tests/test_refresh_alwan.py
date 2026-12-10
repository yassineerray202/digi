import os
import sys
import tempfile
import unittest

sys.path.insert(0, "scripts")
import refresh_alwan


class AlwanPlaylistTests(unittest.TestCase):
    def test_replaces_only_alwan_entry(self):
        original = """#EXTM3U
#EXTINF:-1,Alfajer TV
https://a.example/live.m3u8
#EXTINF:-1,DaddyLive
https://d.example/live.m3u8
#EXTINF:-1,koflixstreamtv.site — Stream 7
#EXTVLCOPT:http-referrer=https://alwanlive.stream/
https://old.example/old.m3u8
"""
        updated = refresh_alwan.replace_alwan_entry(
            original,
            refresh_alwan.make_entry(
                "https://new.example/live.m3u8",
                "https://alwanlive.stream/"
            )
        )
        self.assertIn("https://a.example/live.m3u8", updated)
        self.assertIn("https://d.example/live.m3u8", updated)
        self.assertNotIn("https://old.example/old.m3u8", updated)
        self.assertIn("https://new.example/live.m3u8", updated)
        self.assertEqual(updated.count("#EXTINF:"), 3)


if __name__ == "__main__":
    unittest.main()
