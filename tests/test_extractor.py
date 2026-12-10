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

    def test_extract_source_accepts_multiple_candidates(self):
        self.assertEqual(extract_hls.extract_source("https://cdn.example.test/channel.m3u8")[0],
                         [("https://cdn.example.test/channel.m3u8", None)])

    def test_m3u_keeps_query_and_adds_vlc_headers(self):
        import os
        import tempfile
        url = "https://cdn.example.test/live.m3u8?token=sample"
        with tempfile.TemporaryDirectory() as directory:
            previous = os.getcwd()
            try:
                os.chdir(directory)
                extract_hls.write([url], "published", "https://watch.example.test/")
                with open("result.m3u", encoding="utf-8") as stream:
                    content = stream.read()
                self.assertIn("#EXTVLCOPT:http-referrer=https://watch.example.test/", content)
                self.assertIn("#EXTVLCOPT:http-user-agent=Mozilla/5.0", content)
                self.assertIn(url, content)
                self.assertTrue(content.startswith("#EXTM3U\n"))
                self.assertNotIn("\\n", content)
                self.assertEqual(content.splitlines()[0], "#EXTM3U")
                self.assertIn(url, content.splitlines())
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
