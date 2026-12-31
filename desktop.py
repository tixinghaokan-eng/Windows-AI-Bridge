"""Small Win32 backend. No capture, global hooks, server or elevated helper."""
import ctypes as c
import ctypes.wintypes as w
from pathlib import Path

user = c.WinDLL("user32", use_last_error=True)
kernel = c.WinDLL("kernel32", use_last_error=True)


class Mouse(c.Structure):
    _fields_ = [("x", w.LONG), ("y", w.LONG), ("data", w.DWORD),
                ("flags", w.DWORD), ("time", w.DWORD), ("extra", c.c_size_t)]


class Key(c.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", c.c_size_t)]


class Payload(c.Union):
    _fields_ = [("mouse", Mouse), ("key", Key)]


class Input(c.Structure):
    _fields_ = [("kind", w.DWORD), ("value", Payload)]


def bind(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.argtypes, fn.restype = args, result
    return fn


foreground = bind(user, "GetForegroundWindow", w.HWND)
getpid = bind(user, "GetWindowThreadProcessId", w.DWORD, w.HWND, c.POINTER(w.DWORD))
open_process = bind(kernel, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
image_name = bind(kernel, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD,
                  w.LPWSTR, c.POINTER(w.DWORD))
close = bind(kernel, "CloseHandle", w.BOOL, w.HANDLE)
bounds = bind(user, "GetClientRect", w.BOOL, w.HWND, c.POINTER(w.RECT))
origin = bind(user, "ClientToScreen", w.BOOL, w.HWND, c.POINTER(w.POINT))
get_cursor = bind(user, "GetCursorPos", w.BOOL, c.POINTER(w.POINT))
set_cursor = bind(user, "SetCursorPos", w.BOOL, c.c_int, c.c_int)
window_at = bind(user, "WindowFromPoint", w.HWND, w.POINT)
ancestor = bind(user, "GetAncestor", w.HWND, w.HWND, w.UINT)
pressed = bind(user, "GetAsyncKeyState", c.c_short, c.c_int)
send = bind(user, "SendInput", w.UINT, w.UINT, c.POINTER(Input), c.c_int)


def check(value):
    if not value:
        raise c.WinError(c.get_last_error())
    return value


def submit(*items):
    count = len(items)
    if send(count, (Input*count)(*items), c.sizeof(Input)) != count:
        if count == 2:
            send(1, c.byref(items[-1]), c.sizeof(Input))
        raise RuntimeError("输入未完全送达，已停止。请检查应用权限与焦点")


class Desktop:
    def __init__(self):
        aware = bind(user, "SetProcessDpiAwarenessContext", w.BOOL, w.HANDLE)
        check(aware(c.c_void_p(-4)))  # Per-monitor V2

    def focus(self):
        hwnd, pid = check(foreground()), w.DWORD()
        check(getpid(hwnd, c.byref(pid)))
        handle = check(open_process(0x1000, False, pid.value))
        try:
            buf, size = c.create_unicode_buffer(32768), w.DWORD(32768)
            check(image_name(handle, 0, buf, c.byref(size)))
            return hwnd, pid.value, Path(buf.value).name
        finally:
            close(handle)

    def stopped(self):
        return any(pressed(vk) & 0x8000 for vk in (27, 16, 17, 18, 91, 92, 1, 2))

    def rect(self, hwnd):
        rc, pt = w.RECT(), w.POINT()
        check(bounds(hwnd, c.byref(rc)))
        check(origin(hwnd, c.byref(pt)))
        return pt.x, pt.y, rc.right, rc.bottom

    def cursor(self):
        pt = w.POINT()
        check(get_cursor(c.byref(pt)))
        return pt.x, pt.y

    def owns_cursor(self, hwnd):
        x, y = self.cursor()
        left, top, width, height = self.rect(hwnd)
        return (left <= x < left + width and top <= y < top + height
                and ancestor(window_at(w.POINT(x, y)), 2) == hwnd)

    def move(self, point):
        check(set_cursor(*point))

    def click(self):
        submit(*(Input(0, Payload(mouse=Mouse(flags=f))) for f in (2, 4)))

    def scroll(self, ticks):
        submit(Input(0, Payload(mouse=Mouse(data=ticks*120, flags=0x800))))

    def key(self, vk):
        extended = 1 if 33 <= vk <= 40 else 0
        submit(*(Input(1, Payload(key=Key(vk=vk, flags=f | extended))) for f in (0, 2)))
