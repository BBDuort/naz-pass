import ctypes as c
from enum import Enum
from unicodedata import category


INPUT_KEYBOARD = 1
VK_TAB = 0x09
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
UNIT_BYTES = c.sizeof(c.c_uint16)
HIGH_SURROGATE_START = 0xD800
HIGH_SURROGATE_END = 0xDBFF
KEY_TRANSITIONS = (0, KEYEVENTF_KEYUP)
UNSUPPORTED_CATEGORIES = {"Cc", "Cs", "Zl", "Zp"}


class MOUSEINPUT(c.Structure):
    _fields_ = [
        ("dx", c.c_int32), ("dy", c.c_int32), ("mouseData", c.c_uint32),
        ("dwFlags", c.c_uint32), ("time", c.c_uint32), ("dwExtraInfo", c.c_size_t),
    ]


class KEYBDINPUT(c.Structure):
    _fields_ = [
        ("wVk", c.c_uint16), ("wScan", c.c_uint16), ("dwFlags", c.c_uint32),
        ("time", c.c_uint32), ("dwExtraInfo", c.c_size_t),
    ]


class HARDWAREINPUT(c.Structure):
    _fields_ = [("uMsg", c.c_uint32), ("wParamL", c.c_uint16), ("wParamH", c.c_uint16)]


class InputData(c.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(c.Structure):
    _anonymous_ = ("data",)
    _fields_ = [("type", c.c_uint32), ("data", InputData)]


class Mode(Enum):
    BOTH = "Login + Tab + Password"
    PASSWORD = "Password only"
    LOGIN = "Login only"


def typing_buffer(account, mode):
    values = {
        Mode.BOTH: (account["identifier"], account["password"]),
        Mode.PASSWORD: (account["password"],),
        Mode.LOGIN: (account["identifier"],),
    }[mode]
    if not all(values) or any(category(ch) in UNSUPPORTED_CATEGORIES for value in values for ch in value):
        raise ValueError("Auto-Type requires nonempty fields without control characters.")
    if mode is not Mode.BOTH:
        return bytearray(values[0], "utf-16-le")
    login, password = (bytearray(value, "utf-16-le") for value in values)
    try:
        return bytearray(b"\t\0").join((login, password))
    finally:
        wipe(login)
        wipe(password)


def wipe(buffer):
    if buffer:
        c.memset(c.addressof(c.c_char.from_buffer(buffer)), 0, len(buffer))
        buffer.clear()


def input_step(buffer, offset):
    first = c.c_uint16.from_buffer(buffer, offset).value
    pair = HIGH_SURROGATE_START <= first <= HIGH_SURROGATE_END
    unit_count = 1 + int(pair)
    events = (INPUT * (unit_count * len(KEY_TRANSITIONS)))()
    for index in range(unit_count):
        unit = c.c_uint16.from_buffer(buffer, offset).value
        offset += UNIT_BYTES
        for position, transition in enumerate(KEY_TRANSITIONS):
            event = events[index * len(KEY_TRANSITIONS) + position]
            event.type = INPUT_KEYBOARD
            if unit == VK_TAB:
                event.ki.wVk = VK_TAB
                event.ki.dwFlags = transition
            else:
                event.ki.wScan = unit
                event.ki.dwFlags = KEYEVENTF_UNICODE | transition
    return events, offset
