"""Check internal navigation links and HTML fragments in Astro's static output."""

import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

SITE = "https://harder.dev"


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links = []
        self.anchors = set()
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.anchors.add(attrs["id"])
        if tag == "a" and attrs.get("name"):
            self.anchors.add(attrs["name"])
        if tag in {"a", "area"} and attrs.get("href"):
            self.links.append((self.getpos()[0], attrs["href"]))


def check(root):
    pages = {path: Page(path) for path in root.rglob("*.html")}
    if root / "index.html" not in pages:
        raise SystemExit(f"No built homepage in {root}")

    broken = []
    for path, page in pages.items():
        relative = path.relative_to(root).as_posix()
        route = "/" + relative.removesuffix("index.html") if path.name == "index.html" else "/" + relative
        for line, href in page.links:
            target = urlsplit(urljoin(SITE + route, href))
            if target.scheme not in {"http", "https"} or target.hostname != "harder.dev":
                continue
            destination = (root / unquote(target.path).lstrip("/")).resolve()
            resolved = None
            if destination.is_relative_to(root):
                resolved = next(
                    (candidate for candidate in (destination, destination / "index.html") if candidate.is_file()),
                    None,
                )
            fragment = unquote(target.fragment)
            if resolved is None or (
                resolved in pages
                and fragment
                and fragment.lower() != "top"
                and fragment not in pages[resolved].anchors
            ):
                broken.append(f"{relative}:{line}: {href}")

    if broken:
        raise SystemExit("Broken internal links:\n" + "\n".join(broken))
    print(f"Checked internal links in {len(pages)} HTML pages.")


if __name__ == "__main__":
    check(Path(sys.argv[1] if len(sys.argv) > 1 else "dist").resolve())
