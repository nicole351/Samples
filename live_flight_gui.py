import tkinter as tk
import requests
from math import sqrt
from functools import partial

# -----------------------------
# CONFIG (edit these)
# -----------------------------
CENTER_LAT, CENTER_LON = 40.7128, -74.0060   # NYC example
DELTA = 0.7                                   # geographic box size (degrees)
REFRESH_MS = 5000                              # refresh every 5000 ms = 5 seconds
MAX_SHOWN = 40                                 # limit icons to keep UI snappy

CANVAS_W, CANVAS_H = 1200, 1000

# -----------------------------
# Helpers
# -----------------------------
def bbox():
    """Return (lamin, lomin, lamax, lomax) for the chosen city box."""
    return (CENTER_LAT - DELTA, CENTER_LON - DELTA,
            CENTER_LAT + DELTA, CENTER_LON + DELTA)

def latlon_to_xy(lat, lon, lamin, lomin, lamax, lomax):
    """Map lat/lon to canvas x/y in a simple linear projection."""
    # clamp just in case
    lat = max(min(lat, lamax), lamin)
    lon = max(min(lon, lomax), lomin)
    x = (lon - lomin) / (lomax - lomin) * CANVAS_W
    # flip Y because canvas y grows downward while lat grows upward
    y = CANVAS_H - (lat - lamin) / (lamax - lamin) * CANVAS_H
    return x, y

def heading_to_arrow(hdg):
    """Return a simple direction arrow based on heading."""
    if hdg is None:
        return "•"
    h = hdg % 360
    if h < 22.5 or h >= 337.5:
        return "↑"
    elif h < 67.5:
        return "↗"
    elif h < 112.5:
        return "→"
    elif h < 157.5:
        return "↘"
    elif h < 202.5:
        return "↓"
    elif h < 247.5:
        return "↙"
    elif h < 292.5:
        return "←"
    else:
        return "↖"

def m_to_ft(m):
    return int((m or 0) * 3.28084)

def ms_to_kt(ms):
    return int((ms or 0) * 1.94384)

# -----------------------------
# UI App
# -----------------------------
class FlightApp:
    def __init__(self, root):
        self.root = root
        root.title("Live Flight Tracker (OpenSky)")

        # Header
        top = tk.Frame(root)
        top.pack(fill="x", padx=10, pady=6)

        self.title_lbl = tk.Label(
            top,
            text=f"Live flights near ({CENTER_LAT:.3f}, {CENTER_LON:.3f}) | refresh {REFRESH_MS/1000:.0f}s",
            font=("Arial", 12, "bold")
        )
        self.title_lbl.pack(side="left")

        self.count_lbl = tk.Label(top, text="Fetching…", fg="#555")
        self.count_lbl.pack(side="right")

        # Canvas
        self.canvas = tk.Canvas(root, width=CANVAS_W, height=CANVAS_H, bg="#0b1b2b")
        self.canvas.pack(padx=10, pady=6)

        # Legend
        legend = tk.Label(root, text="Icons: ✈ with arrow shows direction | Hover labels show callsign/alt/speed",
                          fg="#666")
        legend.pack(pady=(0,6))

        # Tooltip
        self.tooltip = tk.Label(root, text="", bg="#ffffe0", bd=1, relief="solid", padx=6, pady=2)
        self.tooltip.place_forget()

        # Keep references to drawn items so we can clear them
        self.drawn_items = []

        # start loop
        self.update_loop()

    def fetch_states(self):
        lamin, lomin, lamax, lomax = bbox()
        url = "https://opensky-network.org/api/states/all"
        params = {"lamin": lamin, "lomin": lomin, "lamax": lamax, "lomax": lomax}
        resp = requests.get(url, params=params, timeout=12)
        resp.raise_for_status()
        data = resp.json()
        return data.get("states") or []

    def draw_grid(self):
        """Light grid and border for context."""
        # border
        self.canvas.create_rectangle(2, 2, CANVAS_W-2, CANVAS_H-2, outline="#2f4f6f")
        # grid
        for x in range(0, CANVAS_W, 100):
            self.canvas.create_line(x, 0, x, CANVAS_H, fill="#10283c")
        for y in range(0, CANVAS_H, 100):
            self.canvas.create_line(0, y, CANVAS_W, y, fill="#10283c")

    def show_tooltip(self, event, text):
        self.tooltip.config(text=text)
        self.tooltip.place(x=event.x_root - self.root.winfo_rootx() + 10,
                           y=event.y_root - self.root.winfo_rooty() + 10)

    def hide_tooltip(self, _event=None):
        self.tooltip.place_forget()

    def update_loop(self):
        try:
            states = self.fetch_states()
            self.render(states)
        except Exception as e:
            self.count_lbl.config(text=f"Error: {e}", fg="red")
        finally:
            # schedule next refresh
            self.root.after(REFRESH_MS, self.update_loop)

    def render(self, states):
        # clear previous drawings
        for item in self.drawn_items:
            self.canvas.delete(item)
        self.drawn_items.clear()
        self.canvas.delete("all")

        self.draw_grid()

        lamin, lomin, lamax, lomax = bbox()

        # Clean + limit
        clean = []
        for s in states:
            # indices: [1]=callsign, [2]=country, [5]=lon, [6]=lat, [7]=alt(m), [9]=speed(ms), [10]=heading
            lat, lon = s[6], s[5]
            if lat is None or lon is None:
                continue
            clean.append({
                "callsign": (s[1] or "").strip(),
                "country": s[2],
                "lat": lat, "lon": lon,
                "alt_m": s[7],
                "speed_ms": s[9],
                "hdg": s[10]
            })

        # sort by altitude (highest first); limit number
        clean.sort(key=lambda a: a["alt_m"] or 0, reverse=True)
        clean = clean[:MAX_SHOWN]

        self.count_lbl.config(text=f"{len(states)} aircraft in box • showing {len(clean)}", fg="#555")

        # draw each plane
        for ac in clean:
            x, y = latlon_to_xy(ac["lat"], ac["lon"], lamin, lomin, lamax, lomax)
            arrow = heading_to_arrow(ac["hdg"])
            callsign = ac["callsign"] or "(no callsign)"
            alt_ft = m_to_ft(ac["alt_m"])
            kts = ms_to_kt(ac["speed_ms"])

            # plane icon + direction
            txt_id = self.canvas.create_text(x, y, text=f"✈ {arrow}", fill="#bfe6ff", font=("Arial", 12, "bold"))
            self.drawn_items.append(txt_id)

            # label under it
            label = f"{callsign} • {alt_ft:,} ft • {kts} kt"
            lbl_id = self.canvas.create_text(x, y+16, text=label, fill="#9ad1ff", font=("Arial", 9))
            self.drawn_items.append(lbl_id)

            # simple hover tooltip binding
            def bind_item(item_id, info):
                def on_enter(e, t=info): self.show_tooltip(e, t)
                def on_leave(_e): self.hide_tooltip(None)
                self.canvas.tag_bind(item_id, "<Enter>", on_enter)
                self.canvas.tag_bind(item_id, "<Leave>", on_leave)

            info = f"{callsign}\nAlt: {alt_ft:,} ft\nSpd: {kts} kt\nLat: {ac['lat']:.3f}\nLon: {ac['lon']:.3f}"
            bind_item(txt_id, info)
            bind_item(lbl_id, info)

# -----------------------------
# Run
# -----------------------------
if __name__ == "__main__":
    root = tk.Tk()
    app = FlightApp(root)
    root.mainloop()
