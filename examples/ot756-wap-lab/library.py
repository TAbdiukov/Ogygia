"""Read-only browser for the upload origin's saved files and receipts."""

from argparse import ArgumentParser
from collections import Counter
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, quote, urlencode, urlsplit


EVENT_ID = re.compile(r"[a-z0-9-]+-\d{8}T\d{6}Z-[a-f0-9]{8,12}")
STORED_FILE = re.compile(r"part\.(?:jar|xhtml)|file-\d{3}\.bin")
PAGE_SIZE = 25
LEGACY = dict(id="legacy", ip="", user_agent="", profile="")


def load_event(uploads, key):
    if not EVENT_ID.fullmatch(key):
        return None
    directory = uploads / key
    receipt = directory / "receipt.json"
    if directory.is_symlink() or receipt.is_symlink():
        return None
    try:
        event = json.loads(receipt.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(event, dict):
        return None
    files = event.get("files")
    if files is None:
        part = event.get("part")
        files = [part] if part else []
    event["files"] = [item for item in files if isinstance(item, dict) and STORED_FILE.fullmatch(item.get("file", ""))]
    client = event.get("client")
    event["client"] = client if isinstance(client, dict) and isinstance(client.get("id"), str) else LEGACY
    event["id"] = key
    return event


def name_of(file):
    return file.get("filename") or file.get("file", "attachment")


def client_title(client):
    if client["id"] == "legacy":
        return "Earlier captures"
    return client.get("ip") or "Unknown address"


def url_for(customer="", query="", page=1):
    params = {key: value for key, value in (("customer", customer), ("q", query), ("page", page if page > 1 else "")) if value}
    return "/?" + urlencode(params) if params else "/"


def value(text):
    return escape(str(text)) if text not in (None, "") else "—"


def download_url(event, filename):
    return f"/download/{event['id']}/{filename}"


def attributes(title, pairs):
    rows = "".join(f"<dt>{value(key)}</dt><dd>{value(item)}</dd>" for key, item in pairs)
    return f"<h3>{title}</h3><dl>{rows}</dl>" if rows else ""


def event_card(event):
    client = event["client"]
    status = event.get("status", "STORED" if event["files"] else "RECORDED")
    case = event.get("case", "upload")
    stamp = event.get("received_utc", "").split(".")[0].replace("T", " ")
    files = "".join(
        f'<li><div><a href="{download_url(event, file["file"])}">{value(name_of(file))}</a>'
        f'<p>{value(file.get("media_type"))} · {value(file.get("bytes"))} bytes</p></div>'
        f'<code>{value(file.get("sha256"))}</code></li>'
        for file in event["files"]
    )
    fields = [(name, ", ".join(values)) for name, values in event.get("fields", {}).items()]
    request = [("Target", event.get("target")), ("Client IP", client.get("ip")),
               ("IP source", client.get("ip_source")), ("HTTP peer", client.get("peer_ip")),
               ("UA profile", client.get("profile")), ("WAP session", event.get("wap_session_id")),
               ("HTTP status", event.get("http_status")), ("Body SHA-256", event.get("body_sha256"))]
    failure = f'<p class="failure">{value(event["diagnostic"])}</p>' if event.get("diagnostic") else ""
    return (
        f'<article><header><div><h2>{value(case.upper())}</h2><p>{value(stamp)} UTC · '
        f'{value(client_title(client))}</p></div><span class="status">{value(status)}</span></header>'
        f'{failure}' + (f'<ul class="files">{files}</ul>' if files else '<p class="empty">No file attached.</p>') +
        '<details><summary>Request details</summary>'
        + attributes("Request metadata", request)
        + attributes("Form fields", fields)
        + attributes("HTTP headers", event.get("request_headers", []))
        + f'<a class="receipt" href="{download_url(event, "receipt.json")}">Download receipt</a>'
        + "</details></article>"
    )


def matches(event, query):
    client = event["client"]
    searchable = [event["id"], event.get("case", ""), *(client.get(key, "") for key in ("id", "ip", "user_agent", "profile")),
                  *(name_of(file) for file in event["files"])]
    return all(any(term in item.casefold() for item in searchable) for term in query.casefold().split())


def view(events, customer, query, page):
    clients = {event["client"]["id"]: event["client"] for event in events}
    totals = Counter(event["client"]["id"] for event in events)
    client_links = []
    for key, client in clients.items():
        current = ' aria-current="page"' if key == customer else ""
        client_links.append(
            f'<li><a href="{escape(url_for(key, query))}"{current}><strong>{value(client_title(client))}</strong>'
            f'<span>{value(client.get("user_agent"))}</span>'
            f'<small>{totals[key]} events · {value(key[:10])}</small></a></li>'
        )
    filtered = [event for event in events if (not customer or event["client"]["id"] == customer) and matches(event, query)]
    pages = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, pages)
    offset = (page - 1) * PAGE_SIZE
    cards = "".join(event_card(event) for event in filtered[offset:offset + PAGE_SIZE])
    shown = f"{offset + 1}–{min(offset + PAGE_SIZE, len(filtered))} of {len(filtered)}" if filtered else "0 events"
    paging = (f'<a href="{escape(url_for(customer, query, page - 1))}">Previous</a>' if page > 1 else "")
    if page < pages:
        paging += f'<a href="{escape(url_for(customer, query, page + 1))}">Next</a>'
    title, customer_card = "All uploads", ""
    if customer in clients:
        client = clients[customer]
        title = client_title(client)
        if customer != "legacy":
            summary = [("Customer ID", customer), ("User-Agent", client.get("user_agent")),
                       ("UA profile", client.get("profile"))]
            customer_card = f'<section class="customer">{attributes("Customer details", summary)}</section>'
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Customer uploads</title><link rel="stylesheet" href="/library.css"></head><body>'
        '<div class="bar"><a href="/">Customer uploads</a>'
        f'<form action="/" method="get"><input type="hidden" name="customer" value="{escape(customer)}">'
        f'<input name="q" type="search" value="{escape(query)}" aria-label="Search uploads" '
        'placeholder="Search file, IP or user agent"><button>Search</button></form></div>'
        '<div class="layout"><aside><h2>Customers</h2>'
        f'<a class="all" href="{escape(url_for(query=query))}">All customers <small>{len(clients)}</small></a>'
        f'<ul>{"".join(client_links)}</ul></aside><main><div class="section"><h1>{value(title)}</h1>'
        f'<span>{shown}</span></div>{customer_card}'
        + (cards or '<p class="empty-state">No upload events match this view.</p>')
        + (f'<nav aria-label="Pages">{paging}</nav>' if paging else "")
        + "</main></div></body></html>"
    )


