import ctypes, json, os, re, subprocess, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import psutil
import webview

APP_DIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
APPDATA_DIR = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "ZapretVisuals"
ROOT_CONFIG = APPDATA_DIR / "root.txt"


def root_errors(path):
    path = Path(path)
    errors = []
    service_file = path / "service.bat"
    if not service_file.is_file():
        errors.append(f"Не найден файл: {service_file}")
    strategies = list(path.glob("general*.bat")) if path.is_dir() else []
    if not strategies:
        errors.append(f"Не найден ни один файл general*.bat в папке: {path}")
    winws = path / "bin" / "winws2.exe"
    if not winws.is_file():
        errors.append(f"Не найден файл: {winws}")
    return errors


def find_root():
    try:
        configured = Path(ROOT_CONFIG.read_text("utf-8").strip())
        if configured.is_dir() and not root_errors(configured):
            return configured
    except (OSError, ValueError):
        pass
    candidates = [APP_DIR, *list(APP_DIR.parents)[:6]]
    for candidate in candidates:
        if not root_errors(candidate):
            return candidate
    return APP_DIR


def ensure_user_lists(root):
    errors = root_errors(root)
    if errors:
        return errors
    lists_dir = Path(root) / "lists"
    lists_dir.mkdir(parents=True, exist_ok=True)
    defaults = {
        "ipset-exclude-user.txt": "203.0.113.113/32\n",
        "list-general-user.txt": "# Never leave this file empty\ndomain.example.abc\n",
        "list-exclude-user.txt": "domain.example.abc\n",
    }
    for name, content in defaults.items():
        path = lists_dir / name
        if not path.exists():
            path.write_text(content, encoding="utf-8")
    return []


