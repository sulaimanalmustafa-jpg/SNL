"""swiftnoob.lol | Rivals - external. Single-file build target."""
import ctypes, json, math, os, struct, sys, threading, time, tkinter as tk
from ctypes import wintypes as wt

DEFAULT_OFFSETS = {
    "RealDataModel": "0x1D0",
    "Instance_ClassName": "0x18",
    "Instance_Name": "0x28",
    "Instance_Parent": "0x50",
    "Instance_Children": "0x70",
    "Player_Character": "0x2C8",
    "Player_Team": "0x2A0",
    "Player_DisplayName": "0x128",
    "Players_LocalPlayer": "0x130",
    "Part_Primitive": "0x150",
    "Primitive_Position": "0xE4",
    "Primitive_Rotation": "0x100",
    "Primitive_Size": "0x1B8",
    "Camera_CFrame": "0xF0",
    "Camera_FieldOfView": "0x158",
    "Humanoid_Health": "0x18C",
}
FAKE_DM_PATTERN = "48 8B 05 ? ? ? ? 48 8B 88 ? ? ? ? 48 8B 01"
FAKE_DM_RIP, FAKE_DM_LEN = 3, 7

ACCENT, RED, GREEN, WHITE = "#00dcbe", "#ff5555", "#46e66e", "#ffffff"
VK_F8 = 0x77


def app_dir():
    return os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))


OFF_PATH = os.path.join(app_dir(), "offsets.json")


def load_offsets():
    if not os.path.isfile(OFF_PATH):
        try:
            with open(OFF_PATH, "w", encoding="utf-8") as f:
                json.dump(DEFAULT_OFFSETS, f, indent=2)
        except Exception:
            pass
        return {k: int(v, 16) for k, v in DEFAULT_OFFSETS.items()}
    out = {k: int(v, 16) for k, v in DEFAULT_OFFSETS.items()}
    try:
        with open(OFF_PATH, "r", encoding="utf-8") as f:
            for k, v in json.load(f).items():
                if k in out:
                    out[k] = int(v, 16) if isinstance(v, str) else int(v)
    except Exception:
        pass
    return out


OFF = load_offsets()

# ---------------------------------------------------------------- win32
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)

ACCESS = 0x0008 | 0x0010 | 0x0020 | 0x0400
TH32CS_SNAPMODULE, TH32CS_SNAPMODULE32, TH32CS_SNAPPROCESS = 0x8, 0x10, 0x2
MEM_COMMIT, PAGE_GUARD, PAGE_NOACCESS = 0x1000, 0x100, 0x01
GWL_EXSTYLE = -20
WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOPMOST, WS_EX_TOOLWINDOW = 0x80000, 0x20, 0x8, 0x80
MOUSEEVENTF_MOVE = 0x0001

k32.OpenProcess.restype = wt.HANDLE
k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                  ctypes.POINTER(ctypes.c_size_t)]
k32.WriteProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                   ctypes.POINTER(ctypes.c_size_t)]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("th32ModuleID", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("GlblcntUsage", wt.DWORD), ("ProccntUsage", wt.DWORD), ("modBaseAddr", ctypes.c_void_p),
                ("modBaseSize", wt.DWORD), ("hModule", wt.HMODULE), ("szModule", wt.WCHAR * 256),
                ("szExePath", wt.WCHAR * 260)]


class MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                ("AllocationProtect", wt.DWORD), ("RegionSize", ctypes.c_size_t),
                ("State", wt.DWORD), ("Protect", wt.DWORD), ("Type", wt.DWORD)]


def find_pid(name="RobloxPlayerBeta.exe"):
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == wt.HANDLE(-1).value:
        return None
    buf = ctypes.create_string_buffer(568)
    ctypes.cast(buf, ctypes.POINTER(wt.DWORD))[0] = 568
    pid = None
    if k32.Process32First(snap, buf):
        while True:
            if ctypes.wstring_at(ctypes.addressof(buf) + 44).lower() == name.lower():
                pid = ctypes.cast(buf, ctypes.POINTER(wt.DWORD))[1]
                break
            if not k32.Process32Next(snap, buf):
                break
    k32.CloseHandle(snap)
    return pid