class LibraryHandler(BaseHTTPRequestHandler):
    def reply(self, data, media, *, status=200, attachment=None):
        self.send_response(status)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        if attachment:
            self.send_header("Content-Disposition", f"attachment; filename=\"{attachment[0]}\"; filename*=UTF-8''{quote(attachment[1], safe='')}")
        self.end_headers()
        self.wfile.write(data)

    def download(self, key, filename):
        event = load_event(self.server.uploads, key)
        if event is None:
            return False
        files = {file["file"]: name_of(file) for file in event["files"]}
        files["receipt.json"] = "receipt.json"
        if filename not in files:
            return False
        path = self.server.uploads / key / filename
        if path.is_symlink() or not path.is_file():
            return False
        name = files[filename].replace("\\", "/").rsplit("/", 1)[-1]
        self.reply(path.read_bytes(), "application/octet-stream", attachment=(filename, name or filename))
        return True

    def do_GET(self):
        try:
            target = urlsplit(self.path)
            args = parse_qs(target.query, max_num_fields=12)
            page = max(1, int(args.get("page", ["1"])[0]))
        except ValueError:
            self.reply(b"Invalid request\n", "text/plain", status=400)
            return
        if target.path == "/":
            events = [event for path in self.server.uploads.iterdir()
                      if (event := load_event(self.server.uploads, path.name))] if self.server.uploads.is_dir() else []
            events.sort(key=lambda event: event.get("received_utc", ""), reverse=True)
            html = view(events, args.get("customer", [""])[0], args.get("q", [""])[0][:200], page)
            self.reply(html.encode("utf-8"), "text/html; charset=utf-8")
        elif target.path == "/healthz":
            self.reply(b"OK\n", "text/plain")
        elif target.path == "/library.css":
            self.reply(self.server.css, "text/css")
        else:
            match = re.fullmatch(r"/download/([^/]+)/([^/]+)", target.path)
            if not (match and self.download(*match.groups())):
                self.reply(b"Not found\n", "text/plain", status=404)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    with ThreadingHTTPServer((args.bind, args.port), LibraryHandler) as server:
        server.uploads = args.evidence / "uploads"
        server.css = Path(__file__).with_name("library.css").read_bytes()
        print(f"Upload browser listening on {server.server_address}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
