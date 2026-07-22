"""
╔══════════════════════════════════════════════════════════════════╗
║               MultiPing — Network Monitor v6.0                   ║
║  Author  : Sittichai Taykum  |  CCIE #67220                      ║
║  Facebook: facebook.com/neung.zap                                ║
║  GitHub  : github.com/neungzap/multiping                         ║
╚══════════════════════════════════════════════════════════════════╝
pip install customtkinter openpyxl psutil
"""

import asyncio
import csv
import ipaddress
import json
import os
import queue
import re
import signal
import socket
import struct
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
import psutil

try:
    import openpyxl
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

# ── Metadata ──────────────────────────────────────────────────────
APP_NAME    = "MultiPing"
APP_VERSION = "6.1.0"
AUTHOR      = "Sittichai Taykum"
CCIE        = "CCIE #67220"
FACEBOOK    = "facebook.com/neung.zap"
GITHUB      = "github.com/neungzap/multiping"

# ── Storage ───────────────────────────────────────────────────────
if sys.platform == "darwin":
    _BASE = Path.home() / "Library" / "Application Support" / "MultiPing"
elif sys.platform == "win32":
    _BASE = Path(os.getenv("APPDATA", str(Path.home()))) / "MultiPing"
else:
    _BASE = Path.home() / ".multiping"

_BASE.mkdir(parents=True, exist_ok=True)
HISTORY_FILE  = _BASE / "ip_history.json"
SETTINGS_FILE = _BASE / "settings.json"

# ── Table columns ─────────────────────────────────────────────────
TABLE_COLS = [
    ("ip",       "IP Address",    185, "w"),
    ("status",   "Status",        105, "center"),
    ("latency",  "Latency (ms)",  120, "center"),
    ("loss",     "Loss %",         82, "center"),
    ("downtime", "Last Downtime", 225, "w"),
    ("uptime",   "Uptime %",       92, "center"),
    ("polls",    "Polls",          68, "center"),
]

# ── Font presets ──────────────────────────────────────────────────
FONT_PRESETS = {
    "Small":       {"ui": 12, "mono": 11, "head": 11, "row_h": 28, "kpi_num": 24, "kpi_lbl": 10},
    "Medium":      {"ui": 14, "mono": 13, "head": 13, "row_h": 34, "kpi_num": 30, "kpi_lbl": 11},
    "Large":       {"ui": 16, "mono": 15, "head": 15, "row_h": 40, "kpi_num": 36, "kpi_lbl": 13},
    "Extra Large": {"ui": 18, "mono": 17, "head": 17, "row_h": 48, "kpi_num": 44, "kpi_lbl": 15},
}

# ── Theme (Day/Light only) ────────────────────────────────────────
C = {
    "bg":           "#f0f0f0",
    "surface":      "#ffffff",
    "surface2":     "#f8f8f8",
    "border":       "#e0e0e0",
    "grid_outer":   "#d0d0d0",   # กรอบนอกตาราง
    "grid_line":    "#cccccc",   # เส้นแบ่งแถว — เทาอ่อน ดูบางลงครึ่งหนึ่ง
    "hdr_bg":       "#f0f0f0",   # header row background
    "hdr_fg":       "#333333",   # header text
    "row_a":        "#ffffff",   # แถวคู่
    "row_b":        "#f7f7f7",   # แถวคี่
    "row_sel":      "#dcfce7",
    "blink_on":     "#e7fbee",   # Online  กระพริบ เขียว 10%
    "blink_off":    "#fbf0cb",   # Offline กระพริบ เหลือง 20%
    "accent":       "#16a34a",
    "accent_h":     "#15803d",
    "accent_dim":   "#dcfce7",
    "danger":       "#dc2626",
    "danger_h":     "#b91c1c",
    "success":      "#16a34a",
    "warn":         "#ca8a04",
    "text":         "#111111",
    "text2":        "#444444",
    "text_dim":     "#888888",
    "lb_bg":        "#ffffff",
    "lb_fg":        "#111111",
    "lb_sel":       "#dcfce7",
    "sash":         "#cccccc",
    "placeholder":  "#aaaaaa",
}

# ── Status text colours ───────────────────────────────────────────
STATUS_FG = {
    "Online":  "#16a34a",
    "Offline": "#dc2626",
    "Pending": "#ca8a04",
}


# ══════════════════════════════════════════════════════════════════
# Persistence
# ══════════════════════════════════════════════════════════════════

def load_history():
    try:
        return json.loads(HISTORY_FILE.read_text("utf-8"))
    except Exception:
        return []

def save_history(h):
    try:
        HISTORY_FILE.write_text(
            json.dumps(h, indent=2, ensure_ascii=False), "utf-8")
    except Exception:
        pass

def load_settings():
    d = {"font_size": "Medium", "interval": 3, "pane_h": 260, "pane_v": 480}
    try:
        d.update(json.loads(SETTINGS_FILE.read_text("utf-8")))
    except Exception:
        pass
    return d

def save_settings(s):
    try:
        SETTINGS_FILE.write_text(json.dumps(s, indent=2), "utf-8")
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════════
# ICMP ping — no subprocess
# ══════════════════════════════════════════════════════════════════

def _checksum(data):
    s, n = 0, len(data) % 2
    for i in range(0, len(data) - n, 2):
        s += data[i] + (data[i + 1] << 8)
    if n:
        s += data[-1]
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF

def _sync_ping(host, timeout):
    try:
        dest = socket.gethostbyname(host)
    except socket.gaierror:
        return None
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)
        sock.settimeout(timeout)
        seq = int(time.time() * 1000) % 65535
        hdr = struct.pack("bbHHh", 8, 0, 0, 1, seq)
        pay = b"mping" + b"\x00" * 11
        pkt = struct.pack("bbHHh", 8, 0, _checksum(hdr + pay), 1, seq) + pay
        t0  = time.perf_counter()
        sock.sendto(pkt, (dest, 0))
        try:
            sock.recvfrom(1024)
            return (time.perf_counter() - t0) * 1000
        except socket.timeout:
            return None
    except PermissionError:
        return _tcp_probe(dest, timeout)
    finally:
        if sock:
            try: sock.close()
            except: pass

def _tcp_probe(host, timeout):
    for port in (80, 443, 22):
        try:
            s  = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(timeout)
            t0 = time.perf_counter()
            rc = s.connect_ex((host, port))
            lat = (time.perf_counter() - t0) * 1000
            s.close()
            if rc in (0, 111):
                return lat
        except OSError:
            continue
    return None

async def async_ping(host, timeout=1.5):
    return await asyncio.get_event_loop().run_in_executor(
        None, _sync_ping, host, timeout)


# ══════════════════════════════════════════════════════════════════
# IP parser
# ══════════════════════════════════════════════════════════════════

_IP_RE = re.compile(
    r"\b((?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}"
    r"(?:25[0-5]|2[0-4]\d|[01]?\d\d?))\b")

def parse_ips(raw):
    seen, out = set(), []
    for ip in _IP_RE.findall(raw):
        if ip not in seen:
            try:
                ipaddress.IPv4Address(ip)
                seen.add(ip); out.append(ip)
            except ValueError:
                pass
    return out

def sort_ips(ips):
    return sorted(ips, key=lambda ip: tuple(int(x) for x in ip.split(".")))

def fmt_duration(seconds):
    s = int(round(float(seconds)))
    if s < 60:   return f"{s} วินาที"
    m, s = divmod(s, 60)
    if m < 60:   return f"{m} นาที {s} วินาที"
    h, m = divmod(m, 60)
    return f"{h} ชั่วโมง {m} นาที {s} วินาที"


# ══════════════════════════════════════════════════════════════════
# Ping engine
# ══════════════════════════════════════════════════════════════════

class PingEngine:
    def __init__(self, cb, interval=3.0):
        self._cb = cb; self._interval = max(1.0, interval)
        self._ips = []; self._loop = None
        self._thread = None; self._running = False

    def set_ips(self, ips):    self._ips = list(ips)
    def set_interval(self, s): self._interval = max(1.0, s)
    @property
    def running(self):         return self._running

    def start(self):
        if self._running: return
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._loop and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._loop.stop)
        # Don't join() here — the background thread may still be waiting on
        # blocking socket I/O (TCP-probe fallback) for a couple of seconds,
        # and joining would freeze the GUI thread that called stop(). The
        # thread is a daemon and will exit on its own shortly.
        self._thread = None

    def _run(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._forever())
        except Exception:
            pass
        finally:
            self._loop.close()
            self._running = False

    async def _forever(self):
        while self._running:
            ips = list(self._ips)
            if ips:
                results = await asyncio.gather(
                    *[async_ping(ip) for ip in ips],
                    return_exceptions=True)
                for ip, res in zip(ips, results):
                    try:
                        self._cb(ip, res if isinstance(res, (float, int)) else None)
                    except Exception:
                        pass
            await asyncio.sleep(self._interval)


