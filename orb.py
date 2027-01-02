"""Astra on the desktop (Tkinter window, Pillow drawing): transparent, no taskbar button. Thread-safe via a queue."""
import ctypes
import functools
import math
import queue
import time
import tkinter as tk
from pathlib import Path

from PIL import Image, ImageDraw, ImageTk

KEY = "#010203"  # painted pixels of this colour become see-through
PANEL, INK = (22, 18, 16), (250, 243, 234)  # dark disc and light text: readable on any wallpaper
RED = (255, 105, 105)
# Every state has its own shape as well as its own colour (see glyph()).
COLORS = {"idle": (206, 148, 100), "loading": (184, 172, 156), "listening": (116, 206, 190), "thinking": (150, 180, 214),
          "speaking": (255, 206, 150), "working": (240, 165, 90), "done": (140, 205, 140), "confirm": (255, 220, 110),
          "asleep": (158, 160, 180), "error": RED, "no_mic": RED, "no_internet": RED, "no_key": RED}
PROBLEM = {"error", "no_mic", "no_internet", "no_key"}
MOVING = {"loading", "listening", "thinking", "speaking", "working"}
VOICED = {"speaking", "listening", "thinking", "working", "idle", "done"}  # captions you don't need with earphones on
W, H, B, S = 320, 360, 88, 34  # window, portrait and sign in logical pixels; the portrait sits in the bottom-right corner
G = 46  # the grid the signs are drawn on
# Her face in each state: a row of assets/astra.webp. Speaking has four rows, quiet to loud.
FRAME, LOOP = 168, 16
FACE = {"idle": 0, "loading": 2, "listening": 1, "thinking": 2, "speaking": 6, "working": 6, "done": 4, "asleep": 5}  # the rest: 3, asking
FADE = 0.16  # seconds to blend from one state to the next


def css(c):
    return "#" + bytes(c).hex()


def desktop():
    """(scale, right, bottom) of the main screen without the taskbar."""
    user32 = ctypes.windll.user32
    box = (ctypes.c_long * 4)()
    user32.SystemParametersInfoW(0x30, 0, box, 0)  # SPI_GETWORKAREA
    return user32.GetDpiForSystem() / 96, box[2], box[3]


def calm():
    """True when Windows' "Animation effects" setting is off."""
    on = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)  # SPI_GETCLIENTAREAANIMATION
    return not on.value


def clip(text, limit=480):
    """Shorten at a word, so a caption never ends in half a word."""
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def page(words, n, limit=130):
    """Caption for a sentence of which n words are spoken: (words shown so far, whole page).
    A long sentence turns pages, so the word being spoken is always on screen."""
    start = size = 0
    for i, w in enumerate(words):
        if size and size + len(w) > limit:
            if n <= i:
                return " ".join(words[start:n]), " ".join(words[start:i])
            start, size = i, 0
        size += len(w) + 1
    return " ".join(words[start:n]), " ".join(words[start:])


