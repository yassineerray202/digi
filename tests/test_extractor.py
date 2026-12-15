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
        self.assertEqual(extract_hls.extract_source("https://1.1.1.1/channel.m3u8")[0],
                         [("https://1.1.1.1/channel.m3u8", None)])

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



    def test_empty_refresh_writes_valid_empty_playlists(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            previous = os.getcwd()
            try:
                os.chdir(directory)
                self.assertEqual(extract_hls.save_playlist_blocks([]), 0)
                for filename in ("result.m3u", "smarters.m3u"):
                    with open(filename, encoding="utf-8") as stream:
                        self.assertEqual(stream.read(), "#EXTM3U\n")
            finally:
                os.chdir(previous)

    def test_report_url_redacts_signed_query(self):
        self.assertEqual(
            extract_hls.report_url("https://cdn.example.test/live.m3u8?token=secret"),
            "https://cdn.example.test/live.m3u8?REDACTED",
        )

    def test_playlist_channel_names_are_normalized(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            previous = os.getcwd()
            try:
                os.chdir(directory)
                blocks = [
                    extract_hls.playlist_block(
                        "https://live.alfajertv.com/hls/channel/index.m3u8",
                        "https://tv.alfajertv.com/webos/?channel=fajer1-hd2",
                        "Al Fajr 1 HD",
                        "LIVE TV",
                    ),
                    extract_hls.playlist_block(
                        "https://cdnlivetv.tv/secure/api/v1/channel/playlist.m3u8?token=sample",
                        "https://ntv.cx/channel/titan/beIN-SPORTS-1?code=us",
                        "beIN SPORTS 1",
                        "Sports",
                    ),
                ]
                extract_hls.save_playlist_blocks(blocks)
                for filename in ("result.m3u", "smarters.m3u"):
                    with open(filename, encoding="utf-8") as stream:
                        content = stream.read()
                    self.assertIn("Al Fajr 1 HD", content)
                    self.assertIn("beIN SPORTS 1", content)
                    self.assertNotIn("Al Fajr 1 HD²", content)
                    self.assertNotIn("bn sports 1 (ntv source)", content)
            finally:
                os.chdir(previous)

    def test_manifest_selects_newest_media_segment(self):
        manifest = """#EXTM3U
#EXT-X-TARGETDURATION:6
#EXTINF:6,
seg-old.ts
#EXTINF:6,
seg-new.ts
"""
        selected = extract_hls.next_hls_media_uri(
            manifest, "https://1.1.1.1/live/index.m3u8"
        )
        self.assertEqual(selected, "https://1.1.1.1/live/seg-new.ts")

    def test_master_manifest_selects_variant_playlist(self):
        manifest = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=800000
low/index.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=1800000
high/index.m3u8
"""
        selected = extract_hls.next_hls_media_uri(
            manifest, "https://1.1.1.1/live/master.m3u8"
        )
        self.assertEqual(selected, "https://1.1.1.1/live/low/index.m3u8")

    def test_previous_entries_are_matched_to_their_own_source(self):
        blocks = extract_hls.parse_m3u_blocks("""#EXTM3U
#EXTINF:-1,Daddy 91
#EXTVLCOPT:http-referrer=https://xstream.st/dady.php?stream=DADY91
https://cdn.example/live91.m3u8
#EXTINF:-1,ALWAN LIVE
#EXTVLCOPT:http-referrer=https://xstream.st/dady.php?stream=DADY92
https://cdn.example/live92.m3u8
""")
        self.assertEqual(
            extract_hls.previous_blocks_for_source(
                "https://daddylivetv.top/embed/stream-91.php", blocks
            ),
            [0],
        )
        self.assertEqual(
            extract_hls.previous_blocks_for_source(
                "https://daddylivetv.top/embed/stream-92.php", blocks
            ),
            [1],
        )

if __name__ == "__main__":
    unittest.main()
