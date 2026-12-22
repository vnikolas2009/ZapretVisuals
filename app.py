import ctypes, json, os, re, subprocess, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import psutil
import webview

APP_DIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
# In onedir builds the executable is placed in ZapretVisuals/ inside the Zapret folder.
ROOT = APP_DIR.parent if (APP_DIR.parent / "service.bat").is_file() else APP_DIR
UI = Path(getattr(sys, "_MEIPASS", APP_DIR)) / "ui.html"
CONF = ROOT / "gui.json"
NOWIN = 0x08000000
TARGETS = {
    "Discord": "https://discord.com",
    "Discord Gateway": "https://gateway.discord.gg",
    "YouTube": "https://www.youtube.com",
    "Превью YouTube": "https://i.ytimg.com",
    "Видеосерверы": "https://redirector.googlevideo.com",
}


def run(cmd):
    return subprocess.run(cmd, capture_output=True, creationflags=NOWIN).stdout


def ping(url):
    start = time.perf_counter()
    try:
        urllib.request.urlopen(url, timeout=4).close()
    except urllib.error.HTTPError:
        pass  # сервер ответил, значит доступен
    except Exception:
        return None
    return round((time.perf_counter() - start) * 1000)


def hide_consoles():
    u = ctypes.windll.user32

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def visit(hwnd, _):
        title = ctypes.create_unicode_buffer(200)
        u.GetWindowTextW(ctypes.c_void_p(hwnd), title, 200)
        if title.value.startswith("zapret:"):
            u.ShowWindow(ctypes.c_void_p(hwnd), 0)
        return True

    u.EnumWindows(visit, 0)


class Api:
    _proc = None
    _log = ""

    def traffic(self):
        c = psutil.net_io_counters()
        return c.bytes_recv, c.bytes_sent

    def service_state(self):
        game = {"mode": "disabled", "tcp": "1024-65535", "udp": "1024-65535"}
        flag = ROOT / "utils" / "game_filter.enabled"
        if flag.exists():
            game.update(l.strip().split("=", 1) for l in flag.read_text(errors="ignore").splitlines() if "=" in l)
        files = {p.stem: p for p in (ROOT / "bin").glob("*.bin")}
        fakes = {}
        for kind in ("DISCORD", "GAME"):
            active = files.get(f"ACTIVE_{kind}_UDP")
            data = active.read_bytes() if active else None
            fakes[kind] = next((n for n, p in files.items() if not n.startswith("ACTIVE_") and p.read_bytes() == data), "")
        src = (ROOT / "service.bat").read_text("utf-8", errors="ignore")
        menu = re.findall(r'"%menu_choice%"=="([1-9]\d*)" goto (\w+)', src)
        return {"game": game, "updates": (ROOT / "utils" / "check_updates.enabled").exists(),
                "fakes": fakes, "files": sorted(n for n in files if not n.startswith("ACTIVE_")), "menu": menu}

    @staticmethod
    def _valid_port_ranges(value):
        value = value.replace(" ", "")
        if not value:
            return False
        for item in value.split(","):
            parts = item.split("-")
            if len(parts) > 2 or any(not re.fullmatch(r"[1-9]\d{0,4}", part) for part in parts):
                return False
            start = int(parts[0])
            end = int(parts[-1])
            if start > 65535 or end > 65535 or start > end:
                return False
        return True

    def set_game(self, mode, tcp, udp):
        tcp, udp = tcp.replace(" ", ""), udp.replace(" ", "")
        if mode not in ("disabled", "all", "tcp", "udp") or not (
            self._valid_port_ranges(tcp) and self._valid_port_ranges(udp)
        ):
            return False
        (ROOT / "utils" / "game_filter.enabled").write_text(f"mode={mode}\ntcp={tcp}\nudp={udp}\n")
        return True

    def set_updates(self, on):
        flag = ROOT / "utils" / "check_updates.enabled"
        flag.write_text("ENABLED\n") if on else flag.unlink(missing_ok=True)

    def set_fake(self, kind, name):
        if kind in ("DISCORD", "GAME") and name in self.service_state()["files"]:
            (ROOT / "bin" / f"ACTIVE_{kind}_UDP.bin").write_bytes((ROOT / "bin" / f"{name}.bin").read_bytes())

    def menu_run(self, number):
        self.menu_stop()
        self._log = ""
        proc = self._proc = subprocess.Popen("cmd /c service.bat admin", cwd=ROOT, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NOWIN)

        def read():
            sent = False
            while chunk := proc.stdout.read1(4096):
                if proc is not self._proc:
                    return
                self._log = (self._log + chunk.decode("utf-8", "replace"))[-20000:]
                if not sent and "Select option" in self._log:
                    sent = True
                    self.menu_send(str(int(number)))

        threading.Thread(target=read, daemon=True).start()

    def menu_send(self, text):
        if self._proc and self._proc.poll() is None:
            self._proc.stdin.write((text + "\r\n").encode())
            self._proc.stdin.flush()

    def menu_log(self):
        return self._log

    def menu_stop(self):
        # без этого cmd крутил бы меню бесконечно после закрытия ввода
        if self._proc and self._proc.poll() is None:
            run(f"taskkill /F /T /PID {self._proc.pid}")

    def state(self):
        names = sorted((p.name for p in ROOT.glob("general*.bat")), key=lambda n: (len(n), n))
        try:
            conf = json.loads(CONF.read_text("utf-8"))
        except (OSError, ValueError):
            conf = {}
        lists = sorted(p.name for p in (ROOT / "lists").glob("*.txt"))
        running = b"winws" in run("tasklist").lower()
        return {"strategies": names, "lists": lists, "running": running, "conf": conf}

    def save_conf(self, conf):
        CONF.write_text(json.dumps(conf, ensure_ascii=False), "utf-8")

    def stop(self):
        for exe in ("winws.exe", "winws2.exe"):
            run(f"taskkill /F /IM {exe}")

    def start(self, name):
        if name not in self.state()["strategies"]:
            return False
        self.stop()
        subprocess.Popen(f'cmd /s /c ""{name}""', cwd=ROOT,
                         stdin=subprocess.DEVNULL, creationflags=NOWIN)
        for _ in range(20):
            time.sleep(0.5)
            if self.state()["running"]:
                hide_consoles()
                return True
        return False

    def check(self):
        with ThreadPoolExecutor(5) as pool:
            return list(zip(TARGETS, pool.map(ping, TARGETS.values())))

    def test(self, name):
        if not self.start(name):
            return None
        time.sleep(2)
        result = self.check()
        self.stop()
        return result

    def _list(self, name):
        if name not in self.state()["lists"]:
            raise ValueError("Нет такого списка")
        return ROOT / "lists" / name

    def read_list(self, name):
        return self._list(name).read_text("utf-8-sig", errors="replace")

    def write_list(self, name, text):
        path = self._list(name)
        path.with_suffix(".bak").write_bytes(path.read_bytes())
        path.write_text(text, "utf-8")

    def open_service(self):
        os.startfile(ROOT / "service.bat")

    def open_folder(self):
        os.startfile(ROOT)


if __name__ == "__main__":
    api = Api()
    webview.create_window("Zapret Visuals", str(UI), js_api=api, width=940,
                          height=640, min_size=(760, 560), background_color="#000000")
    webview.start()
    api.menu_stop()
