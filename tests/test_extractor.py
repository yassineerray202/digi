import sys
import unittest

sys.path.insert(0, "scripts")
import extract_hls


class ExtractorTests(unittest.TestCase):
    def test_finds_absolute_and_relative_hls_urls(self):
        page = '''
        <script>const source = "https:\\/\\/cdn.example.test\\/live\\/index.m3u8";</script>
        <video src="/media/channel.m3u8"></video>
        '''
        urls, frames = extract_hls.scan(extract_hls.decode(page), "https://watch.example.test/player")
        self.assertIn("https://cdn.example.test/live/index.m3u8", urls)
        self.assertIn("https://watch.example.test/media/channel.m3u8", urls)
        self.assertEqual(frames, [])

    def test_finds_iframe_sources(self):
        page = '<iframe src="/embed/player"></iframe>'
        urls, frames = extract_hls.scan(page, "https://watch.example.test/channel")
        self.assertEqual(urls, [])
        self.assertEqual(frames, ["https://watch.example.test/embed/player"])

    def test_keeps_query_string_candidate_for_private_publish_check(self):
        page = '<source src="https://cdn.example.test/live.m3u8?token=sample">'
        urls, frames = extract_hls.scan(page, "https://watch.example.test/channel")
        self.assertEqual(urls, ["https://cdn.example.test/live.m3u8?token=sample"])
        self.assertEqual(frames, [])


if __name__ == "__main__":
    unittest.main()