def glyph(d, state, t, amp, u):
    """Draw one state's sign. d draws in pixels, u is pixels per logical unit, (0, 0) is the badge centre."""
    c, mid = COLORS[state], G / 2

    def dim(k):
        return tuple(int(p + (v - p) * k) for v, p in zip(c, PANEL))

    def box(x, y, r):
        return [(mid + x - r) * u, (mid + y - r) * u, (mid + x + r) * u, (mid + y + r) * u]

    def dot(x, y, r, fill=c):
        d.ellipse(box(x, y, r), fill=fill)

    def line(*pts, w=2.4, fill=c):
        d.line([((mid + x) * u, (mid + y) * u) for x, y in pts], fill=fill, width=round(w * u), joint="curve")
        for x, y in (pts[0], pts[-1]):  # round ends
            dot(x, y, w / 2, fill)

    def arc(x, y, r, a, b, w=2.2, fill=c):
        d.arc(box(x, y, r), a, b, fill=fill, width=round(w * u))

    def orb(r):
        dot(0, 0, r)
        dot(-r * .3, -r * .35, r * .3, tuple(int(v + (255 - v) * .75) for v in c))  # shine

    if state == "idle":
        orb(9)
    elif state == "loading":  # ring of dots, one bright
        for k in range(8):
            a = k * math.pi / 4
            dot(math.cos(a) * 10, math.sin(a) * 10, 2, dim(1 - ((t * 6 - k) % 8) / 10))
    elif state == "listening":  # sound arriving from both sides, stronger with your voice
        orb(5 + amp * 1.5)
        for r, need in ((10, .05), (14.5, .35)):
            for a in (-42, 138):
                arc(0, 0, r, a, a + 84, fill=dim(.45 + .55 * min(1, max(0, amp - need) * 4)))
    elif state == "thinking":  # three dots in a slow wave
        for k in (-1, 0, 1):
            dot(k * 8, -2.5 * max(0, math.sin(t * 4.5 - k * .9)), 2.8)
    elif state == "speaking":  # voice bars
        for k, tall in zip((-2, -1, 0, 1, 2), (.3, .7, 1, .55, .25)):
            h = 1.2 + 9.5 * tall * (.25 + amp * (.75 + .25 * math.sin(t * 9 + k * 1.7)))
            line((k * 5, -h), (k * 5, h), w=2.8)
    elif state == "working":  # orb with an arc travelling round it
        orb(5)
        arc(0, 0, 12, 0, 360, fill=dim(.25))
        arc(0, 0, 12, t * 230 % 360, t * 230 % 360 + 110, w=2.6)
    elif state == "done":
        line((-8, 0), (-2.5, 6), (8.5, -6), w=3)
    elif state == "confirm":  # question mark in a second ring: she is waiting for you
        arc(0, 0, 18.5, 0, 360, w=1.4)
        bow = [(4.6 * math.cos(math.radians(a)), -4.5 + 4.6 * math.sin(math.radians(a))) for a in range(190, 416, 15)]
        line(*bow, (0, 1.6), (0, 3.8), w=2.6)
        dot(0, 9, 1.9)
    elif state == "asleep":  # crescent moon
        dot(-1, 0, 10)
        dot(3.5, -3, 8.5, PANEL)
    elif state == "error":  # warning triangle
        line((0, -11), (11.5, 8.5), (-11.5, 8.5), (0, -11), w=2.2)
        line((0, -4), (0, 2))
        dot(0, 5.6, 1.4)
    elif state == "no_mic":
        line((0, -7.5), (0, -1), w=7)
        arc(0, -1, 8, 0, 180)
        line((0, 7), (0, 11), w=2.2)
    elif state == "no_internet":
        for r in (5.5, 11, 16.5):
            arc(0, 8, r, 225, 315, w=2.6)
        dot(0, 8, 2)
    elif state == "no_key":
        arc(-6.5, 0, 5, 0, 360, w=2.6)
        line((-1.5, 0), (11.5, 0), (11.5, 4.5))
        line((6.5, 0), (6.5, 3.5))
    if state in ("no_mic", "no_internet", "no_key"):  # crossed out, with a gap so the stroke reads
        line((-10.5, -12), (12.5, 11), w=5.6, fill=PANEL)
        line((-11.5, -11.5), (11.5, 11.5))


def badge(state, t=0.0, amp=0.0, scale=1.0):
    """One frame: her face in a round window with the state's sign on its rim.
    Smooth inside, hard-edged outside (a colour-key window can't blend its rim)."""
    n, s, up = round(B * scale), round(S * scale), 4
    step = int(t * 10) % (2 * LOOP - 2) if state in MOVING else 0  # there and back, so the loop has no jump
    row = FACE.get(state, 3) + (min(3, int(amp * 4)) if state == "speaking" else 0)
    out = Image.new("RGB", (n, n), KEY)
    out.paste(disc(face(row, min(step, 2 * LOOP - 2 - step), n), COLORS[state], 2 * scale), mask=round_mask(n))
    if state != "idle":
        sign = Image.new("RGB", (s * up, s * up), PANEL)
        glyph(ImageDraw.Draw(sign), state, t, amp, s * up / G)
        sign = disc(sign.resize((s, s), Image.LANCZOS), COLORS[state], (2.2 if state in PROBLEM else 1.4) * scale)
        out.paste(sign, (n - s, n - s), round_mask(s))
    return out


@functools.cache
def sheet():
    return Image.open(Path(__file__).parent / "assets" / "astra.webp").convert("RGB")


@functools.lru_cache(200)
def face(row, col, n):
    x, y = col * FRAME, row * FRAME
    return sheet().resize((n, n), Image.LANCZOS, (x, y, x + FRAME, y + FRAME))


@functools.lru_cache(16)
def round_mask(n):
    m = Image.new("1", (n, n))
    ImageDraw.Draw(m).ellipse([0, 0, n - 1, n - 1], fill=1)
    return m


@functools.lru_cache(64)
def rim(n, width):
    """A smooth ring, as a mask."""
    m = Image.new("L", (n * 4, n * 4))
    ImageDraw.Draw(m).ellipse([0, 0, n * 4 - 1, n * 4 - 1], outline=255, width=round(width * 4))
    return m.resize((n, n), Image.LANCZOS)


def disc(im, color, width):
    im = im.copy()
    im.paste(color, (0, 0, *im.size), rim(im.width, width))
    return im


