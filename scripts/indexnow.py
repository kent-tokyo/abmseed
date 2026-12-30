"""Tell IndexNow search engines about every URL of the published sitemap.

Usage: python scripts/indexnow.py site/<key>.txt target/demo/sitemap.xml
A rejected submission is reported but does not fail the deployment.
"""
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

SITE = "https://kent-tokyo.github.io/abmseed/"


def main(key_file, sitemap):
    key = Path(key_file).read_text(encoding="utf-8").strip()
    urls = re.findall(r"<loc>([^<]+)</loc>", Path(sitemap).read_text(encoding="utf-8"))
    # The key lives in a sub-path, so keyLocation is required.
    payload = {"host": "kent-tokyo.github.io", "key": key,
               "keyLocation": f"{SITE}{key}.txt", "urlList": urls}
    request = urllib.request.Request(
        "https://api.indexnow.org/indexnow", json.dumps(payload).encode(),
        {"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            print(f"IndexNow: {response.status} for {len(urls)} URLs")
    except urllib.error.URLError as error:
        print(f"::warning::IndexNow submission failed: {error}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