class Proc:
    def __init__(self):
        self.h, self.pid, self.base, self.size = None, None, 0, 0

    def open(self):
        pid = find_pid()
        if not pid:
            return False
        h = k32.OpenProcess(ACCESS, False, pid)
        if not h:
            return False
        self.h, self.pid = h, pid
        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
        me = MODULEENTRY32W()
        me.dwSize = ctypes.sizeof(me)
        ok = False
        if snap and k32.Module32FirstW(snap, ctypes.byref(me)):
            while True:
                if me.szModule.lower() == "robloxplayerbeta.exe":
                    self.base, self.size, ok = me.modBaseAddr or 0, me.modBaseSize, True
                    break
                if not k32.Module32NextW(snap, ctypes.byref(me)):
                    break
            k32.CloseHandle(snap)
        return ok

    def close(self):
        if self.h:
            k32.CloseHandle(self.h)
        self.h = None

    def read(self, a, n):
        if not self.h or not a:
            return b""
        b = ctypes.create_string_buffer(n)
        g = ctypes.c_size_t()
        if not k32.ReadProcessMemory(self.h, ctypes.c_void_p(a), b, n, ctypes.byref(g)):
            return b""
        return b.raw[:g.value]

    def write(self, a, d):
        if not self.h or not a:
            return False
        g = ctypes.c_size_t()
        return bool(k32.WriteProcessMemory(self.h, ctypes.c_void_p(a), d, len(d), ctypes.byref(g)))

    def u64(self, a):
        b = self.read(a, 8)
        return struct.unpack("<Q", b)[0] if len(b) == 8 else 0

    def u32(self, a):
        b = self.read(a, 4)
        return struct.unpack("<I", b)[0] if len(b) == 4 else 0

    def i32(self, a):
        b = self.read(a, 4)
        return struct.unpack("<i", b)[0] if len(b) == 4 else 0

    def f32(self, a):
        b = self.read(a, 4)
        return struct.unpack("<f", b)[0] if len(b) == 4 else 0.0

    def vec3(self, a):
        b = self.read(a, 12)
        return struct.unpack("<3f", b) if len(b) == 12 else (0.0, 0.0, 0.0)

    def scan(self, pattern, limit=1):
        toks = pattern.split()
        needle = bytes(0 if t == "?" else int(t, 16) for t in toks)
        mask = bytes(0 if t == "?" else 1 for t in toks)
        hits, mbi, a, end = [], MBI(), self.base, self.base + self.size
        while a < end and len(hits) < limit:
            if not k32.VirtualQueryEx(self.h, ctypes.c_void_p(a), ctypes.byref(mbi), ctypes.sizeof(mbi)):
                break
            size = mbi.RegionSize or 0x1000
            if mbi.State == MEM_COMMIT and not (mbi.Protect & PAGE_GUARD) and mbi.Protect != PAGE_NOACCESS:
                data = self.read(a, size)
                for i in range(max(0, len(data) - len(needle))):
                    if all(not mask[j] or data[i + j] == needle[j] for j in range(len(needle))):
                        hits.append(a + i)
                        if len(hits) >= limit:
                            break
            a += size
        return hits


# ---------------------------------------------------------------- math
class View:
    __slots__ = ("pos", "right", "up", "fwd", "fov", "w", "h")

    def __init__(self, pos, m, fov, w, h):
        self.pos, self.fov, self.w, self.h = pos, max(1.0, fov), w, h
        self.right, self.up = m[0:3], m[3:6]
        self.fwd = (-m[6], -m[7], -m[8])

    def project(self, p):
        r = (p[0] - self.pos[0], p[1] - self.pos[1], p[2] - self.pos[2])
        z = r[0] * self.fwd[0] + r[1] * self.fwd[1] + r[2] * self.fwd[2]
        if z <= 0.1:
            return None
        f = (self.h * 0.5) / math.tan(math.radians(self.fov) * 0.5)
        x = (r[0] * self.right[0] + r[1] * self.right[1] + r[2] * self.right[2]) / z * f
        y = (r[0] * self.up[0] + r[1] * self.up[1] + r[2] * self.up[2]) / z * f
        return (self.w * 0.5 + x, self.h * 0.5 - y, z)


