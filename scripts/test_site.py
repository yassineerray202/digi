#!/usr/bin/env python3
"""Static checks for Digi's browser-based channel garden."""
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "index.html"
REQUIRED_IDS = {
    "video", "channels", "categories", "search", "sort", "playlistUrl",
    "fileInput", "downloadAll", "downloadSelected", "copyPlaylist",
    "playerStatus", "liveState",
}

class SiteParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.inline_scripts = []
        self.in_inline_script = False
        self.current_script = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "script" and not attrs.get("src"):
            self.in_inline_script = True
            self.current_script = []

    def handle_data(self, data):
        if self.in_inline_script:
            self.current_script.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.in_inline_script:
            self.inline_scripts.append("".join(self.current_script))
            self.in_inline_script = False

def main():
    source = HTML.read_text(encoding="utf-8")
    parser = SiteParser()
    parser.feed(source)
    missing = REQUIRED_IDS - set(parser.ids)
    if missing:
        raise SystemExit("Missing required site elements: " + ", ".join(sorted(missing)))
    duplicates = sorted({item for item in parser.ids if parser.ids.count(item) > 1})
    if duplicates:
        raise SystemExit("Duplicate HTML ids: " + ", ".join(duplicates))
    if not parser.inline_scripts:
        raise SystemExit("No inline application script was found.")
    node = shutil.which("node")
    if not node:
        raise SystemExit("Node.js is required to syntax-check the site script.")
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tmp:
        tmp.write("\n".join(parser.inline_scripts))
        temp_path = tmp.name
    try:
        subprocess.run([node, "--check", temp_path], check=True)
    finally:
        Path(temp_path).unlink(missing_ok=True)
    if "all.filter(c=>c.name.toLowerCase().includes(\"bein sports 1\")" in source:
        raise SystemExit("The old two-channel-only filter is still present.")
    print("Digi channel garden HTML and JavaScript checks passed.")

if __name__ == "__main__":
    main()