# ══════════════════════════════════════════════════════════════════
# Frame-based Table Widget
# ══════════════════════════════════════════════════════════════════

class FrameTable(tk.Frame):
    """
    Custom table with real horizontal grid lines.
    Uses tk.Frame rows — no ttk.Treeview.
    """

    def __init__(self, master, font_mono, row_height, **kw):
        super().__init__(master, bg=C["surface"], **kw)
        self._font_mono  = font_mono
        self._row_height = row_height
        self._font_head  = ("Segoe UI", font_mono - 1, "bold")

        # Column widths — copy from TABLE_COLS, user can resize
        self._col_widths = [w for _, _, w, _ in TABLE_COLS]

        # Drag state for column resize
        self._drag_col   = -1       # column index being dragged
        self._drag_x0    = 0        # mouse x at drag start
        self._drag_w0    = 0        # column width at drag start

        self._rows: dict = {}
        self._order: list = []
        self._sort_col  = "ip"
        self._sort_asc  = True
        self._filter_q  = ""
        self._blink_ph  = False

        self._build()

    # ── Build ─────────────────────────────────────────────────────

    def _build(self):
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Column header row — sits above canvas
        self._hdr_frame = tk.Frame(self, bg=C["hdr_bg"],
                                    highlightthickness=0)
        self._hdr_frame.grid(row=0, column=0, sticky="ew",
                              padx=0, pady=(0, 1))   # 1px gap = top grid line
        self._build_headers()

        # Scrollable canvas for data rows
        scroll_wrap = tk.Frame(self, bg=C["surface"])
        scroll_wrap.grid(row=1, column=0, sticky="nsew")
        scroll_wrap.grid_rowconfigure(0, weight=1)
        scroll_wrap.grid_columnconfigure(0, weight=1)

        self._canvas = tk.Canvas(
            scroll_wrap, bg=C["surface"],
            highlightthickness=0, bd=0)
        self._vsb = ttk.Scrollbar(
            scroll_wrap, orient="vertical",
            command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=self._vsb.set)

        self._canvas.grid(row=0, column=0, sticky="nsew")
        self._vsb.grid(row=0, column=1, sticky="ns")

        # Body frame bg = grid_line (#333333) → ช่อง pady 1px ระหว่าง row
        # แสดงเป็นเส้นสีเข้มแบ่งทุก IP Address
        self._body = tk.Frame(self._canvas, bg=C["grid_line"])
        self._win  = self._canvas.create_window(
            (0, 0), window=self._body, anchor="nw")

        self._body.bind("<Configure>", self._on_body_cfg)
        self._canvas.bind("<Configure>", self._on_canvas_cfg)
        self._canvas.bind("<MouseWheel>",  self._on_wheel)
        self._canvas.bind("<Button-4>",    self._on_wheel)   # Linux scroll up
        self._canvas.bind("<Button-5>",    self._on_wheel)   # Linux scroll down

    def _build_headers(self):
        for w in self._hdr_frame.winfo_children():
            w.destroy()

        for i, (cid, label, _, anchor) in enumerate(TABLE_COLS):
            w = self._col_widths[i]      # ใช้ความกว้างที่ user ปรับไว้

            sort_ind = ""
            if cid == self._sort_col:
                sort_ind = "  ▲" if self._sort_asc else "  ▼"

            # Header cell container
            cell = tk.Frame(self._hdr_frame, bg=C["hdr_bg"])
            cell.grid(row=0, column=i, sticky="ew", padx=(0, 1))
            self._hdr_frame.grid_columnconfigure(i, weight=1, minsize=w)

            # Header label (sort on click)
            lbl = tk.Label(
                cell,
                text=label + sort_ind,
                font=self._font_head,
                bg=C["hdr_bg"], fg=C["hdr_fg"],
                anchor="center",
                padx=6, pady=5,
                cursor="hand2",
            )
            lbl.pack(side="left", fill="both", expand=True)
            lbl.bind("<Button-1>", lambda e, c=cid: self._on_sort(c))

            # Drag handle — แถบ 4px ขอบขวา cursor=↔
            # ไม่ผูกกับ sort เพื่อไม่ให้ชนกัน
            handle = tk.Frame(cell, width=5, bg=C["grid_line"],
                               cursor="sb_h_double_arrow")
            handle.pack(side="right", fill="y")
            handle.bind("<ButtonPress-1>",
                         lambda e, idx=i: self._col_drag_start(e, idx))
            handle.bind("<B1-Motion>",   self._col_drag_motion)
            handle.bind("<ButtonRelease-1>", self._col_drag_end)

    def _on_body_cfg(self, _):
        self._canvas.configure(
            scrollregion=self._canvas.bbox("all"))

    def _on_canvas_cfg(self, e):
        self._canvas.itemconfig(self._win, width=e.width)

    def _on_wheel(self, e):
        if e.num == 4:
            self._canvas.yview_scroll(-1, "units")
        elif e.num == 5:
            self._canvas.yview_scroll(1, "units")
        else:
            self._canvas.yview_scroll(int(-1*(e.delta/120)), "units")

    # ── Column resize ─────────────────────────────────────────────

    def _col_drag_start(self, event, col_idx: int):
        self._drag_col = col_idx
        self._drag_x0  = event.x_root
        self._drag_w0  = self._col_widths[col_idx]

    def _col_drag_motion(self, event):
        if self._drag_col < 0:
            return
        delta    = event.x_root - self._drag_x0
        new_w    = max(50, self._drag_w0 + delta)
        self._apply_col_width(self._drag_col, new_w)

    def _col_drag_end(self, event):
        self._drag_col = -1

    def _apply_col_width(self, col_idx: int, new_w: int):
        """อัปเดต column width บน header + ทุก row พร้อมกัน"""
        self._col_widths[col_idx] = new_w

        # Header
        self._hdr_frame.grid_columnconfigure(col_idx, minsize=new_w, weight=1)

        # ทุก row
        for data in self._rows.values():
            inner = data.get("inner")
            if inner and inner.winfo_exists():
                inner.grid_columnconfigure(col_idx, minsize=new_w, weight=1)

    # ── Sort ──────────────────────────────────────────────────────

    def _on_sort(self, col):
        self._sort_asc = (not self._sort_asc
                          if self._sort_col == col else True)
        self._sort_col = col
        self._build_headers()
        self._rerender()

    def _sorted_filtered(self):
        q   = self._filter_q.lower()
        ips = [ip for ip in self._rows
               if (not q or q in ip.lower())]
        col_ids = [c[0] for c in TABLE_COLS]
        idx = col_ids.index(self._sort_col) \
              if self._sort_col in col_ids else 0

        def key(ip):
            vals = self._rows[ip].get("values", [])
            v    = vals[idx] if idx < len(vals) else ""
            try:
                return float(str(v).replace(" ms","")
                             .replace("%","")
                             .replace("—","9999")
                             .replace("Timeout","9999")
                             .replace("Pending","9999"))
            except Exception:
                return str(v).lower()

        ips.sort(key=key, reverse=not self._sort_asc)
        return ips

    # ── Render ────────────────────────────────────────────────────

    def _rerender(self):
        """Rebuild ALL rows in body frame."""
        for w in self._body.winfo_children():
            w.destroy()
        # Clear stored frame refs (they're destroyed)
        for ip in self._rows:
            self._rows[ip]["inner"]  = None
            self._rows[ip]["labels"] = []

        self._order = self._sorted_filtered()
        for i, ip in enumerate(self._order):
            self._create_row_widget(i, ip)

        self._body.update_idletasks()
        self._canvas.configure(
            scrollregion=self._canvas.bbox("all"))

    def _row_bg(self, idx, status, blink_phase=False):
        if blink_phase:
            if status == "Online":  return C["blink_on"]
            if status == "Offline": return C["blink_off"]
        return C["row_a"] if idx % 2 == 0 else C["row_b"]

    def _create_row_widget(self, idx, ip):
        data   = self._rows[ip]
        status = data.get("status", "Pending")
        values = data.get("values", [""] * len(TABLE_COLS))
        bg     = self._row_bg(idx, status)

        # Outer frame — bg = grid_line, creates 1px bottom line
        outer = tk.Frame(self._body, bg=C["grid_line"],
                          highlightthickness=0)
        outer.pack(fill="x", pady=(0, 1))   # ← 1px gap = horizontal line
        outer.pack_configure(padx=0)

        # Inner frame bg = grid_line → ช่อง padx 1px ขวาของแต่ละ label
        # แสดงเป็นเส้นตั้งสี #cccccc กั้นระหว่างคอลัมน์
        inner = tk.Frame(outer, bg=C["grid_line"], highlightthickness=0)
        inner.pack(fill="x", padx=0, pady=0)

        labels = []
        for i, (cid, label, width, anchor) in enumerate(TABLE_COLS):
            val = values[i] if i < len(values) else ""
            # IP = bold black; others = status colour
            if cid == "ip":
                fg   = C["text"]
                font = ("Courier New", self._font_mono, "bold")
            else:
                fg   = STATUS_FG.get(status, C["text"])
                font = ("Courier New", self._font_mono)

            lbl = tk.Label(
                inner,
                text=str(val),
                font=font,
                bg=bg, fg=fg,
                anchor=anchor,
                padx=8,
                pady=0,
                height=1,
            )
            # 1px right gap between cells = vertical line
            lbl.grid(row=0, column=i, sticky="nsew",
                     padx=(0, 1), ipady=4)
            # ใช้ความกว้างที่ user ปรับไว้ ไม่ใช่ค่า default
            inner.grid_columnconfigure(
                i, weight=1, minsize=self._col_widths[i])
            labels.append(lbl)

        data["inner"]  = inner
        data["labels"] = labels
        data["_idx"]   = idx

    # ── Public API ────────────────────────────────────────────────

    def upsert(self, ip, values, status="Pending"):
        """Add or update a row."""
        self._rows[ip] = {
            "values": list(values),
            "status": status,
            "inner":  None,
            "labels": [],
            "_idx":   0,
        }
        self._rerender()

    def update_row(self, ip, values, status):
        """Update row data and refresh widgets in-place (no full rerender)."""
        if ip not in self._rows:
            return
        self._rows[ip]["values"] = list(values)
        self._rows[ip]["status"] = status

        inner  = self._rows[ip].get("inner")
        labels = self._rows[ip].get("labels", [])
        idx    = self._rows[ip].get("_idx", 0)
        bg     = self._row_bg(idx, status)

        if inner and inner.winfo_exists():
            # inner frame bg = grid_line เสมอ (เส้นตั้งระหว่างคอลัมน์)
            inner.configure(bg=C["grid_line"])
            for i, lbl in enumerate(labels):
                if not lbl.winfo_exists():
                    continue
                val = values[i] if i < len(values) else ""
                cid = TABLE_COLS[i][0]
                if cid == "ip":
                    fg   = C["text"]
                    font = ("Courier New", self._font_mono, "bold")
                else:
                    fg   = STATUS_FG.get(status, C["text"])
                    font = ("Courier New", self._font_mono)
                lbl.configure(text=str(val), bg=bg, fg=fg, font=font)
        else:
            # Widget gone — full rerender
            self._rerender()

    def remove(self, ip):
        if ip in self._rows:
            del self._rows[ip]
            self._rerender()

    def exists(self, ip):
        return ip in self._rows

    def set_filter(self, q):
        self._filter_q = q
        self._rerender()

    def all_ips(self):
        return list(self._rows.keys())

    def set_blink(self, ip, phase):
        """Directly update row background for blink effect."""
        if ip not in self._rows:
            return
        data   = self._rows[ip]
        status = data.get("status", "Pending")
        inner  = data.get("inner")
        labels = data.get("labels", [])
        idx    = data.get("_idx", 0)

        bg = self._row_bg(idx, status, blink_phase=phase)
        if inner and inner.winfo_exists():
            # inner frame bg คง grid_line — เฉพาะ label เปลี่ยน bg
            inner.configure(bg=C["grid_line"])
            for i, lbl in enumerate(labels):
                if lbl.winfo_exists():
                    lbl.configure(bg=bg)

    def reset_blink(self):
        """Reset all rows to normal background."""
        for ip, data in self._rows.items():
            status = data.get("status", "Pending")
            inner  = data.get("inner")
            labels = data.get("labels", [])
            idx    = data.get("_idx", 0)
            bg     = self._row_bg(idx, status, blink_phase=False)
            if inner and inner.winfo_exists():
                inner.configure(bg=C["grid_line"])
                for lbl in labels:
                    if lbl.winfo_exists():
                        lbl.configure(bg=bg)

    def winfo_exists(self):
        try:
            return bool(super().winfo_exists())
        except Exception:
            return False


