import ctypes
from ctypes import wintypes
from hashlib import sha256
import os
from pathlib import Path
import sys
from threading import Thread

ROOT = Path(__file__).resolve().parents[1]
NAME = 'Local\\OralHistory-' + sha256(os.fsencode(os.path.normcase(str(ROOT)))).hexdigest()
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
        print('Shutdown requested. The website will stop in its start window.')
        return 0
    finally:
        win.CloseHandle(event)


def start():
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

    class SiteServer(WSGIServer):
        def serve_forever(self, poll_interval=0.5):
            waiting = win.OpenEventW(0x00100000, False, NAME)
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
        win.CloseHandle(event)


if __name__ == '__main__':
    raise SystemExit(stop() if sys.argv[1:] == ['stop'] else start())