ROOT = find_root()
ROOT_OK = not root_errors(ROOT)
if ROOT_OK:
    ensure_user_lists(ROOT)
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
        service_file = ROOT / "service.bat"
        src = service_file.read_text("utf-8", errors="ignore") if service_file.is_file() else ""
        menu = re.findall(r'if\s+"%menu_choice%"=="([1-9]\d*)"\s+goto\s+(\w+)', src, re.I)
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
        errors = root_errors(ROOT)
        root_ok = not errors
        names = sorted((p.name for p in ROOT.glob("general*.bat")), key=lambda n: (len(n), n)) if root_ok else []
        try:
            conf = json.loads(CONF.read_text("utf-8"))
        except (OSError, ValueError):
            conf = {}
        lists_dir = ROOT / "lists"
        lists = sorted(p.name for p in lists_dir.glob("*.txt")) if lists_dir.is_dir() else []
        running = b"winws" in run("tasklist").lower()
        return {"strategies": names, "lists": lists, "running": running, "conf": conf,
                "root": str(ROOT), "root_ok": root_ok, "root_error": "\n".join(errors),
                "bin_ok": (ROOT / "bin" / "winws2.exe").is_file(),
                "admin": self.is_admin()}

    def choose_root(self):
        global ROOT, ROOT_OK, CONF
        if not webview.windows:
            raise RuntimeError("Окно приложения ещё не готово. Повторите попытку.")
        selected = webview.windows[0].create_file_dialog(
            webview.FOLDER_DIALOG, directory=str(ROOT) if ROOT.is_dir() else str(APP_DIR)
        )
        if not selected:
            return {"cancelled": True}
        candidate = Path(selected[0]).resolve()
        errors = root_errors(candidate)
        if errors:
            raise ValueError("Выбрана неправильная папка Zapret:\n" + "\n".join(errors))
        APPDATA_DIR.mkdir(parents=True, exist_ok=True)
        ROOT_CONFIG.write_text(str(candidate), encoding="utf-8")
        ensure_user_lists(candidate)
        ROOT = candidate
        ROOT_OK = True
        CONF = ROOT / "gui.json"
        return self.state()

    @staticmethod
    def is_admin():
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False

    def save_conf(self, conf):
        ROOT.mkdir(parents=True, exist_ok=True)
        CONF.write_text(json.dumps(conf, ensure_ascii=False), "utf-8")

    def stop(self):
        for exe in ("winws.exe", "winws2.exe"):
            run(f"taskkill /F /IM {exe}")

    @staticmethod
    def service_is_running():
        output = run("sc query zapret").decode("utf-8", "replace")
        return bool(re.search(r"STATE\s*:\s*\d+\s+RUNNING", output, re.I))

    @staticmethod
    def winws2_process():
        for process in psutil.process_iter(["name"]):
            try:
                if (process.info.get("name") or "").lower() == "winws2.exe" and process.is_running():
                    return process
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        return None

    def start(self, name):
        state = self.state()
        if not state["root_ok"]:
            raise RuntimeError("Не найдена корректная папка Zapret:\n" + state["root_error"])
        if not state["bin_ok"]:
            raise RuntimeError(f"Не найден файл: {ROOT / 'bin' / 'winws2.exe'}")
        if not state["admin"]:
            raise PermissionError("Для запуска стратегии нужны права администратора.")
        if self.service_is_running():
            raise RuntimeError('Служба «zapret» уже запущена. Удалите её через service.bat → Remove Services в настройках, затем повторите запуск.')
        if name not in state["strategies"]:
            raise FileNotFoundError(f"Стратегия не найдена: {ROOT / name}")
        self.stop()
        strategy = ROOT / name
        command = f'cmd.exe /d /c call "{strategy}"'
        proc = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                creationflags=NOWIN)
        deadline = time.monotonic() + 15
        started = None
        while time.monotonic() < deadline:
            code = proc.poll()
            if code is not None and code != 0:
                raise RuntimeError(f"Стратегия завершилась с ошибкой (код {code}): {strategy}")
            started = self.winws2_process()
            if started is not None:
                break
            time.sleep(0.25)
        if started is None:
            code = proc.poll()
            if code not in (None, 0):
                raise RuntimeError(f"Стратегия завершилась с ошибкой (код {code}): {strategy}")
            raise RuntimeError("После запуска стратегии процесс winws2.exe не появился за 15 секунд. Проверьте WinDivert и файлы bin.")
        time.sleep(2)
        code = proc.poll()
        if code is not None and code != 0:
            raise RuntimeError(f"Стратегия завершилась с ошибкой (код {code}): {strategy}")
        try:
            if not started.is_running() or started.status() == psutil.STATUS_ZOMBIE:
                raise RuntimeError("Процесс winws2.exe завершился в течение 2 секунд после запуска.")
        except (psutil.NoSuchProcess, psutil.ZombieProcess):
            raise RuntimeError("Процесс winws2.exe завершился в течение 2 секунд после запуска.")
        hide_consoles()
        return True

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


    def network_state(self):
        lists_dir = ROOT / "lists"
        list_files = sorted(p.name for p in lists_dir.glob("*.txt") if p.name != "ipset-all.txt")
        ipset = lists_dir / "ipset-all.txt"
        backup = lists_dir / "ipset-all.txt.backup"
        raw = ipset.read_text("utf-8-sig", errors="replace") if ipset.exists() else ""
        entries = [line.strip() for line in raw.splitlines() if line.strip() and not line.lstrip().startswith("#")]
        if not entries:
            mode = "any"
        elif entries == ["203.0.113.113/32"]:
            mode = "none"
        else:
            mode = "loaded"
        hosts = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "drivers" / "etc" / "hosts"
        return {"lists": list_files, "ipset": raw, "ipset_mode": mode,
                "ipset_backup": backup.exists(), "hosts_path": str(hosts),
                "hosts": hosts.read_text("utf-8-sig", errors="replace") if hosts.exists() else ""}

    def _network_path(self, kind, name=""):
        if kind == "list":
            if name not in self.network_state()["lists"]:
                raise ValueError("Неизвестный файл списка")
            return ROOT / "lists" / name
        if kind == "ipset":
            return ROOT / "lists" / "ipset-all.txt"
        if kind == "hosts":
            return Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "drivers" / "etc" / "hosts"
        raise ValueError("Неизвестный тип файла")

    @staticmethod
    def _atomic_backup_write(path, content, backup_suffix=".bak"):
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            backup = path.with_name(path.name + backup_suffix)
            backup.write_bytes(path.read_bytes())
        temp = path.with_name(path.name + ".zapret-tmp")
        temp.write_text(content, encoding="utf-8", newline="\n")
        os.replace(temp, path)

    def read_network_file(self, kind, name=""):
        return self._network_path(kind, name).read_text("utf-8-sig", errors="replace")

    def write_network_file(self, kind, name, content):
        path = self._network_path(kind, name)
        if kind == "ipset":
            import ipaddress
            for number, line in enumerate(content.splitlines(), 1):
                value = line.strip()
                if not value or value.startswith("#"):
                    continue
                try:
                    ipaddress.ip_network(value, strict=False)
                except ValueError:
                    raise ValueError(f"Некорректный IP/CIDR в строке {number}: {value}")
        elif kind == "hosts":
            import ipaddress
            for number, line in enumerate(content.splitlines(), 1):
                value = line.split("#", 1)[0].strip()
                if not value:
                    continue
                parts = value.split()
                if len(parts) < 2:
                    raise ValueError(f"Строка {number}: ожидаются IP-адрес и домен")
                try:
                    ipaddress.ip_address(parts[0])
                except ValueError:
                    raise ValueError(f"Строка {number}: некорректный IP-адрес")
                if any(not re.fullmatch(r"[A-Za-z0-9_*.-]+", host) for host in parts[1:]):
                    raise ValueError(f"Строка {number}: некорректное имя хоста")
        self._atomic_backup_write(path, content)
        if kind == "ipset" and content.strip() and content.strip() != "203.0.113.113/32":
            (ROOT / "lists" / "ipset-all.txt.backup").write_text(content, encoding="utf-8")
        return True

    def set_ipset_mode(self, mode):
        if mode not in ("loaded", "none", "any"):
            raise ValueError("Неизвестный режим IPSet")
        path = ROOT / "lists" / "ipset-all.txt"
        backup = ROOT / "lists" / "ipset-all.txt.backup"
        path.parent.mkdir(parents=True, exist_ok=True)
        current = path.read_text("utf-8-sig", errors="replace") if path.exists() else ""
        if mode == "none":
            if current.strip() and current.strip() != "203.0.113.113/32":
                backup.write_text(current, encoding="utf-8")
            path.write_text("203.0.113.113/32\n", encoding="utf-8")
        elif mode == "any":
            path.write_text("", encoding="utf-8")
        else:
            if not backup.exists():
                raise ValueError("Нет резервной копии IPSet для восстановления. Сначала обновите или загрузите список.")
            self._atomic_backup_write(path, backup.read_text("utf-8-sig", errors="replace"), backup_suffix=".before-restore.bak")
        return self.network_state()["ipset_mode"]

    def restore_network_backup(self, kind, name=""):
        path = self._network_path(kind, name)
        backup = (ROOT / "lists" / "ipset-all.txt.backup") if kind == "ipset" else path.with_name(path.name + ".bak")
        if not backup.is_file():
            raise ValueError("Резервная копия не найдена")
        current = path.read_text("utf-8-sig", errors="replace") if path.exists() else ""
        self._atomic_backup_write(path, backup.read_text("utf-8-sig", errors="replace"),
                                  backup_suffix=".before-restore.bak")
        return True

    def update_ipset(self):
        url = "https://raw.githubusercontent.com/Flowseal/zapret-discord-youtube/refs/heads/main/.service/ipset-service.txt"
        with urllib.request.urlopen(url, timeout=20) as response:
            content = response.read().decode("utf-8-sig")
        if not content.strip():
            raise ValueError("Сервер вернул пустой IPSet; текущий файл не изменён")
        self.write_network_file("ipset", "", content)
        # Keep the service.bat restore source in sync with the latest downloaded list.
        (ROOT / "lists" / "ipset-all.txt.backup").write_text(content, encoding="utf-8")
        return len([x for x in content.splitlines() if x.strip() and not x.lstrip().startswith("#")])

    def open_service(self):
        os.startfile(ROOT / "service.bat")

    def open_folder(self):
        os.startfile(ROOT)


def relaunch_as_admin():
    if getattr(sys, "frozen", False):
        executable = sys.executable
        parameters = subprocess.list2cmdline(sys.argv[1:])
    else:
        executable = sys.executable
        parameters = subprocess.list2cmdline([str(Path(__file__).resolve()), *sys.argv[1:]])
    try:
        result = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", executable, parameters, str(APP_DIR), 1
        )
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(
            None, f"Не удалось запросить права администратора.\n{exc}",
            "Zapret Visuals — ошибка запуска", 0x10
        )
        return False
    if result <= 32:
        ctypes.windll.user32.MessageBoxW(
            None,
            "Запуск отменён или Windows не предоставила права администратора. "
            "Разрешите запрос UAC и запустите приложение снова.",
            "Zapret Visuals — нужны права администратора", 0x10
        )
        return False
    return True


if __name__ == "__main__":
    if not Api.is_admin():
        relaunch_as_admin()
        sys.exit(0 if Api.is_admin() else 1)
    api = Api()
    webview.create_window("Zapret Visuals", str(UI), js_api=api, width=940,
                          height=640, min_size=(760, 560), background_color="#000000")
    webview.start()
    api.menu_stop()
