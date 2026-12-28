"""WuWa foreground memory policy for the interactive AWAC router."""
import ctypes
import json
import logging
import os

import pywintypes
import win32api
import win32gui
import win32process
import win32ts


BACKGROUND = {'opera.exe', 'chatgpt.exe', 'opencode-cli.exe'}
NORMAL, MEDIUM = 5, 3
PROCESS_MEMORY_PRIORITY = 0
kernel = ctypes.WinDLL('kernel32', use_last_error=True)


def memory_priority(handle, value=None):
    level = ctypes.c_ulong(value or 0)
    call = kernel.GetProcessInformation if value is None else kernel.SetProcessInformation
    if not call(ctypes.c_void_p(int(handle)), PROCESS_MEMORY_PRIORITY,
                ctypes.byref(level), ctypes.sizeof(level)):
        raise ctypes.WinError(ctypes.get_last_error())
    return level.value


class GamePriority:
    def __init__(self, state):
        self.path = state / 'gaming-priority.json'
        self.session = win32ts.ProcessIdToSessionId(os.getpid())
        self.changed = {}
        try:
            if self.path.exists():
                self.changed = json.loads(self.path.read_text())
        except (OSError, ValueError):
            logging.exception('Could not read WuWa priority state')

    def games(self, processes):
        return {pid for session, pid, name, _ in processes
                if session == self.session and name.casefold() == 'client-win64-shipping.exe'}

    def save(self, changed):
        if changed == self.changed:
            return
        if changed:
            temp = self.path.with_suffix('.tmp')
            temp.write_text(json.dumps(changed))
            temp.replace(self.path)
        else:
            self.path.unlink(missing_ok=True)
        self.changed = changed

    def update(self, processes, games):
        window = win32gui.GetForegroundWindow() if games else None
        active = window and win32process.GetWindowThreadProcessId(window)[1] in games
        if not active and not self.changed:
            return
        changed = {}
        lower = []
        for session, pid, name, _ in processes:
            key = str(pid)
            if session != self.session or name.casefold() not in BACKGROUND:
                continue
            if not active and key not in self.changed:
                continue
            try:
                handle = win32api.OpenProcess(0x1200, False, pid)  # query limited + set information
                created = win32process.GetProcessTimes(handle)['CreationTime'].isoformat()
                owned = self.changed.get(key) == created
                if active and owned:
                    changed[key] = created
                elif active and memory_priority(handle) == NORMAL:
                    changed[key] = created
                    lower.append((key, handle))
                elif not active and owned and memory_priority(handle) == MEDIUM:
                    memory_priority(handle, NORMAL)
            except (pywintypes.error, OSError):
                if key in self.changed:
                    changed[key] = self.changed[key]  # retry a failed restore

        # Record identity before lowering so a router restart can undo our changes.
        self.save(changed)
        applied = changed.copy()
        for key, handle in lower:
            try:
                memory_priority(handle, MEDIUM)
            except OSError:
                del applied[key]
        self.save(applied)