class Orb:
    def __init__(self, on_click, on_quit, on_plan):
        ctypes.windll.user32.SetProcessDPIAware()  # sharp on 125-200 % screens; pyautogui would switch it on later anyway
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("Astra")  # tools.py skips windows with this name
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True, "-toolwindow", True, "-transparentcolor", KEY)
        self.cv = tk.Canvas(self.root, bg=KEY, highlightthickness=0)
        self.cv.pack()
        self.box = self.cv.create_rectangle(0, 0, 0, 0, fill=css(PANEL))
        self.words = self.cv.create_text(0, 0, fill=css(INK), anchor="nw", justify="left")
        self.pic = self.cv.create_image(0, 0, anchor="se")
        self.menu = tk.Menu(self.root, tearoff=False)
        self.menu.add_command(label="Listen now", command=on_click)
        self.menu.add_command(label="My plan", command=on_plan)
        self.menu.add_command(label="Turn Astra off", command=on_quit)
        self.cv.bind("<Button-1>", lambda _e: on_click())
        self.cv.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))
        self.q, self.current = queue.Queue(), "loading"
        self.state, self.text, self.full, self.force = "loading", "", "", False
        self.amp, self.target = 0.0, 0.0
        self.captions = True  # off while earphones are on: you hear her, no text needed
        self.visible, self.still, self.drawn, self.since, self.old = False, calm(), None, 0.0, None
        self._place()
        self._tick()

    # --- called from any thread ---
    def set_state(self, state, text="", full="", force=False):
        """full: the whole caption when text is only its start, so the box keeps one size. force: show it even with earphones."""
        self.current = state
        self.q.put(("state", state, text, full, force))

    def level(self, v):
        self.target = v

    def show(self):
        self.q.put(("show",))

    def hide(self):
        self.q.put(("hide",))

    def quit(self):
        self.q.put(("quit",))

    # --- Tk thread ---
    def _place(self):
        self.scale, right, bottom = desktop()
        self.w, self.h = round(W * self.scale), round(H * self.scale)
        self.root.geometry(f"{self.w}x{self.h}+{right - self.w - 8}+{bottom - self.h - 8}")
        self.cv.config(width=self.w, height=self.h)
        self.cv.coords(self.pic, self.w - 4, self.h - 4)
        self.cv.itemconfig(self.words, font=("Segoe UI", -round(13 * self.scale)), width=round((W - 40) * self.scale))

    def _tick(self):
        captioned = False
        while not self.q.empty():
            kind, *msg = self.q.get_nowait()
            if kind == "state":
                if msg[0] != self.state:
                    self.old, self.since = self.state, time.monotonic()
                self.state, self.text, self.full, self.force = msg
                captioned = True
                if self.state not in ("speaking", "listening"):
                    self.target = 0.0
            elif kind == "show":
                self.still, self.visible, self.drawn, self.old, captioned = calm(), True, None, None, True
                self._place()  # the screen or its scale may have changed since last time
                self.root.deiconify()
                self.root.attributes("-topmost", True)
            elif kind == "hide":
                self.visible = False
                self.root.withdraw()
            else:
                self.root.destroy()
                return
        if self.visible:
            if captioned:
                self._caption()
            self._draw()
        lively = self.visible and not self.still and (self.state in MOVING or self.old)
        self.root.after(33 if lively else 100, self._tick)  # hidden or still: only look at the queue

    def _draw(self):
        now = time.monotonic()
        k = 1.0 if self.still or not self.old else min(1.0, (now - self.since) / FADE)
        if self.still or self.state not in MOVING:
            t, amp = 0.0, 0.4 if self.state in ("listening", "speaking") else 0.0
        else:
            self.amp += (self.target - self.amp) * (0.5 if self.target > self.amp else 0.2)  # quick to rise, soft to fall
            t, amp = now, self.amp
        frame = (self.state, t, amp, k)
        if frame == self.drawn:
            return
        self.drawn = frame
        im = badge(self.state, t, amp, self.scale)
        if k < 1:
            im = Image.blend(badge(self.old, t, amp, self.scale), im, 1 - (1 - k) ** 3)
        else:
            self.old = None
        self.photo = ImageTk.PhotoImage(im)
        self.cv.itemconfig(self.pic, image=self.photo)

    def _caption(self):
        cv, s = self.cv, self.scale
        show = bool(self.text) and (self.captions or self.force or self.state not in VOICED)
        for item in (self.box, self.words):
            cv.itemconfig(item, state="normal" if show else "hidden")
        if not show:
            return
        cv.itemconfig(self.words, text=clip(self.full or self.text))
        x1, y1, x2, y2 = cv.bbox(self.words)
        px, py = round(10 * s), round(6 * s)
        x, y = self.w - 4 - px - (x2 - x1), self.h - round((B + 12) * s) - py - (y2 - y1)
        cv.coords(self.words, x, y)
        cv.coords(self.box, x - px, y - py, self.w - 4, y + (y2 - y1) + py)
        cv.itemconfig(self.box, outline=css(COLORS[self.state]), width=max(1, round(s)))
        cv.itemconfig(self.words, text=clip(self.text))

    def run(self):
        self.root.mainloop()
