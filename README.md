Ultra-low-resource multi-IP network monitor for macOS, Windows, and Linux.

Raw ICMP + asyncio — no ping subprocess, no heavy dependencies.

Features
Concurrent multi-IP monitoring — pings every address in your list in parallel each cycle via raw ICMP sockets, with an automatic TCP-connect fallback when raw sockets aren't permitted (e.g. running without elevated privileges).
Live dashboard — sortable, filterable, resizable table with per-IP status, latency, packet loss, last downtime, uptime %, and poll count, plus a KPI strip summarizing the whole fleet.
Downtime tracking — records every down/recovery event per IP with duration, in Thai-formatted durations (e.g. 1 นาที 30 วินาที).
IP history groups — save named sets of IP addresses and reload them later instead of retyping.
Export reports — CSV or multi-sheet Excel (Summary, Downtime Detail, Activity Log) via openpyxl.
Adjustable poll interval and 4 font-size presets (Small → Extra Large) for different screen sizes.
Activity log with save-to-file support.
Light footprint — a single ~1,800-line Python file, no database, JSON persistence under your OS's app-support directory.
Requirements
Python 3.9+
macOS, Windows, or Linux
Install dependencies:

pip install -r requirements.txt
Note on raw ICMP: creating raw ICMP sockets typically requires elevated privileges (sudo on macOS/Linux, Administrator on Windows). Without them, MultiPing automatically falls back to a TCP-connect probe (ports 80/443/22) to determine reachability — latency numbers in that mode reflect TCP connect time, not ICMP round-trip time.

Running
python3 multiping.py
Building a standalone app (macOS)
A PyInstaller spec is included, bundling the icon, version metadata, and all dependencies:

pip install -r requirements.txt
pyinstaller MultiPing.spec
The built app lands in dist/MultiPing.app. (build_mac.sh is a simpler, one-file alternative build script.)

Prebuilt releases are available on the Releases page.

License
MIT — see LICENSE. Third-party license notices are included there as well.

Author
Sittichai Taykum · CCIE #67220 Facebook · GitHub