# ---------------------------------------------------------------- game
class Game:
    def __init__(self, p):
        self.p, self.dm, self.ws, self.cam, self.plr, self.local = p, 0, 0, 0, 0, 0

    def _str(self, a):
        ln = self.p.u32(a + 0x10)
        if not ln or ln > 96:
            return ""
        return self.p.read(a, ln).decode("utf-8", "ignore") if ln <= 15 else \
            self.p.read(self.p.u64(a), ln).decode("utf-8", "ignore")

    def name(self, i):
        return self._str(i + OFF["Instance_Name"])

    def cls(self, i):
        return self._str(i + OFF["Instance_ClassName"])

    def kids(self, i):
        b = i + OFF["Instance_Children"]
        first, last = self.p.u64(b), self.p.u64(b + 8)
        if not first or last <= first:
            return []
        n = min((last - first) // 8, 4000)
        raw = self.p.read(first, n * 8)
        return [struct.unpack_from("<Q", raw, k * 8)[0] for k in range(n)]

    def child(self, i, c, n=None):
        for k in self.kids(i):
            if self.cls(k) == c and (n is None or self.name(k) == n):
                return k
        return 0

    def resolve(self):
        hits = self.p.scan(FAKE_DM_PATTERN)
        if not hits:
            return False
        fake = self.p.u64(hits[0] + FAKE_DM_LEN + self.p.i32(hits[0] + FAKE_DM_RIP))
        self.dm = self.p.u64(fake + OFF["RealDataModel"]) if fake else 0
        if not self.dm:
            return False
        self.ws = self.child(self.dm, "Workspace")
        self.plr = self.child(self.dm, "Players")
        self.cam = self.child(self.ws, "Camera")
        if not (self.ws and self.plr and self.cam):
            return False
        self.local = self.p.u64(self.plr + OFF["Players_LocalPlayer"])
        return True

    def view(self, w, h):
        m = self.p.read(self.cam + OFF["Camera_CFrame"], 48)
        if len(m) < 48:
            return None
        v = struct.unpack("<12f", m)
        return View((v[9], v[10], v[11]), v[0:9], self.p.f32(self.cam + OFF["Camera_FieldOfView"]) or 70.0, w, h)

    def roster(self):
        return [k for k in self.kids(self.plr) if self.cls(k) == "Player" and k != self.local]

    def char(self, p):
        return self.p.u64(p + OFF["Player_Character"])

    def part(self, c, n):
        return self.child(c, "Part", n) or self.child(c, "MeshPart", n)

    def pos(self, part):
        prim = self.p.u64(part + OFF["Part_Primitive"])
        return self.p.vec3(prim + OFF["Primitive_Position"]) if prim else None

    def hp(self, c):
        h = self.child(c, "Humanoid")
        return self.p.f32(h + OFF["Humanoid_Health"]) if h else 0.0

    def team(self, p):
        return self.p.u64(p + OFF["Player_Team"])

    def display(self, p):
        d = self._str(p + OFF["Player_DisplayName"])
        return d or self.name(p)

    def hitbox(self, c, scale):
        for n in ("Head", "HumanoidRootPart"):
            part = self.part(c, n)
            prim = self.p.u64(part + OFF["Part_Primitive"]) if part else 0
            if not prim:
                continue
            at = prim + OFF["Primitive_Size"]
            sx, sy, sz = self.p.vec3(at)
            if sx > 0:
                self.p.write(at, struct.pack("<3f", sx * scale, sy * scale, sz * scale))


# ---------------------------------------------------------------- aim
def cursor():
    pt = wt.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def key_down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def step(tx, ty, smooth):
    cx, cy = cursor()
    dx, dy = tx - cx, ty - cy
    if abs(dx) < 1 and abs(dy) < 1:
        return
    f = 1.0 / max(1.0, smooth)
    user32.mouse_event(MOUSEEVENTF_MOVE, int(dx * f), int(dy * f), 0, 0)


# ---------------------------------------------------------------- app
class App:
    def __init__(self):
        self.proc, self.game = Proc(), Game(None)
        self.game.p = self.proc
        self.esp = self.box = self.name = self.health = self.distance = self.team_check = True
        self.aim = True
        self.aim_key = 0x45
        self.fov, self.smooth = 140, 8
        self.magic = False
        self.hb_scale = 1.6
        self.hb_target, self.hb_applied = 0, False
        self.status = "starting"
        self.paused = False

    def run(self):
        ctypes.windll.user32.SetProcessDPIAware()
        sw = user32.GetSystemMetrics(0)
        sh = user32.GetSystemMetrics(1)
        self.root = tk.Tk()
        self.root.withdraw()
        self.overlay(sw, sh)
        self.panel()
        threading.Thread(target=self.hotkeys, daemon=True).start()
        threading.Thread(target=self.worker, daemon=True).start()
        self.root.mainloop()

    # overlay ---------------------------------------------------------
    def overlay(self, w, h):
        key = "#010203"
        self.ov = tk.Toplevel(self.root)
        self.ov.overrideredirect(True)
        self.ov.attributes("-topmost", True)
        self.ov.attributes("-transparentcolor", key)
        self.ov.configure(bg=key)
        self.ov.geometry(f"{w}x{h}+0+0")
        self.canvas = tk.Canvas(self.ov, width=w, height=h, bg=key, highlightthickness=0)
        self.canvas.pack()
        hwnd = user32.GetParent(self.ov.winfo_id())
        st = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                              st | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW)
        self.prims, self.lock = [], threading.Lock()
        self.root.after(16, self.pump)

    def pump(self):
        with self.lock:
            prims, self.prims = self.prims, []
        self.canvas.delete("all")
        for k, *a in prims:
            try:
                if k == "box":
                    self.canvas.create_rectangle(a[0], a[1], a[0] + a[2], a[1] + a[3], outline=a[4])
                elif k == "text":
                    self.canvas.create_text(a[0], a[1], text=a[2], fill=a[3], font=("Consolas", a[4]), anchor="s")
                elif k == "bar":
                    self.canvas.create_rectangle(a[0], a[1], a[0] + a[2], a[1] + a[3], fill=a[4], outline="")
                elif k == "circle":
                    self.canvas.create_oval(a[0] - a[2], a[1] - a[2], a[0] + a[2], a[1] + a[2], outline=a[3])
            except Exception:
                pass
        self.root.after(16, self.pump)

    # panel -----------------------------------------------------------
    def panel(self):
        w = tk.Toplevel(self.root)
        w.title("SNL Rivals")
        w.geometry("300x500+30+60")
        w.attributes("-topmost", True)
        w.configure(bg="#101014")
        self.win = w
        tk.Label(w, text="swiftnoob.lol | rivals", bg="#101014", fg=ACCENT,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=(10, 2))
        self.status_lbl = tk.Label(w, text="starting", bg="#101014", fg="#888", font=("Consolas", 8),
                                   wraplength=280, justify="left")
        self.status_lbl.pack(anchor="w", padx=10)

        def sect(t):
            tk.Label(w, text=t, bg="#101014", fg=ACCENT, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(8, 2))

        def chk(label, attr):
            v = tk.BooleanVar(value=getattr(self, attr))
            tk.Checkbutton(w, text=label, variable=v, bg="#1a1a22", fg="#ddd", selectcolor="#101014",
                           activebackground="#1a1a22", activeforeground=ACCENT, anchor="w",
                           font=("Segoe UI", 9), bd=0,
                           command=lambda: setattr(self, attr, v.get())).pack(fill="x", padx=10, pady=1)

        def sld(label, attr, lo, hi, div=1):
            tk.Label(w, text=label, bg="#101014", fg="#ddd", font=("Segoe UI", 9), anchor="w").pack(fill="x", padx=10, pady=(4, 0))
            tk.Scale(w, from_=lo, to=hi, orient="horizontal", bg="#1a1a22", fg=ACCENT, troughcolor="#2a2a34",
                     highlightthickness=0, bd=0, command=lambda x: setattr(self, attr, float(x) / div)
                     ).pack(fill="x", padx=10)

        sect("ESP")
        for lbl, at in (("Enabled", "esp"), ("Box", "box"), ("Name", "name"), ("Health", "health"),
                        ("Distance", "distance"), ("Team check", "team_check")):
            chk(lbl, at)
        sld("Max distance", "max_dist", 50, 3000) if hasattr(self, "max_dist") else None
        self.max_dist = 600
        tk.Label(w, text="", bg="#101014").pack()
        sld("Max distance", "max_dist", 50, 3000)

        sect("Aimbot")
        chk("Enabled", "aim")
        sld("FOV", "fov", 10, 600)
        sld("Smoothness", "smooth", 1, 30)
        tk.Label(w, text="Aim key: E   |   F8 hide/show", bg="#101014", fg="#777",
                 font=("Segoe UI", 8)).pack(anchor="w", padx=10, pady=(4, 0))

        sect("Magic bullets")
        chk("Enabled", "magic")
        sld("Scale x10", "hb_scale", 10, 40, 10)

        tk.Button(w, text="Unload", command=lambda: os._exit(0), bg="#3c1c22", fg="#ff7878",
                  bd=0, font=("Segoe UI", 9, "bold")).pack(fill="x", padx=10, pady=12)
        self.refresh()

    def refresh(self):
        try:
            self.status_lbl.config(text=self.status)
            self.root.after(250, self.refresh)
        except Exception:
            pass

    def hotkeys(self):
        was = False
        while True:
            d = key_down(VK_F8)
            if d and not was:
                self.root.after(0, lambda: self.win.withdraw() if self.win.state() != "withdrawn" else self.win.deiconify())
            was = d
            time.sleep(0.03)

    # loop ------------------------------------------------------------
    def worker(self):
        while True:
            try:
                if not self.proc.h:
                    if self.proc.open():
                        self.status = "attached, resolving DataModel"
                    else:
                        self.status = "waiting for RobloxPlayerBeta.exe (run as admin)"
                        time.sleep(1.0)
                        continue
                if not self.game.resolve():
                    self.status = "DataModel not found - offsets.json may be stale"
                    time.sleep(1.5)
                    continue
                self.tick()
            except Exception as e:
                self.status = f"error: {e}"
                time.sleep(0.5)
            time.sleep(0.008)

    def tick(self):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        view = self.game.view(w, h)
        if not view:
            return
        prims, best, best_d = [], None, 1e9
        mx, my = cursor()
        local_team = self.game.team(self.game.local) if self.game.local else 0
        roster = self.game.roster()

        for plr in roster:
            c = self.game.char(plr)
            if not c or self.game.hp(c) <= 0:
                continue
            if self.team_check and local_team and self.game.team(plr) == local_team:
                continue
            root_part = self.game.part(c, "HumanoidRootPart")
            head = self.game.part(c, "Head") or root_part
            if not (root_part and head):
                continue
            rp, hp_pos = self.game.pos(root_part), self.game.pos(head)
            if not (rp and hp_pos):
                continue
            top = view.project((rp[0], rp[1] + 2.2, rp[2]))
            bot = view.project((rp[0], rp[1] - 2.6, rp[2]))
            if not (top and bot) or top[2] > self.max_dist:
                continue
            bh = abs(bot[1] - top[1])
            bw = bh * 0.55
            bx, by = top[0] - bw / 2, top[1]
            if self.esp:
                if self.box:
                    prims.append(("box", bx, by, bw, bh, RED))
                if self.name:
                    prims.append(("text", bx + bw / 2, by - 3, self.game.display(plr), WHITE, 9))
                if self.distance:
                    prims.append(("text", bx + bw / 2, by + bh + 12, f"{int(top[2])}m", "#dddddd", 8))
                if self.health:
                    frac = min(self.game.hp(c) / 100.0, 1.0)
                    prims.append(("bar", bx - 6, by, 3, bh, "#141414"))
                    prims.append(("bar", bx - 6, by + bh * (1 - frac), 3, bh * frac, GREEN))
            hs = view.project(hp_pos)
            if hs:
                d = math.hypot(hs[0] - mx, hs[1] - my)
                if d < best_d:
                    best, best_d, self.hb_target = hs, d, c

        if self.aim and best and best_d <= self.fov and key_down(self.aim_key):
            step(best[0], best[1], self.smooth)
        if best:
            prims.append(("circle", mx, my, self.fov, ACCENT))

        if self.magic and self.hb_target and not self.hb_applied:
            self.game.hitbox(self.hb_target, self.hb_scale)
            self.hb_applied = True
        elif not self.magic and self.hb_applied:
            self.game.hitbox(self.hb_target, 1.0 / self.hb_scale)
            self.hb_applied = False

        self.status = f"attached | {len(roster)} players | fov {int(self.fov)}"
        with self.lock:
            self.prims = prims


if __name__ == "__main__":
    App().run()