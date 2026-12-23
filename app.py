import ctypes, json, os, re, secrets, socket, subprocess, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
import psutil
import webview

APP_DIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
ROOT = APP_DIR / "zapret"
TG_DIR = APP_DIR / "tg-ws-proxy"
TG_EXE = TG_DIR / "TgWsProxy_windows.exe"
TG_DATA = TG_DIR / "TgWsProxy_data"
TG_CONFIG = TG_DATA / "config.json"
TG_MARKER = TG_DATA / ".first_run_done_mtproto"
TG_DEFAULTS = {"host": "127.0.0.1", "port": 1443, "dc_ip": ["2:149.154.167.220", "4:149.154.167.220"], "verbose": False, "check_updates": False, "log_max_mb": 5, "buf_kb": 256, "pool_size": 4, "cfproxy": True, "h2": True, "cfproxy_user_domain_enabled": False, "cfproxy_user_domain": [], "cfproxy_worker_enabled": False, "cfproxy_worker_domain": [], "force_test_dc": False, "no_secure": False, "appearance": "auto", "secret": "", "language": "ru", "autostart": False}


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
    _tg_proc = None

    @staticmethod
    def _tg_config():
        TG_DATA.mkdir(parents=True, exist_ok=True)
        try:
            config = json.loads(TG_CONFIG.read_text("utf-8"))
        except (OSError, ValueError):
            config = {}
        changed = False
        for key, value in TG_DEFAULTS.items():
            if key not in config:
                config[key] = value
                changed = True
        if not re.fullmatch(r"[0-9a-fA-F]{32}", str(config.get("secret", ""))):
            config["secret"] = secrets.token_hex(16)
            changed = True
        if changed or not TG_CONFIG.exists():
            TG_CONFIG.write_text(json.dumps(config, ensure_ascii=False, indent=2), "utf-8")
        return config

    @staticmethod
    def _tg_process():
        target = str(TG_EXE.resolve()).lower()
        for process in psutil.process_iter(["exe", "name"]):
            try:
                exe = process.info.get("exe")
                if exe and str(Path(exe).resolve()).lower() == target and process.is_running():
                    return process
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError):
                continue
        return None

    @staticmethod
    def _tg_port_open(host, port):
        try:
            with socket.create_connection((host, int(port)), timeout=0.4):
                return True
        except OSError:
            return False

    def tg_proxy_state(self):
        config = self._tg_config()
        process = self._tg_process()
        ready = bool(process and self._tg_port_open(config["host"], config["port"]))
        running = process is not None
        link = f"tg://proxy?server={config['host']}&port={config['port']}&secret=dd{config['secret']}"
        return {"available": TG_EXE.is_file(), "running": running, "ready": ready,
                "host": config["host"], "port": config["port"],
                "secret": config["secret"], "link": link,
                "error": "" if TG_EXE.is_file() else f"Не найден файл: {TG_EXE}"}

    def save_tg_proxy_config(self, port, secret):
        try:
            port = int(port)
        except (TypeError, ValueError):
            raise ValueError("Порт должен быть числом от 1 до 65535")
        if not 1 <= port <= 65535:
            raise ValueError("Порт должен быть от 1 до 65535")
        secret = str(secret).strip().lower()
        if not re.fullmatch(r"[0-9a-f]{32}", secret):
            raise ValueError("Secret должен содержать ровно 32 шестнадцатеричных символа")
        if self._tg_process():
            raise RuntimeError("Сначала остановите Telegram WS Proxy, затем меняйте настройки")
        config = self._tg_config()
        config.update({"host": "127.0.0.1", "port": port, "secret": secret})
        TG_CONFIG.write_text(json.dumps(config, ensure_ascii=False, indent=2), "utf-8")
        return self.tg_proxy_state()

    def start_tg_proxy(self):
        if not TG_EXE.is_file():
            raise FileNotFoundError(f"Не найден встроенный Telegram WS Proxy: {TG_EXE}")
        config = self._tg_config()
        if self._tg_process():
            if self._tg_port_open(config["host"], config["port"]):
                return self.tg_proxy_state()
            raise RuntimeError("Telegram WS Proxy уже запущен, но локальный порт не отвечает. Остановите его через Диспетчер задач и повторите запуск.")
        if self._tg_port_open(config["host"], config["port"]):
            raise RuntimeError(f"Порт {config['port']} уже занят другой программой. Выберите другой порт.")
        TG_MARKER.touch(exist_ok=True)
        self._tg_proc = subprocess.Popen([str(TG_EXE), "--portable"], cwd=TG_DIR,
                                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL, creationflags=NOWIN)
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            if self._tg_proc.poll() is not None:
                raise RuntimeError(f"Telegram WS Proxy завершился при запуске (код {self._tg_proc.returncode}). Проверьте TgWsProxy_data/proxy.log.")
            if self._tg_port_open(config["host"], config["port"]):
                return self.tg_proxy_state()
            time.sleep(0.25)
        self.stop_tg_proxy()
        raise RuntimeError("Telegram WS Proxy не открыл локальный порт за 12 секунд. Проверьте TgWsProxy_data/proxy.log.")

    def stop_tg_proxy(self):
        process = self._tg_process()
        if process:
            try:
                process.terminate()
                process.wait(timeout=5)
            except (psutil.TimeoutExpired, psutil.NoSuchProcess):
                try:
                    process.kill()
                except psutil.NoSuchProcess:
                    pass
        self._tg_proc = None
        return self.tg_proxy_state()

    def open_tg_proxy(self):
        state = self.tg_proxy_state()
        if not state["ready"]:
            raise RuntimeError("Telegram WS Proxy ещё не готов. Дождитесь открытия локального порта.")
        os.startfile(state["link"])
        return True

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

    @staticmethod
    def _probe_target(item):
        name, url = item
        host = urlsplit(url).hostname or ""
        try:
            with urllib.request.urlopen(url, timeout=4) as response:
                status = response.status
                final_url = response.geturl()
            final_host = urlsplit(final_url).hostname or host
            try:
                addresses = sorted({entry[4][0] for entry in socket.getaddrinfo(final_host, 443, type=socket.SOCK_STREAM)})
            except OSError:
                addresses = []
            return {"name": name, "url": url, "server": final_host,
                    "ips": addresses, "status": status,
                    "ms": None, "ok": True, "error": ""}
        except urllib.error.HTTPError as exc:
            final_host = urlsplit(exc.geturl()).hostname or host
            try:
                addresses = sorted({entry[4][0] for entry in socket.getaddrinfo(final_host, 443, type=socket.SOCK_STREAM)})
            except OSError:
                addresses = []
            return {"name": name, "url": url, "server": final_host,
                    "ips": addresses, "status": exc.code,
                    "ms": None, "ok": True, "error": ""}
        except Exception as exc:
            try:
                addresses = sorted({entry[4][0] for entry in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)})
            except OSError:
                addresses = []
            return {"name": name, "url": url, "server": host,
                    "ips": addresses, "status": None,
                    "ms": None, "ok": False, "error": str(exc) or type(exc).__name__}

    def check_details(self):
        def timed(item):
            started = time.perf_counter()
            result = self._probe_target(item)
            result["ms"] = round((time.perf_counter() - started) * 1000) if result["ok"] else None
            return result
        with ThreadPoolExecutor(5) as pool:
            return list(pool.map(timed, TARGETS.items()))

    def check(self):
        details = self.check_details()
        return [(item["name"], item["ms"]) for item in details]

    def test(self, name):
        try:
            if not self.start(name):
                return None
            time.sleep(2)
            return self.check_details()
        finally:
            # A failed HTTP check must never leave the selected strategy running.
            self.stop()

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
    try:
        app_version = (APP_DIR / "VERSION.txt").read_text("utf-8-sig").strip()
    except OSError:
        app_version = "dev"
    webview.create_window(f"Zapret Visuals v{app_version}", str(UI), js_api=api, width=940,
                          height=640, min_size=(760, 560), background_color="#000000")
    webview.start()
    api.menu_stop()
    api.stop_tg_proxy()
