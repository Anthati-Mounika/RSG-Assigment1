"""A tiny fake product website ("Acme Analytics") with SEO problems on purpose.

Why it exists: (1) lets anyone run and demo the auditor offline, (2) gives the tests a
REAL HTTP server so the real Fetcher/crawler code is exercised, (3) every number the
auditor should report for it is known in advance (see tests/test_integration_demo_site.py).

Run:  python -m demo_site.server            -> http://127.0.0.1:8001
Audit it with:  ALLOW_PRIVATE_HOSTS=1 python -m app.cli http://127.0.0.1:8001
"""
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LONG_DESC = "Acme Analytics helps product teams turn raw usage data into clear dashboards, funnels and weekly reports."


def page(title, desc, body, extra_head=""):
    title_tag = f"<title>{title}</title>" if title is not None else ""
    desc_tag = f'<meta name="description" content="{desc}">' if desc is not None else ""
    return (f"<!doctype html><html><head><meta charset='utf-8'>{title_tag}{desc_tag}{extra_head}</head>"
            f"<body>{body}</body></html>")


ORG_LD = ('<script type="application/ld+json">{"@context":"https://schema.org","@graph":['
          '{"@type":"Organization","name":"Acme Analytics","url":"/"},'
          '{"@type":"WebSite","name":"Acme Analytics"}]}</script>')
PRODUCT_LD = ('<script type="application/ld+json">{"@context":"https://schema.org",'
              '"@type":"SoftwareApplication","name":"Acme Analytics","offers":{"@type":"Offer","price":"49"}}</script>')
BROKEN_LD = '<script type="application/ld+json">{"@type": "Product", </script>'

NAV = ('<nav><a href="/">Home</a> <a href="/pricing">Pricing</a> <a href="/features">Features</a> '
       '<a href="/blog">Blog</a> <a href="/about">About</a> <a href="/contact">Contact</a> '
       '<a href="mailto:hello@acme.test">Email</a> <a href="#top">Top</a> '
       '<a href="https://external.example/page">External</a></nav>')

# path -> (status, content_type, body)
SITE = {
    "/": (200, "text/html", page(
        "Acme Analytics: product analytics for growing teams",            # 51 chars: ok
        LONG_DESC, f"{NAV}<h1>Product analytics your team will use</h1><h2>Why Acme</h2>"
                   "<a href='/old-page'>Legacy page</a>", ORG_LD)),
    "/pricing": (200, "text/html", page(
        "Pricing",                                                         # 7 chars: too short
        LONG_DESC, f"{NAV}<h1>Pricing</h1><h2>Plans</h2><h4>Skipped level</h4>", PRODUCT_LD)),
    "/features": (200, "text/html", page(
        "Acme Analytics features: dashboards, funnels, retention and reports for every team on any plan",  # too long
        None, f"{NAV}<h1>Features</h1><h1>Another main heading</h1>", "")),  # no description, two H1
    "/blog": (200, "text/html", page(
        "Acme Analytics blog: product analytics guides",
        "Guides, benchmarks and stories on product analytics.",           # 52 chars: too short
        f"{NAV}<h1>Blog</h1><a href='/blog/post-1'>Post 1</a><a href='/blog/missing-post'>Missing post</a>",
        BROKEN_LD)),
    "/blog/post-1": (200, "text/html", page(
        "How to build a retention dashboard in 10 minutes",
        "A step-by-step guide to building a retention dashboard with Acme Analytics, from raw events to charts.",
        f"{NAV}<h1>Retention dashboards</h1><h2>Step 1</h2><h3>Detail</h3>", "")),
    "/about": (200, "text/html", page(
        "About Acme Analytics: our story and our team",
        LONG_DESC, "<nav><a href='/'>Home</a> <a href='/team'>Team (redirects)</a></nav><h2>About</h2>", ORG_LD)),
    "/contact": (200, "text/html", page(
        "Contact Acme Analytics sales and support teams",
        LONG_DESC, "<h1>Contact us</h1><a href='/api-error'>Status</a> <a href='/secret'>Private</a>", PRODUCT_LD)),
    "/api-error": (500, "text/html", "<h1>Server error</h1>"),
    "/secret": (200, "text/html", page("Secret", "x", "<h1>hidden</h1>")),
    "/robots.txt": (200, "text/plain",
                    "User-agent: GPTBot\nDisallow: /\n\n"
                    "User-agent: ClaudeBot\nDisallow: /blog\n\n"
                    "User-agent: *\nDisallow: /secret\n"),
}
REDIRECTS = {"/team": "/about", "/old-page": "/gone"}


class Handler(BaseHTTPRequestHandler):
    def _serve(self, send_body=True):
        path = self.path.split("?")[0]
        if path in REDIRECTS:
            self.send_response(301)
            self.send_header("Location", REDIRECTS[path])
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        status, ctype, body = SITE.get(path, (404, "text/html", "<h1>Not found</h1>"))
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if send_body:
            self.wfile.write(data)

    def do_GET(self):
        self._serve(True)

    def do_HEAD(self):
        self._serve(False)

    def log_message(self, *args):          # keep test output quiet
        pass


def make_server(port=0):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8001
    server = make_server(port)
    print(f"Demo site running at http://127.0.0.1:{port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
