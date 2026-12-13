"""Tiny native orb (Tkinter): truly transparent, no taskbar button, ~0 RAM. Thread-safe via a queue."""
import math
import queue
import tkinter as tk

KEY = "#010203"  # painted pixels of this colour become see-through
COLORS = {"idle": (170, 120, 255), "loading": (150, 140, 180), "listening": (60, 230, 210), "thinking": (190, 110, 255),
          "speaking": (255, 105, 170), "working": (255, 185, 80), "error": (255, 90, 90)}
W, H, R = 280, 110, 8  # window size, orb radius (orb sits in the bottom-right corner)


def mix(c, k):  # fade colour c toward black by factor k (0..1)
    return "#" + "".join(f"{max(1, int(v * k)):02x}" for v in c)


class Orb:
    def __init__(self, x, y, on_click, on_quit):
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True, "-toolwindow", True, "-transparentcolor", KEY)
        self.root.geometry(f"{W}x{H}+{x}+{y}")
        self.cv = tk.Canvas(self.root, width=W, height=H, bg=KEY, highlightthickness=0)
        self.cv.pack()
        self.cv.bind("<Button-1>", lambda _e: on_click())
        self.cv.bind("<Button-3>", lambda _e: on_quit())
        self.q, self.state, self.text, self.amp, self.target, self.t = queue.Queue(), "loading", "", 0.0, 0.0, 0.0
        self.captions = True  # off while earphones are on: you hear her, no text needed
        self.root.withdraw()
        self._tick()

    # --- called from any thread ---
    def set_state(self, state, text=""):
        self.q.put(("state", state, text))

    def level(self, v):
        self.target = v

    def show(self):
        self.q.put(("show",))

    def hide(self):
        self.q.put(("hide",))

    def quit(self):
        self.q.put(("quit",))

    # --- Tk thread ---
    def _tick(self):
        while not self.q.empty():
            msg = self.q.get_nowait()
            if msg[0] == "state":
                self.state, self.text = msg[1], msg[2]
                if self.state not in ("speaking", "listening"):
                    self.target = 0.0
            elif msg[0] == "show":
                self.root.deiconify()
                self.root.attributes("-topmost", True)
            elif msg[0] == "hide":
                self.root.withdraw()
            else:
                self.root.destroy()
                return
        self.t += 0.05
        self.amp += (self.target - self.amp) * 0.3
        self._draw()
        self.root.after(33, self._tick)

    def _draw(self):
        cv, c = self.cv, COLORS.get(self.state, COLORS["idle"])
        cv.delete("all")
        cx, cy = W - R - 14, H - R - 14
        busy = self.state in ("thinking", "working", "loading")
        r = R * (1 + 0.06 * math.sin(self.t * 2.5) + self.amp * 0.35)
        for i in range(3, 0, -1):  # glow rings in the orb's own colour (no dark halo on light apps)
            g = r + i * (2 + self.amp * 3)
            cv.create_oval(cx - g, cy - g, cx + g, cy + g, outline=mix(c, 1.0 - i * 0.12), width=1.5)
        cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=mix(c, 1), outline="")
        cv.create_oval(cx - r * .55, cy - r * .7, cx + r * .1, cy - r * .05, fill="#ffffff", outline="")  # shine
        spin = self.t * (6 if busy else 2)
        for k in range(3 if busy else 1):  # orbiting spark
            a = spin + k * 2.09
            sx, sy = cx + math.cos(a) * (r + 6), cy + math.sin(a) * (r + 6)
            cv.create_oval(sx - 2, sy - 2, sx + 2, sy + 2, fill="#ffffff", outline="")
        if self.text and self.captions:
            txt = self.text if len(self.text) <= 140 else self.text[:138] + "…"  # ~3 lines max
            item = cv.create_text(W - 12, cy - r - 16, text=txt, fill="#f4f0ff", font=("Segoe UI", 9),
                                  width=W - 30, justify="right", anchor="se")
            x1, y1, x2, y2 = cv.bbox(item)
            bg = cv.create_rectangle(x1 - 8, y1 - 3, x2 + 8, y2 + 3, fill="#141020", outline=mix(c, .6))
            cv.tag_lower(bg, item)

    def run(self):
        self.root.mainloop()
