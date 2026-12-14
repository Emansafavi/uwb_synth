"""Publish the last accepted range per anchor and tag with receiver-local age."""

import json
import math
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread

from range_filter import STALE_AFTER_S
from uwb_frame import MISSING_RANGE

# These identities are shared by the dashboard and the position consumer.
USB_ANCHOR = "anchor_a"
ANCHORS = (USB_ANCHOR, "anchor_b", "anchor_c")
_latest = {}
_lock = Lock()

# The local dashboard shows the two installation tags and polls the JSON view.
PAGE = b"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UWB ranges</title>
<style>
body { max-width: 42rem; margin: 3rem auto; padding: 0 1rem; font: 1rem system-ui; }
table { width: 100%; border-collapse: collapse; }
th, td { padding: .8rem; border-bottom: 1px solid #ccc; text-align: left; }
td { font-variant-numeric: tabular-nums; }
.stale { color: #885500; }
</style>
<h1>UWB ranges</h1>
<p id="status">Connecting...</p>
<table>
  <thead><tr><th>Anchor</th><th>Tag 0</th><th>Tag 1</th></tr></thead>
  <tbody>
    <tr><th scope="row">A (USB)</th><td id="anchor_a-0"></td><td id="anchor_a-1"></td></tr>
    <tr><th scope="row">B (Pi)</th><td id="anchor_b-0"></td><td id="anchor_b-1"></td></tr>
    <tr><th scope="row">C (Pi)</th><td id="anchor_c-0"></td><td id="anchor_c-1"></td></tr>
  </tbody>
</table>
<script>
const statusLabel = document.getElementById("status");
const cells = document.querySelectorAll("td[id]");

async function refresh() {
  // Render the last value for each pair and mark readings that have expired.
  try {
    const response = await fetch("/api/state", { cache: "no-store" });
    if (!response.ok) throw new Error(response.status);
    const { ranges } = await response.json();
    let fresh = 0;

    for (const cell of cells) {
      const reading = ranges[cell.id];
      cell.classList.toggle("stale", Boolean(reading && reading.stale));
      if (!reading) {
        cell.textContent = "Waiting";
      } else {
        const distance = reading.distance_m.toFixed(3) + " m";
        cell.textContent = reading.stale ? distance + " (stale)" : distance;
        if (!reading.stale) fresh += 1;
      }
    }

    statusLabel.textContent = fresh + " of " + cells.length + " ranges live";
  } catch {
    statusLabel.textContent = "Receiver disconnected";
  } finally {
    setTimeout(refresh, 250);
  }
}
refresh();
</script>
"""


def update_range(anchor, tag, seq, raw_mm, distance_m):
    """Validate and timestamp one candidate range, returning whether it was stored."""
    if (
        type(anchor) is not str or anchor not in ANCHORS
        or type(tag) is not int or not 0 <= tag <= 0xFFFF
        or type(seq) is not int or not 0 <= seq <= 0xFF
        or type(raw_mm) is not int or not 0 < raw_mm < MISSING_RANGE
        or type(distance_m) not in (int, float)
    ):
        return False
    try:
        distance_m = float(distance_m)
    except OverflowError:
        return False
    if not math.isfinite(distance_m) or not 0 <= distance_m < MISSING_RANGE / 1000:
        return False

    # Store only validated readings. Age starts when the receiver accepts them.
    with _lock:
        _latest[f"{anchor}-{tag}"] = {
            "anchor": anchor,
            "tag": tag,
            "seq": seq,
            "raw_mm": raw_mm,
            "distance_m": distance_m,
            "received_at": time.monotonic(),
        }
    return True


def snapshot():
    """Add age and staleness as of one clock sample and hide internal timestamps."""
    with _lock:
        now = time.monotonic()
        ranges = {}
        for key, reading in _latest.items():
            item = reading.copy()
            age = now - item.pop("received_at")
            item["age_s"] = round(age, 3)
            item["stale"] = age >= STALE_AFTER_S
            ranges[key] = item
    return {"ranges": ranges}


class Handler(BaseHTTPRequestHandler):
    """Serve the dashboard and its JSON API on the same origin."""

    def do_GET(self):
        """Return the requested view with caching disabled."""
        if self.path == "/":
            data, mime = PAGE, "text/html; charset=utf-8"
        elif self.path == "/api/state":
            data = json.dumps(snapshot()).encode("utf-8")
            mime = "application/json"
        else:
            self.send_error(404)
            return

        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        """Suppress repetitive dashboard poll logging."""


def start_state_server(port=8780):
    """Launch the loopback HTTP server and return it for lifecycle management."""
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    return server