# ══════════════════════════════════════════════════════════════════
# Application
# ══════════════════════════════════════════════════════════════════

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("green")


class MultiPingApp(ctk.CTk):

    def __init__(self):
        super().__init__()
        self._cfg      = load_settings()
        self._history  = load_history()
        self._ip_data  = {}
        self._log_buf  = []
        self._ui_queue = queue.Queue()
        self._engine   = PingEngine(
            self._on_ping_result,
            float(self._cfg.get("interval", 3)))
        self._fkey     = self._cfg.get("font_size", "Medium")
        self._blink_id = None
        self._blink_ph = False
        self._proc     = psutil.Process(os.getpid())
        self._res_id   = None
        self._sort_col = "ip"
        self._sort_asc = True

        self.title(f"{APP_NAME}  ·  {AUTHOR}  ·  {CCIE}")
        self.geometry("1320x840")
        self.minsize(1000, 660)

        self._iv = tk.StringVar(value=str(self._cfg.get("interval", 3)))
        self._fv = tk.StringVar(value=self._fkey)
        self._sv = tk.StringVar()
        self._sv.trace_add("write", lambda *_: self._on_search())

        self._build()
        self._start_resource_monitor()
        self._drain_ui_queue()

        if sys.platform != "win32":
            try:
                signal.signal(signal.SIGHUP, self._on_sighup)
            except Exception:
                pass

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    @property
    def F(self): return FONT_PRESETS[self._fkey]

    # ══════════════════════════════════════════════════════════════
    # Build UI
    # ══════════════════════════════════════════════════════════════

    def _build(self):
        self.configure(fg_color=C["bg"])
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_navbar()
        self._build_body()
        self._build_statusbar()

    # ── Navbar ────────────────────────────────────────────────────

    def _build_navbar(self):
        nav = tk.Frame(self, bg=C["surface"],
                        highlightthickness=1,
                        highlightbackground=C["border"])
        nav.grid(row=0, column=0, sticky="ew")

        inner = tk.Frame(nav, bg=C["surface"])
        inner.pack(fill="x", padx=14, pady=8)

        # Logo
        logo = tk.Frame(inner, bg=C["surface"])
        logo.pack(side="left", padx=(0, 24))
        tk.Label(logo, text="◈", font=("Segoe UI", 17),
                  bg=C["surface"], fg=C["accent"]).pack(side="left")
        tk.Label(logo, text=f"  {APP_NAME}",
                  font=("Segoe UI", 15, "bold"),
                  bg=C["surface"], fg=C["text"]).pack(side="left")

        # Interval
        tk.Label(inner, text="Interval (s)",
                  font=("Segoe UI", 12),
                  bg=C["surface"], fg=C["text_dim"]).pack(side="left", padx=(0, 6))
        ctk.CTkEntry(
            inner, textvariable=self._iv,
            width=52, height=30, corner_radius=6,
            font=ctk.CTkFont(size=12),
            fg_color=C["surface2"],
            border_width=1, border_color=C["border"],
            text_color=C["text"],
            justify="center",
        ).pack(side="left", padx=(0, 20))

        # Font size
        tk.Label(inner, text="Font",
                  font=("Segoe UI", 12),
                  bg=C["surface"], fg=C["text_dim"]).pack(side="left", padx=(0, 4))
        ctk.CTkOptionMenu(
            inner, values=list(FONT_PRESETS.keys()),
            variable=self._fv, width=130, height=30,
            font=ctk.CTkFont(size=12),
            fg_color=C["surface2"],
            button_color=C["border"],
            button_hover_color=C["accent_dim"],
            text_color=C["text"],
            command=lambda _: self._on_font(),
        ).pack(side="left", padx=(0, 20))

        # Right buttons
        right = tk.Frame(inner, bg=C["surface"])
        right.pack(side="right")

        self._ghost_btn(right, "⬇ Export", self._export).pack(side="left", padx=3)
        self._ghost_btn(right, "About",    self._show_about).pack(side="left", padx=3)

        tk.Frame(right, width=1, bg=C["border"]).pack(
            side="left", fill="y", padx=8, pady=4)

        self._start_btn = ctk.CTkButton(
            right, text="▶  Start",
            width=96, height=30, corner_radius=6,
            fg_color=C["accent"], hover_color=C["accent_h"],
            text_color="#ffffff",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._do_start)
        self._start_btn.pack(side="left", padx=3)

        self._stop_btn = ctk.CTkButton(
            right, text="⏹  Stop",
            width=96, height=30, corner_radius=6,
            fg_color=C["border"], hover_color=C["border"],
            text_color=C["text_dim"],
            font=ctk.CTkFont(size=13, weight="bold"),
            state="disabled",
            command=self._do_stop)
        self._stop_btn.pack(side="left", padx=3)

    # ── Body ──────────────────────────────────────────────────────

    def _build_body(self):
        body = tk.Frame(self, bg=C["bg"])
        body.grid(row=1, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)

        self._h_pane = tk.PanedWindow(
            body, orient=tk.HORIZONTAL,
            bg=C["sash"], sashwidth=6,
            sashrelief=tk.RAISED,
            handlesize=0, showhandle=False,
            opaqueresize=True)
        self._h_pane.grid(row=0, column=0, sticky="nsew")
        self._h_pane.bind("<Enter>",
                           lambda e: self._h_pane.configure(
                               cursor="sb_h_double_arrow"))
        self._h_pane.bind("<Leave>",
                           lambda e: self._h_pane.configure(cursor=""))

        sb_frame   = tk.Frame(self._h_pane, bg=C["surface"])
        main_frame = tk.Frame(self._h_pane, bg=C["bg"])
        self._h_pane.add(sb_frame,   minsize=200,
                          width=int(self._cfg.get("pane_h", 260)))
        self._h_pane.add(main_frame, minsize=500)

        self._build_sidebar(sb_frame)
        self._build_main(main_frame)

    # ── Sidebar ───────────────────────────────────────────────────

    def _build_sidebar(self, parent):
        F = self.F
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(2, weight=2)
        parent.grid_rowconfigure(7, weight=1)

        sh1 = tk.Frame(parent, bg=C["surface"])
        sh1.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 4))
        tk.Label(sh1, text="⌨", font=("Segoe UI", 13),
                  bg=C["surface"], fg=C["accent"]).pack(side="left")
        self._lbl_ip = tk.Label(sh1, text="  IP Addresses",
                                 font=("Segoe UI", F["head"], "bold"),
                                 bg=C["surface"], fg=C["text"])
        self._lbl_ip.pack(side="left")

        ip_wrap = tk.Frame(parent, bg=C["border"])
        ip_wrap.grid(row=2, column=0, padx=12, pady=(0, 4), sticky="nsew")
        self._ip_box = tk.Text(
            ip_wrap, wrap="none", relief="flat", bd=0,
            font=("Courier New", F["mono"]),
            bg=C["surface"], fg=C["text"],
            insertbackground=C["text"],
            selectbackground=C["accent_dim"],
            highlightthickness=1,
            highlightbackground=C["border"],
            highlightcolor=C["accent"],
            padx=6, pady=4)
        self._ip_box.pack(fill="both", expand=True, padx=1, pady=1)
        self._ip_box.bind("<KeyRelease>", lambda _: self._upd_count())

        self._lbl_count = tk.Label(
            parent, text="0 IP",
            font=("Segoe UI", 11),
            bg=C["surface"], fg=C["text_dim"])
        self._lbl_count.grid(row=3, column=0, padx=14, sticky="w")

        br = tk.Frame(parent, bg=C["surface"])
        br.grid(row=4, column=0, padx=12, pady=8, sticky="ew")
        for text, cmd, pri in [
            ("Sort",  self._sort_ips,  False),
            ("Apply", self._apply_ips, True),
            ("Clear", self._clear_ips, False),
        ]:
            self._make_btn(br, text, cmd, pri).pack(side="left", padx=2)

        tk.Frame(parent, height=1, bg=C["border"]).grid(
            row=5, column=0, sticky="ew", padx=12, pady=6)

        sh2 = tk.Frame(parent, bg=C["surface"])
        sh2.grid(row=6, column=0, sticky="ew", padx=12, pady=(0, 4))
        tk.Label(sh2, text="🕐", font=("Segoe UI", 12),
                  bg=C["surface"], fg=C["accent"]).pack(side="left")
        self._lbl_hist = tk.Label(sh2, text="  History",
                                   font=("Segoe UI", F["head"], "bold"),
                                   bg=C["surface"], fg=C["text"])
        self._lbl_hist.pack(side="left")
        self._ghost_btn(sh2, "+ Save", self._save_hist,
                         small=True).pack(side="right")

        lb_wrap = tk.Frame(parent, bg=C["border"])
        lb_wrap.grid(row=7, column=0, padx=12, pady=(0, 14), sticky="nsew")
        lb_wrap.grid_rowconfigure(0, weight=1)
        lb_wrap.grid_columnconfigure(0, weight=1)

        self._hist_lb = tk.Listbox(
            lb_wrap,
            bg=C["lb_bg"], fg=C["lb_fg"],
            selectbackground=C["lb_sel"],
            selectforeground=C["text"],
            activestyle="none", relief="flat", bd=0,
            highlightthickness=0,
            font=("Segoe UI", F["ui"]))
        self._hist_lb.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        sb2 = ttk.Scrollbar(lb_wrap, orient="vertical",
                              command=self._hist_lb.yview)
        self._hist_lb.configure(yscrollcommand=sb2.set)
        sb2.grid(row=0, column=1, sticky="ns")
        self._hist_lb.bind("<Double-Button-1>", self._load_hist)
        self._hist_lb.bind("<Button-3>",        self._hist_ctx)
        self._rebuild_hist()

    # ── Main ──────────────────────────────────────────────────────

    def _build_main(self, parent):
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        self._build_kpi(parent)

        self._v_pane = tk.PanedWindow(
            parent, orient=tk.VERTICAL,
            bg=C["sash"], sashwidth=6,
            sashrelief=tk.RAISED,
            handlesize=0, showhandle=False,
            opaqueresize=True)
        self._v_pane.grid(row=1, column=0, sticky="nsew",
                           padx=12, pady=(8, 8))
        parent.update_idletasks()
        self._v_pane.bind("<Enter>",
                           lambda e: self._v_pane.configure(
                               cursor="sb_v_double_arrow"))
        self._v_pane.bind("<Leave>",
                           lambda e: self._v_pane.configure(cursor=""))

        tbl_frame = tk.Frame(self._v_pane, bg=C["bg"])
        log_frame = tk.Frame(self._v_pane, bg=C["bg"])
        self._v_pane.add(tbl_frame, minsize=120, stretch="always",
                          height=int(self._cfg.get("pane_v", 440)))
        self._v_pane.add(log_frame, minsize=100, stretch="always")

        self._build_table_section(tbl_frame)
        self._build_log(log_frame)

    # ── KPI strip ─────────────────────────────────────────────────

    def _build_kpi(self, parent):
        F = self.F
        strip = tk.Frame(parent, bg=C["bg"])
        strip.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))

        defs = [
            ("Total IPs",    "0",     C["text"],     "🖥"),
            ("Online",       "0",     C["success"],  "✓"),
            ("Offline",      "0",     C["danger"],   "✗"),
            ("Avg Uptime",   "—",     C["text"],     "↑"),
            ("Avg Latency",  "— ms",  C["text"],     "⚡"),
            ("Packets Lost", "0",     C["text_dim"], "⚠"),
        ]
        self._kpi_lbls = {}
        for i, (label, val, color, icon) in enumerate(defs):
            card = ctk.CTkFrame(strip, fg_color=C["surface"],
                                 corner_radius=10,
                                 border_width=1, border_color=C["border"])
            card.grid(row=0, column=i, padx=5, sticky="nsew")
            strip.grid_columnconfigure(i, weight=1)

            top = tk.Frame(card, bg=C["surface"])
            top.pack(fill="x", padx=14, pady=(12, 2))
            badge = tk.Label(top, text=icon, font=("Segoe UI", 12),
                              bg=C["accent_dim"], fg=C["accent"],
                              width=2, height=1)
            badge.pack(side="left")
            tk.Label(top, text=f"  {label}",
                      font=("Segoe UI", F["kpi_lbl"]),
                      bg=C["surface"], fg=C["text_dim"]).pack(side="left")

            num = tk.Label(card, text=val,
                            font=("Segoe UI", F["kpi_num"], "bold"),
                            bg=C["surface"], fg=color)
            num.pack(padx=14, pady=(0, 12), anchor="w")
            self._kpi_lbls[label] = num

    # ── Table section ─────────────────────────────────────────────

    def _build_table_section(self, parent):
        F = self.F
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        # Header row
        hdr = tk.Frame(parent, bg=C["bg"])
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 6))

        self._lbl_dash = tk.Label(
            hdr, text="📊  Dashboard",
            font=("Segoe UI", F["head"] + 1, "bold"),
            bg=C["bg"], fg=C["text"])
        self._lbl_dash.pack(side="left")

        self._ghost_btn(hdr, "✕ Clear Filter",
                         self._clear_filter, small=True
                         ).pack(side="right", padx=(4, 0))

        self._search_entry = ctk.CTkEntry(
            hdr, textvariable=self._sv,
            placeholder_text="Search IP…",
            width=180, height=28, corner_radius=6,
            font=ctk.CTkFont(size=12),
            fg_color=C["surface"],
            border_width=1, border_color=C["border"],
            text_color=C["text"])
        self._search_entry.pack(side="right")

        # Outer border frame (black)
        outer = tk.Frame(parent, bg=C["grid_outer"])
        outer.grid(row=1, column=0, sticky="nsew")
        outer.grid_rowconfigure(0, weight=1)
        outer.grid_columnconfigure(0, weight=1)

        # Placeholder
        self._placeholder = tk.Label(
            outer,
            text="Enter IP addresses on the left, then press  Apply",
            font=("Segoe UI", 13),
            bg=C["surface"], fg=C["placeholder"])
        self._placeholder.grid(row=0, column=0,
                                sticky="nsew", padx=1, pady=1)

        # FrameTable — hidden until Apply
        self._ftable = FrameTable(
            outer,
            font_mono=F["mono"],
            row_height=F["row_h"],
        )
        self._ftable.grid(row=0, column=0, sticky="nsew",
                           padx=1, pady=1)
        self._ftable.grid_remove()   # hidden until Apply

    def _show_table(self):
        self._placeholder.grid_remove()
        self._ftable.grid()

    # ── Log ───────────────────────────────────────────────────────

    def _build_log(self, parent):
        F = self.F
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        hdr = tk.Frame(parent, bg=C["bg"])
        hdr.grid(row=0, column=0, sticky="ew", pady=(6, 4))

        self._lbl_log = tk.Label(
            hdr, text="📋  Activity Log",
            font=("Segoe UI", F["head"] + 1, "bold"),
            bg=C["bg"], fg=C["text"])
        self._lbl_log.pack(side="left")

        self._ghost_btn(hdr, "Clear",    self._clear_log,
                         small=True).pack(side="right", padx=(3, 0))
        self._ghost_btn(hdr, "Save Log", self._save_log,
                         small=True).pack(side="right", padx=(3, 0))

        lw = tk.Frame(parent, bg=C["border"])
        lw.grid(row=1, column=0, sticky="nsew")
        lw.grid_rowconfigure(0, weight=1)
        lw.grid_columnconfigure(0, weight=1)

        self._log_box = tk.Text(
            lw, wrap="none", relief="flat", bd=0,
            font=("Courier New", F["mono"]),
            bg=C["surface"], fg=C["text"],
            state="disabled",
            highlightthickness=0,
            padx=6, pady=4)
        self._log_box.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        self._log_box.tag_configure("offline", foreground=C["danger"])
        self._log_box.tag_configure("online",  foreground=C["success"])
        self._log_box.tag_configure("detail",  foreground=C["text_dim"])
        self._log_box.tag_configure("system",  foreground=C["text_dim"])

        lsb = ttk.Scrollbar(lw, orient="vertical",
                              command=self._log_box.yview)
        self._log_box.configure(yscrollcommand=lsb.set)
        lsb.grid(row=0, column=1, sticky="ns")

    # ── Statusbar ─────────────────────────────────────────────────

    def _build_statusbar(self):
        sb = tk.Frame(self, bg=C["surface"],
                       highlightthickness=1,
                       highlightbackground=C["border"])
        sb.grid(row=2, column=0, sticky="ew")

        self._dot = tk.Label(
            sb, text="● Stopped",
            font=("Segoe UI", 11, "bold"),
            bg=C["surface"], fg=C["text_dim"])
        self._dot.pack(side="left", padx=12, pady=5)

        tk.Frame(sb, width=1, bg=C["border"]).pack(
            side="left", fill="y", pady=4)

        self._status_msg = tk.Label(
            sb, text="Ready — enter IPs and press  Apply",
            font=("Segoe UI", 11),
            bg=C["surface"], fg=C["text_dim"])
        self._status_msg.pack(side="left", padx=10)

        right_sb = tk.Frame(sb, bg=C["surface"])
        right_sb.pack(side="right", padx=12)

        # Author + CCIE — แสดงอย่างเดียว
        tk.Label(right_sb,
                  text=f"{AUTHOR}  ·  {CCIE}",
                  font=("Segoe UI", 10),
                  bg=C["surface"], fg=C["border"]
                  ).pack(side="right", padx=(0, 4))

        tk.Label(right_sb, text="·",
                  font=("Segoe UI", 10),
                  bg=C["surface"], fg=C["border"]
                  ).pack(side="right")

        # Facebook + GitHub — คลิกเพื่อ copy
        _link_text = f"{FACEBOOK}  ·  {GITHUB}"
        _copy_text  = f"{FACEBOOK}\n{GITHUB}"
        sb_link = tk.Label(right_sb,
                            text=_link_text,
                            font=("Segoe UI", 10, "underline"),
                            bg=C["surface"], fg=C["accent"],
                            cursor="hand2")
        sb_link.pack(side="right", padx=(4, 0))

        def _sb_copy(e):
            self.clipboard_clear()
            self.clipboard_append(_copy_text)
            sb_link.configure(fg=C["success"], text="✓ Copied!")
            sb_link.after(1500, lambda: sb_link.configure(
                fg=C["accent"], text=_link_text))

        sb_link.bind("<Button-1>", _sb_copy)
        sb_link.bind("<Button-3>", _sb_copy)

        tk.Frame(right_sb, width=1, bg=C["border"]).pack(
            side="right", fill="y", pady=4, padx=6)

        self._lbl_ram = tk.Label(right_sb, text="RAM: — MB",
                                  font=("Segoe UI", 11),
                                  bg=C["surface"], fg=C["text_dim"])
        self._lbl_ram.pack(side="right")

        tk.Frame(right_sb, width=1, bg=C["border"]).pack(
            side="right", fill="y", pady=4, padx=6)

        self._lbl_cpu = tk.Label(right_sb, text="CPU: — %",
                                  font=("Segoe UI", 11),
                                  bg=C["surface"], fg=C["text_dim"])
        self._lbl_cpu.pack(side="right")

    # ══════════════════════════════════════════════════════════════
    # Button helpers
    # ══════════════════════════════════════════════════════════════

    def _ghost_btn(self, parent, text, cmd, small=False):
        h = 24 if small else 30
        fs = 11 if small else 12
        return ctk.CTkButton(
            parent, text=text,
            width=0, height=h, corner_radius=6,
            fg_color="transparent",
            border_width=1, border_color=C["border"],
            text_color=C["text2"], hover_color=C["surface2"],
            font=ctk.CTkFont(size=fs),
            command=cmd)

    def _make_btn(self, parent, text, cmd, primary, small=False):
        h = 24 if small else 28
        fs = 11 if small else 12
        if primary:
            return ctk.CTkButton(
                parent, text=text, width=70, height=h, corner_radius=6,
                fg_color=C["accent"], hover_color=C["accent_h"],
                text_color="#ffffff",
                font=ctk.CTkFont(size=fs), command=cmd)
        return self._ghost_btn(parent, text, cmd, small=small)

    # ══════════════════════════════════════════════════════════════
    # Font change
    # ══════════════════════════════════════════════════════════════

    def _on_font(self):
        self._fkey = self._fv.get()
        self._cfg["font_size"] = self._fkey
        saved_text = self._ip_box.get("1.0", "end").strip()
        saved_data = dict(self._ip_data)
        for w in self.winfo_children():
            w.destroy()
        self._build()
        self._start_resource_monitor()
        if saved_text:
            self._ip_box.insert("1.0", saved_text)
            self._upd_count()
        self._ip_data = saved_data
        if saved_data:
            self._rebuild_table_from_data()

    def _rebuild_table_from_data(self):
        self._show_table()
        for ip, d in self._ip_data.items():
            t  = d["total_checks"]
            up = d["uptime_checks"]
            values = self._make_values(d)
            self._ftable.upsert(ip, values, d["status"])
        self._upd_kpi()

    # ══════════════════════════════════════════════════════════════
    # Resource monitor
    # ══════════════════════════════════════════════════════════════

    def _start_resource_monitor(self):
        if self._res_id:
            try: self.after_cancel(self._res_id)
            except: pass
        self._res_tick()

    def _res_tick(self):
        try:
            cpu = self._proc.cpu_percent(interval=None)
            ram = self._proc.memory_info().rss / 1024 / 1024
            cc  = C["danger"] if cpu > 50 else C["text_dim"]
            rc  = C["danger"] if ram > 200 else C["text_dim"]
            if hasattr(self, "_lbl_cpu"):
                self._lbl_cpu.configure(text=f"CPU: {cpu:.1f}%", fg=cc)
            if hasattr(self, "_lbl_ram"):
                self._lbl_ram.configure(text=f"RAM: {ram:.1f} MB", fg=rc)
        except Exception:
            pass
        self._res_id = self.after(2000, self._res_tick)

    # ══════════════════════════════════════════════════════════════
    # IP panel
    # ══════════════════════════════════════════════════════════════

    def _upd_count(self):
        n = len(parse_ips(self._ip_box.get("1.0", "end")))
        self._lbl_count.configure(
            text=f"{n} valid IP(s)",
            fg=C["success"] if n else C["text_dim"])

    def _sort_ips(self):
        ips = sort_ips(parse_ips(self._ip_box.get("1.0", "end")))
        self._ip_box.delete("1.0", "end")
        self._ip_box.insert("1.0", "\n".join(ips))
        self._upd_count()

    def _clear_ips(self):
        self._ip_box.delete("1.0", "end")
        self._upd_count()

    def _apply_ips(self):
        # ── ถ้า Monitor กำลังรันอยู่ → แจ้งเตือนและหยุด ──────────────
        if self._engine.running:
            messagebox.showwarning(
                "กำลัง Monitoring อยู่",
                "กรุณากด  ⏹ Stop  ก่อน\nแล้วค่อยเพิ่ม IP Address",
            )
            return

        ips = parse_ips(self._ip_box.get("1.0", "end"))
        self._ip_box.delete("1.0", "end")
        self._ip_box.insert("1.0", "\n".join(ips))
        self._upd_count()
        if not ips:
            return

        # ── Merge: เพิ่ม IP ใหม่ โดยไม่ลบ IP เดิม ────────────────────
        added = self._merge_ips(ips)
        self._show_table()
        n_new = len(added)
        n_old = len(self._ip_data) - n_new
        msg   = f"Merged: {n_old} IP เดิม (ข้อมูลคงไว้) + {n_new} IP ใหม่"
        if n_new == 0:
            msg = f"IP {len(self._ip_data)} รายการ — ไม่มี IP ใหม่เพิ่ม"
        self._log_sys(msg)

    def _merge_ips(self, ips: list) -> list:
        """
        Merge IP list เข้ากับ ip_data ที่มีอยู่:
        - IP เดิม → คงข้อมูลทั้งหมดไว้ (polls, uptime, latency ฯลฯ)
        - IP ใหม่ → เพิ่มเข้า status = Pending
        - ไม่ลบ IP เดิมที่ไม่อยู่ใน list ใหม่
        Returns: list ของ IP ที่เพิ่มใหม่
        """
        added = []
        for ip in ips:
            if ip not in self._ip_data:
                # IP ใหม่ — เพิ่มเข้า dashboard สถานะ Pending
                self._ip_data[ip] = {
                    "status":       "Pending",
                    "latency":      None,
                    "down_since":   None,
                    "downtime_log": [],
                    "uptime_checks": 0,
                    "total_checks":  0,
                    "loss_checks":   0,
                    "_ip":          ip,
                    "_last_downtime": "—",
                }
                blank = [ip, "Pending", "—", "—", "—", "—", "0"]
                self._ftable.upsert(ip, blank, "Pending")
                added.append(ip)
            # IP เดิม → ไม่ต้องทำอะไร ข้อมูลคงอยู่ครบ
        self._upd_kpi()
        return added

    # ══════════════════════════════════════════════════════════════
    # History
    # ══════════════════════════════════════════════════════════════

    def _rebuild_hist(self):
        self._hist_lb.delete(0, "end")
        for e in reversed(self._history):
            self._hist_lb.insert(0, f"  {e['name']}  ({len(e['ips'])} IPs)")

    def _save_hist(self):
        ips = parse_ips(self._ip_box.get("1.0", "end"))
        if not ips:
            messagebox.showwarning("Save", "No valid IPs to save.")
            return
        ts   = datetime.now().strftime("%Y-%m-%d %H:%M")
        d    = ctk.CTkInputDialog(text="Name this group:", title="Save IP Group")
        name = (d.get_input() or "").strip() or f"Session {ts}"
        self._history.append({"name": name, "ips": ips, "saved_at": ts})
        if len(self._history) > 50:
            self._history = self._history[-50:]
        save_history(self._history)
        self._rebuild_hist()
        self._log_sys(f"Saved '{name}' ({len(ips)} IPs).")

    def _load_hist(self, _=None):
        sel = self._hist_lb.curselection()
        if not sel: return
        entry = self._history[len(self._history) - 1 - sel[0]]
        self._ip_box.delete("1.0", "end")
        self._ip_box.insert("1.0", "\n".join(entry["ips"]))
        self._upd_count()
        self._log_sys(f"Loaded '{entry['name']}' ({len(entry['ips'])} IPs).")

    def _hist_ctx(self, event):
        sel = self._hist_lb.nearest(event.y)
        self._hist_lb.selection_clear(0, "end")
        self._hist_lb.selection_set(sel)
        m = tk.Menu(self, tearoff=False,
                     bg=C["lb_bg"], fg=C["lb_fg"],
                     activebackground=C["lb_sel"],
                     activeforeground=C["text"],
                     bd=0, relief="flat")
        m.add_command(label="  Load",   command=self._load_hist)
        m.add_separator()
        m.add_command(label="  Delete",
                       command=lambda: self._del_hist(sel))
        m.tk_popup(event.x_root, event.y_root)

    def _del_hist(self, lb_idx):
        idx = len(self._history) - 1 - lb_idx
        if 0 <= idx < len(self._history):
            name = self._history[idx]["name"]
            del self._history[idx]
            save_history(self._history)
            self._rebuild_hist()
            self._log_sys(f"Deleted '{name}'.")

    # ══════════════════════════════════════════════════════════════
    # Filter / Search
    # ══════════════════════════════════════════════════════════════

    def _on_search(self):
        self._ftable.set_filter(self._sv.get().strip())

    def _clear_filter(self):
        self._sv.set("")

    # ══════════════════════════════════════════════════════════════
    # Monitor — Start / Stop
    # ══════════════════════════════════════════════════════════════

    def _do_start(self):
        if self._engine.running:
            return
        try:
            v = max(1.0, float(self._iv.get()))
            self._iv.set(str(int(v) if v == int(v) else v))
            self._engine.set_interval(v)
            self._cfg["interval"] = v
        except ValueError:
            self._iv.set("3"); self._engine.set_interval(3.0)

        # ถ้า dashboard ว่าง → ลอง apply จาก text box ก่อน
        if not self._ip_data:
            ips = parse_ips(self._ip_box.get("1.0", "end"))
            if ips:
                self._merge_ips(ips)
                self._show_table()
        if not self._ip_data:
            messagebox.showwarning("No IPs", "Enter at least one IP address.")
            return

        # ส่ง IP ทุกตัวใน dashboard (ทั้งเดิมและใหม่) ให้ engine
        all_ips = list(self._ip_data.keys())
        self._engine.set_ips(all_ips)
        self._engine.start()
        self._log_sys(f"Started monitoring {len(all_ips)} IP(s).")

        self._start_btn.configure(state="disabled",
                                   fg_color=C["border"],
                                   text_color=C["text_dim"])
        self._stop_btn.configure(state="normal",
                                  fg_color=C["danger"],
                                  hover_color=C["danger_h"],
                                  text_color="#ffffff")
        self._dot.configure(text="● Running", fg=C["success"])
        self._status_msg.configure(text="Monitoring…")
        self._start_blink()
        self._log_sys("Monitoring started.")

    def _do_stop(self):
        if not self._engine.running:
            return
        self._engine.stop()
        self._stop_blink()

        self._start_btn.configure(state="normal",
                                   fg_color=C["accent"],
                                   hover_color=C["accent_h"],
                                   text_color="#ffffff")
        self._stop_btn.configure(state="disabled",
                                  fg_color=C["border"],
                                  hover_color=C["border"],
                                  text_color=C["text_dim"])
        self._dot.configure(text="● Stopped", fg=C["text_dim"])
        self._status_msg.configure(text="Stopped — press ▶ Start to resume")
        self._log_sys("Monitoring stopped.")

    # ══════════════════════════════════════════════════════════════
    # Ping result
    # ══════════════════════════════════════════════════════════════

    def _on_ping_result(self, ip, latency):
        # Called from the PingEngine's background thread — never touch
        # Tk widgets here directly. Queue the result; the main thread
        # drains it via _drain_ui_queue().
        self._ui_queue.put((ip, latency))

    def _drain_ui_queue(self):
        try:
            while True:
                ip, latency = self._ui_queue.get_nowait()
                self._upd_ui(ip, latency)
        except queue.Empty:
            pass
        # If the engine thread died on its own (e.g. an unexpected error),
        # bring the Start/Stop buttons back in sync instead of leaving
        # "Stop" stuck as a no-op.
        if not self._engine.running and self._stop_btn.cget("state") == "normal":
            self._do_stop()
        self.after(60, self._drain_ui_queue)

    def _make_values(self, d):
        t  = d["total_checks"]
        up = d["uptime_checks"]
        lat_str  = f"{d['latency']:.1f}" if d["latency"] else "—"
        loss_pct = f"{d['loss_checks']/t*100:.0f}%" if t else "—"
        up_pct   = f"{up/t*100:.1f}%"               if t else "—"
        downtime = "—"
        if d.get("_last_downtime"):
            downtime = d["_last_downtime"]
        return [
            d.get("_ip", ""),
            d["status"],
            lat_str,
            loss_pct,
            downtime,
            up_pct,
            str(t),
        ]

    def _upd_ui(self, ip, latency):
        if ip not in self._ip_data: return
        d      = self._ip_data[ip]
        d["_ip"] = ip
        now    = time.time()
        online = latency is not None
        d["total_checks"] += 1

        if online:
            d["uptime_checks"] += 1
            d["latency"] = latency
            d["status"]  = "Online"
            if d["down_since"] is not None:
                dur        = now - d["down_since"]
                down_ts    = datetime.fromtimestamp(
                    d["down_since"]).strftime("%H:%M:%S")
                recover_ts = datetime.now().strftime("%H:%M:%S")
                dur_str    = fmt_duration(dur)
                d["downtime_log"].append({
                    "ts": recover_ts, "down_at": down_ts,
                    "recover_at": recover_ts,
                    "duration_s": round(dur),
                })
                d["down_since"]    = None
                d["_last_downtime"] = f"Recovered after {dur_str}"
                self._log_event([
                    (f"[{recover_ts}] ✓  {ip}  กลับมาแล้ว", "online"),
                    (f"           └─ ออฟไลน์: {down_ts}  →  กลับมา: "
                     f"{recover_ts}  |  นาน: {dur_str}", "detail"),
                ], ("RECOVERED", ip, recover_ts, down_ts, dur_str))
            else:
                log = d["downtime_log"]
                d["_last_downtime"] = (
                    f"Last: {log[-1]['duration_s']}s ago" if log else "No downtime")
        else:
            d["loss_checks"] += 1
            d["latency"] = None
            d["status"]  = "Offline"
            if d["down_since"] is None:
                d["down_since"] = now
                ts = datetime.now().strftime("%H:%M:%S")
                self._log_event([
                    (f"[{ts}] ✗  {ip}  OFFLINE", "offline"),
                    (f"           └─ หายไปตั้งแต่: {ts}", "detail"),
                ], ("OFFLINE", ip, ts, "", ""))
            elapsed = now - d["down_since"]
            d["_last_downtime"] = f"Down {fmt_duration(elapsed)}"

        values = self._make_values(d)
        self._ftable.update_row(ip, values, d["status"])
        self._upd_kpi()
        lat_str = f"{latency:.1f}" if latency else "Timeout"
        self._status_msg.configure(
            text=f"Last  {ip}  {'✓' if online else '✗'}  {lat_str} ms")

    def _upd_kpi(self):
        total = len(self._ip_data)
        on    = sum(1 for d in self._ip_data.values() if d["status"] == "Online")
        off   = sum(1 for d in self._ip_data.values() if d["status"] == "Offline")
        lats  = [d["latency"] for d in self._ip_data.values() if d["latency"]]
        ups   = [d["uptime_checks"]/d["total_checks"]*100
                 for d in self._ip_data.values() if d["total_checks"]]
        loss  = sum(d["loss_checks"] for d in self._ip_data.values())
        avg_u = f"{sum(ups)/len(ups):.1f}%" if ups else "—"
        avg_l = f"{sum(lats)/len(lats):.1f} ms" if lats else "— ms"
        up_c  = C["success"] if ups and sum(ups)/len(ups) > 90 else C["warn"]

        kv = self._kpi_lbls
        kv["Total IPs"].configure(text=str(total), fg=C["text"])
        kv["Online"].configure(text=str(on), fg=C["success"])
        kv["Offline"].configure(
            text=str(off), fg=C["danger"] if off else C["text_dim"])
        kv["Avg Uptime"].configure(text=avg_u, fg=up_c)
        kv["Avg Latency"].configure(text=avg_l, fg=C["text"])
        kv["Packets Lost"].configure(
            text=str(loss), fg=C["danger"] if loss else C["text_dim"])

    # ══════════════════════════════════════════════════════════════
    # Blink
    # ══════════════════════════════════════════════════════════════

    def _start_blink(self):
        self._stop_blink()
        self._blink_tick()

    def _stop_blink(self):
        if self._blink_id:
            try: self.after_cancel(self._blink_id)
            except: pass
            self._blink_id = None
        if hasattr(self, "_ftable") and self._ftable.winfo_exists():
            self._ftable.reset_blink()

    def _blink_tick(self):
        self._blink_ph = not self._blink_ph
        if hasattr(self, "_ftable") and self._ftable.winfo_exists():
            for ip, d in self._ip_data.items():
                if d["status"] in ("Online", "Offline"):
                    self._ftable.set_blink(ip, self._blink_ph)
                # Pending → no blink
        self._blink_id = self.after(1000, self._blink_tick)

    # ══════════════════════════════════════════════════════════════
    # Activity Log
    # ══════════════════════════════════════════════════════════════

    def _log_event(self, lines, raw):
        self._log_buf.append(raw)
        if len(self._log_buf) > 2000:
            self._log_buf = self._log_buf[-2000:]
        self._log_box.configure(state="normal")
        for text, colour in lines:
            self._log_box.insert("end", text + "\n", colour)
        self._log_box.see("end")
        self._log_box.configure(state="disabled")

    def _log_sys(self, msg):
        ts = datetime.now().strftime("%H:%M:%S")
        self._log_buf.append(("SYSTEM", "—", ts, msg, ""))
        if len(self._log_buf) > 2000:
            self._log_buf = self._log_buf[-2000:]
        self._log_box.configure(state="normal")
        self._log_box.insert("end", f"[{ts}] {msg}\n", "system")
        self._log_box.see("end")
        self._log_box.configure(state="disabled")

    def _clear_log(self):
        self._log_buf.clear()
        self._log_box.configure(state="normal")
        self._log_box.delete("1.0", "end")
        self._log_box.configure(state="disabled")

    def _save_log(self):
        if not self._log_buf:
            messagebox.showinfo("Save Log", "Log is empty.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text log","*.txt"),("Log file","*.log"),
                       ("CSV file","*.csv")],
            title="Save Activity Log")
        if not path: return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if path.endswith(".csv"):
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["Event","IP","Timestamp","Extra1","Extra2"])
                for row in self._log_buf:
                    w.writerow(list(row))
        else:
            lines = [
                "=" * 60,
                f"  {APP_NAME} — Activity Log",
                f"  Exported : {now_str}",
                f"  Author   : {AUTHOR}  |  {CCIE}",
                "=" * 60, "",
            ]
            for row in self._log_buf:
                etype, ip, ts, extra1, extra2 = row
                if etype == "SYSTEM":
                    lines.append(f"[{ts}] {extra1}")
                elif etype == "OFFLINE":
                    lines.append(f"[{ts}] ✗  {ip}  OFFLINE")
                    lines.append(f"           └─ หายไปตั้งแต่: {ts}")
                elif etype == "RECOVERED":
                    lines.append(f"[{ts}] ✓  {ip}  กลับมาแล้ว")
                    lines.append(
                        f"           └─ ออฟไลน์: {extra1}  →  "
                        f"กลับมา: {ts}  |  นาน: {extra2}")
                lines.append("")
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
        self._log_sys(f"Log saved → {path}")
        messagebox.showinfo("Save Log", f"Saved:\n{path}")

    # ══════════════════════════════════════════════════════════════
    # Export
    # ══════════════════════════════════════════════════════════════

    def _export(self):
        if not self._ip_data:
            messagebox.showinfo("Export", "No data yet."); return
        filetypes = [("CSV file","*.csv")]
        if HAS_OPENPYXL:
            filetypes.insert(0, ("Excel file","*.xlsx"))
        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx" if HAS_OPENPYXL else ".csv",
            filetypes=filetypes, title="Save Report")
        if not path: return
        rows = []
        for ip, d in self._ip_data.items():
            t  = d["total_checks"]
            up = d["uptime_checks"]
            rows.append({
                "IP":           ip,
                "Status":       d["status"],
                "Latency (ms)": f"{d['latency']:.1f}" if d["latency"] else "N/A",
                "Uptime %":     f"{up/t*100:.1f}%" if t else "N/A",
                "Loss %":       f"{d['loss_checks']/t*100:.0f}%" if t else "N/A",
                "Polls":        t,
                "Down Events":  len(d["downtime_log"]),
                "Total Down":   fmt_duration(
                    sum(e["duration_s"] for e in d["downtime_log"])),
            })
        if path.endswith(".xlsx") and HAS_OPENPYXL:
            wb = openpyxl.Workbook()
            ws = wb.active; ws.title = "Summary"
            ws.append(list(rows[0].keys()))
            for r in rows: ws.append(list(r.values()))
            ws2 = wb.create_sheet("Downtime Detail")
            ws2.append(["IP","Down At","Recover At","Duration"])
            for ip, d in self._ip_data.items():
                for e in d["downtime_log"]:
                    ws2.append([ip, e.get("down_at",""),
                                 e.get("recover_at", e["ts"]),
                                 fmt_duration(e["duration_s"])])
            ws3 = wb.create_sheet("Activity Log")
            ws3.append(["Event","IP","Timestamp","Extra1","Extra2"])
            for row in self._log_buf: ws3.append(list(row))
            wb.save(path)
        else:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader(); w.writerows(rows)
        self._log_sys(f"Report exported → {path}")
        messagebox.showinfo("Export", f"Saved:\n{path}")

    # ══════════════════════════════════════════════════════════════
    # About
    # ══════════════════════════════════════════════════════════════

    def _copy_to_clipboard(self, text: str, feedback_lbl=None):
        """Copy text to clipboard + แสดง feedback ชั่วคราว"""
        self.clipboard_clear()
        self.clipboard_append(text)
        if feedback_lbl:
            orig = feedback_lbl.cget("text")
            feedback_lbl.configure(text="✓ Copied!", text_color=C["success"])
            feedback_lbl.after(1500,
                lambda: feedback_lbl.configure(
                    text=orig, text_color=C["text"]))

    def _show_about(self):
        w = ctk.CTkToplevel(self)
        w.title(f"About {APP_NAME}")
        w.geometry("420x340")
        w.resizable(False, False)
        w.grab_set(); w.lift()

        ctk.CTkLabel(w, text=f"◈ {APP_NAME}",
                      font=ctk.CTkFont(size=26, weight="bold")).pack(pady=(24, 2))
        ctk.CTkLabel(w, text=f"v{APP_VERSION}",
                      font=ctk.CTkFont(size=12),
                      text_color=C["text_dim"]).pack()
        ctk.CTkLabel(
            w,
            text="Ultra-low-resource multi-IP network monitor.\n"
                 "Raw ICMP + asyncio — no subprocess.",
            font=ctk.CTkFont(size=13), justify="center").pack(pady=10)

        info = ctk.CTkFrame(w, corner_radius=10)
        info.pack(padx=24, fill="x")

        ctk.CTkLabel(info, text="คลิกที่ลิงก์เพื่อ Copy",
                      font=ctk.CTkFont(size=10),
                      text_color=C["text_dim"]).pack(pady=(6, 2))

        # Author / CCIE — แสดงอย่างเดียว ไม่ copy
        for label, val in [("Author", AUTHOR), ("CCIE", CCIE)]:
            row = ctk.CTkFrame(info, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=4)
            ctk.CTkLabel(row, text=f"{label}:", width=76, anchor="w",
                          text_color=C["text_dim"],
                          font=ctk.CTkFont(size=13)).pack(side="left")
            ctk.CTkLabel(row, text=val, anchor="w",
                          font=ctk.CTkFont(size=13, weight="bold")
                          ).pack(side="left")

        # Facebook / GitHub — คลิกเพื่อ copy ได้
        for label, val in [("Facebook", FACEBOOK), ("GitHub", GITHUB)]:
            row = ctk.CTkFrame(info, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=4)
            ctk.CTkLabel(row, text=f"{label}:", width=76, anchor="w",
                          text_color=C["text_dim"],
                          font=ctk.CTkFont(size=13)).pack(side="left")
            val_lbl = ctk.CTkLabel(row, text=val, anchor="w",
                                    cursor="hand2",
                                    text_color=C["accent"],
                                    font=ctk.CTkFont(size=13, weight="bold",
                                                      underline=True))
            val_lbl.pack(side="left")
            val_lbl.bind("<Button-1>",
                          lambda e, v=val, lbl=val_lbl:
                          self._copy_to_clipboard(v, lbl))

        btn_row = ctk.CTkFrame(w, fg_color="transparent")
        btn_row.pack(pady=(12, 0))
        ctk.CTkButton(btn_row, text="Close",
                       width=90, height=28, corner_radius=6,
                       fg_color=C["accent"], hover_color=C["accent_h"],
                       text_color="#ffffff",
                       font=ctk.CTkFont(size=12),
                       command=w.destroy).pack()

    # ══════════════════════════════════════════════════════════════
    # Lifecycle
    # ══════════════════════════════════════════════════════════════

    def _on_sighup(self, signum, frame):
        self._do_stop(); self._on_close()

    def _on_close(self):
        try: self._cfg["pane_h"] = self._h_pane.sash_coord(0)[0]
        except: pass
        try: self._cfg["pane_v"] = self._v_pane.sash_coord(0)[1]
        except: pass
        save_settings(self._cfg)
        if self._res_id:
            try: self.after_cancel(self._res_id)
            except: pass
        self._stop_blink()
        self._engine.stop()
        self._ip_data.clear()
        self._log_buf.clear()
        self.after(80, self.destroy)


# ══════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    app = MultiPingApp()
    app.mainloop()
