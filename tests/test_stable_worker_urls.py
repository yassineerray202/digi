import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StableWorkerPlaylistTests(unittest.TestCase):
    def test_replaces_provider_urls_without_exposing_tokens(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            smarters = folder / "smarters.m3u"
            vlc = folder / "result.m3u"
            sample = """#EXTM3U
#EXTINF:-1 tvg-id="alfajr1hd2" tvg-name="Al Fajr 1 HD²" group-title="LIVE TV",Al Fajr 1 HD²
https://live.alfajertv.com/hls/index.m3u8?token=secret
#EXTINF:-1 tvg-name="bn sports 1 (ntv source)" group-title="Sports",bn sports 1 (ntv source)
#EXTVLCOPT:http-referrer=https://ntv.st/channel/player
#EXTVLCOPT:http-user-agent=old-agent
https://cdnlivetv.tv/live/master.m3u8?token=secret2
"""
            smarters.write_text(sample, encoding="utf-8")
            vlc.write_text(sample, encoding="utf-8")
            env = dict(os.environ, DIGI_WORKER_BASE_URL="https://digi-stream-resolver.example.workers.dev")
            subprocess.run(
                ["python", str(ROOT / "scripts" / "use_stable_worker_urls.py")],
                cwd=folder, env=env, check=True, capture_output=True, text=True,
            )
            for path in (smarters, vlc):
                result = path.read_text(encoding="utf-8")
                self.assertIn("https://digi-stream-resolver.mayaedawrd.workers.dev/watch/alfajr1.m3u8", result)
                self.assertIn("https://digi-stream-resolver.mayaedawrd.workers.dev/watch/bn1.m3u8", result)
                self.assertNotIn("secret", result)
                self.assertNotIn("#EXTVLCOPT:http-referrer=", result)
                self.assertNotIn("#EXTVLCOPT:http-user-agent=", result)


if __name__ == "__main__":
    unittest.main()
