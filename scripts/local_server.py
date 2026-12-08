import ctypes
from ctypes import wintypes
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
from threading import Thread
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]
NAME = 'Local\\OralHistory-' + sha256(os.fsencode(os.path.normcase(str(ROOT)))).hexdigest()
READY = NAME + '-ready'
LOG_FILE = ROOT / 'local-server.log'
SYNCHRONIZE = 0x00100000
win = ctypes.WinDLL('kernel32', use_last_error=True)
for name, args, result in (
    ('CreateEventW', [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
    ('OpenEventW', [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
    ('SetEvent', [wintypes.HANDLE], wintypes.BOOL),
    ('CloseHandle', [wintypes.HANDLE], wintypes.BOOL),
    ('WaitForSingleObject', [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
):
    function = getattr(win, name)
    function.argtypes = args
    function.restype = result


def is_ready():
    ready = win.OpenEventW(SYNCHRONIZE, False, READY)
    if not ready:
        return False
    try:
        return win.WaitForSingleObject(ready, 0) == 0
    finally:
        win.CloseHandle(ready)


def launch():
    if is_ready():
        print('The website is already running.')
        return 0

    try:
        with LOG_FILE.open('ab') as log:
            server = subprocess.Popen(
                [sys.executable, '-u', str(Path(__file__).resolve()), 'serve'],
                cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
            )
    except OSError as exc:
        print(f'Could not start the background server: {exc}', file=sys.stderr)
        return 1

    deadline = monotonic() + 15
    while monotonic() < deadline:
        if is_ready():
            print('The website is running in the background.')
            return 0
        if server.poll() is not None:
            break
        sleep(0.1)

    print('The website did not report a successful start. Check local-server.log.', file=sys.stderr)
    return 1


def stop():
    event = win.OpenEventW(2, False, NAME)
    if not event:
        if ctypes.get_last_error() == 2:
            print('No website started by this project\'s start.bat is running.')
            return 0
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not win.SetEvent(event):
            raise ctypes.WinError(ctypes.get_last_error())
        print('Shutdown requested. The website will stop shortly.')
        return 0
    finally:
        win.CloseHandle(event)


def serve():
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    import django
    from django.contrib.staticfiles.management.commands.runserver import Command
    from django.core.servers.basehttp import WSGIServer

    django.setup()
    ctypes.set_last_error(0)
    event = win.CreateEventW(None, True, False, NAME)
    error = ctypes.get_last_error()
    if not event:
        raise ctypes.WinError(error)
    if error == 183:
        win.CloseHandle(event)
        print('This project already has a start.bat instance.')
        return 1

    ready = win.CreateEventW(None, True, False, READY)
    if not ready:
        error = ctypes.get_last_error()
        win.CloseHandle(event)
        raise ctypes.WinError(error)

    class SiteServer(WSGIServer):
        def serve_forever(self, poll_interval=0.5):
            waiting = win.OpenEventW(SYNCHRONIZE, False, NAME)
            if not waiting:
                raise ctypes.WinError(ctypes.get_last_error())

            def watch():
                try:
                    if win.WaitForSingleObject(waiting, 0xFFFFFFFF) == 0:
                        self.shutdown()
                finally:
                    win.CloseHandle(waiting)

            watcher = Thread(target=watch, daemon=True)
            watcher.start()
            try:
                if not win.SetEvent(ready):
                    raise ctypes.WinError(ctypes.get_last_error())
                super().serve_forever(poll_interval)
            finally:
                win.SetEvent(event)
                self.server_close()
                watcher.join()

    try:
        command = Command()
        command.server_cls = SiteServer
        command.run_from_argv(['manage.py', 'runserver', '127.0.0.1:8000', '--noreload'])
        return 0
    finally:
        win.CloseHandle(ready)
        win.CloseHandle(event)


if __name__ == '__main__':
    commands = {'launch': launch, 'serve': serve, 'stop': stop}
    action = sys.argv[1] if len(sys.argv) == 2 else ''
    if action not in commands:
        raise SystemExit('Usage: local_server.py launch|serve|stop')
    raise SystemExit(commands[action]())
