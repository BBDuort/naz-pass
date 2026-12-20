import ctypes as c
import os
from unittest.mock import Mock

import pytest

from pc import engine
from pc.engine import vault_fields, vault_json, vault_schema
from pc.ui.auto_type_input import (
    INPUT, INPUT_KEYBOARD, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, Mode, VK_TAB, input_step, typing_buffer,
)
from pc.ui.auto_type_match import Target, rank_accounts, search_accounts
from pc.ui.auto_type_windows import KEY_DOWN, MODIFIER_KEYS, MODIFIERS, MOD_NOREPEAT, SW_RESTORE, VK_F1, Windows


TARGET_HWND = 345
TARGET_PID = os.getpid() + 1
INPUT_BYTES_BY_POINTER_SIZE = {4: 28, 8: 40}
TEST_KEY = b"test key"
KEY_SURROGATES = (0xD83D, 0xDD11)
LOCK_SURROGATES = (0xD83D, 0xDD12)


@pytest.mark.parametrize("invalid", [
    None, False, [], 1, "\ud800", "Ctrl+\udfff", " ", "A", "F1", "Ctrl", "Ctrl+Ctrl+A", "Alt++A",
    "Ctrl+?", "Ctrl+Shift", "Ctrl+A+B", "Meta+A", "Win+F0", "Alt+F25", "Alt+F12", "Ctrl+A\n", "Ctrl+ſ",
])
def test_invalid_shortcut(invalid):
    with pytest.raises(engine.VaultError):
        vault_fields.read_settings({"auto_type_hotkey": invalid})


def test_default_does_not_change_compact_bytes():
    original = engine.empty_vault()
    original["settings"]["extension"] = [True, None]
    expected = vault_json.encode_json(original)
    assert b"auto_type_hotkey" not in expected
    assert vault_fields.read_settings({})["auto_type_hotkey"] == "Ctrl+Alt+A"
    for shortcut in ("Ctrl+Alt+A", " alt + cTrL + a "):
        original["settings"]["auto_type_hotkey"] = shortcut
        canonical = vault_schema.canonical_vault(original)
        assert canonical["settings"]["auto_type_hotkey"] == "Ctrl+Alt+A"
        assert vault_json.encode_json(canonical) == expected
        assert original["settings"]["auto_type_hotkey"] == shortcut


@pytest.mark.parametrize(("value", "expected"), [
    ("", ""), ("shift+ctrl+9", "Ctrl+Shift+9"), ("win+alt+f24", "Alt+Win+F24"),
])
def test_shortcut_encrypted_round_trip(tmp_path, value, expected):
    vault = engine.empty_vault()
    vault["settings"].update(auto_type_hotkey=value, future="preserved")
    path = tmp_path / "test"
    engine.save_vault(path, TEST_KEY, vault)
    settings = engine.load_vault(path, TEST_KEY)["settings"]
    assert settings["auto_type_hotkey"] == expected
    assert settings["future"] == "preserved"
    assert "auto_type_hotkey" in settings


def entry(label, *uris):
    return dict(type="account", label=label, identifier="alias", uris=list(uris))


def ranked(title, *items, process=""):
    target = Target(TARGET_HWND, TARGET_PID, title, process, False)
    folder = dict(type="folder", children=list(items))
    return rank_accounts(dict(type="folder", children=[folder]), target)


def test_ranking_is_stable_and_search_reaches_nonmatches():
    host = entry("Work", "HTTPS://EXAMPLE.COM.:443/path")
    stem = entry("Inbox", "login.mailbox.co.uk")
    label = entry("Sign in")
    process = entry("Browser")
    other = entry("Unrelated", "remote.example") | {"identifier": "different"}
    last = entry("Last")
    results = ranked("MAILBOX | Sign in - example.com", other, last, label, stem, process, host, process="Browser.EXE")
    assert results == [host, stem, process, label, other, last]
    for query in ("RELATED", "DIFF", "remote"):
        assert search_accounts(results, query) == [other]
    assert ranked("Unknown", last, stem, process="Mailbox.exe") == [stem, last]


@pytest.mark.parametrize("title", [
    "example.com.evil", "fake-example.com", "example.com@evil.net", "evil.net/example.com",
    "notexample", "example-login", "www", "ab", "com", "co", "Login", "evil.example.com",
])
def test_no_weak_or_embedded_title_matches(title):
    first = entry("First")
    other = entry("ab", "https://login.example.com", "example.com", "ab.co", "androidapp://com.example.login")
    assert ranked(title, first, other) == [first, other]


def test_native_size_and_codepoint_steps():
    assert c.sizeof(INPUT) == INPUT_BYTES_BY_POINTER_SIZE[c.sizeof(c.c_void_p)]
    buffer = typing_buffer(dict(identifier="Å🔑", password="🔒"), Mode.BOTH)
    offset = 0
    for units in ((ord("Å"),), KEY_SURROGATES, (VK_TAB,), LOCK_SURROGATES):
        events, offset = input_step(buffer, offset)
        assert all(event.type == INPUT_KEYBOARD for event in events)
        assert [(e.ki.wVk, e.ki.wScan, e.ki.dwFlags) for e in events] == [
            (VK_TAB, 0, flag) if unit == VK_TAB else (0, unit, KEYEVENTF_UNICODE | flag)
            for unit in units for flag in (0, KEYEVENTF_KEYUP)
        ]
    assert offset == len(buffer)


@pytest.mark.parametrize("bad", ["\n", "\0", "\t", "\r", "\x7f", "\ud800", "\u2028"])
def test_unsupported_fields_fail_before_typing(bad):
    account = dict(identifier="login", password="prefix" + bad)
    with pytest.raises(ValueError):
        typing_buffer(account, Mode.BOTH)
    assert typing_buffer(account, Mode.LOGIN).decode("utf-16-le") == "login"


def test_native_registration_and_each_physical_modifier():
    api = Windows.__new__(Windows)
    api.register_key = Mock()
    api.register(TARGET_HWND, TARGET_PID, "Ctrl+Win+F1")
    api.register_key.assert_called_once_with(TARGET_HWND, TARGET_PID, MOD_NOREPEAT | MODIFIERS["Ctrl"] | MODIFIERS["Win"], VK_F1)
    for pressed in MODIFIER_KEYS:
        api.key_state = lambda key: KEY_DOWN if key == pressed else 0
        assert api.modifiers_down()
    api.key_state = lambda key: 1
    assert not api.modifiers_down()


@pytest.mark.parametrize("hwnd,pid", [(None, TARGET_PID), (TARGET_HWND, None), (TARGET_HWND, os.getpid())])
def test_reject_missing_or_own_window(hwnd, pid):
    api = Windows.__new__(Windows)
    api.foreground = lambda: hwnd
    api.pid = lambda handle: pid
    assert api.capture() is None


def test_capture_elevation_and_unavailable_process():
    api = Windows.__new__(Windows)
    api.foreground = lambda: TARGET_HWND
    api.pid = lambda hwnd: TARGET_PID
    api.window_text = lambda hwnd, text, length: setattr(text, "value", "Target")
    api.current_process = lambda: os.getpid()
    api.open_process = lambda access, inherit, pid: pid
    api.process_path = lambda handle, flags, path, size: False
    api.open_token = lambda process, access, token: setattr(token._obj, "value", process) or True
    api.token_info = lambda token, kind, flag, size, written: setattr(flag._obj, "value", token.value == TARGET_PID) or True
    api.close = Mock()
    assert api.capture() == Target(TARGET_HWND, TARGET_PID, "Target", "", True, True)
    assert api.close.call_count == 3
    api.open_process = lambda *args: None
    assert api.capture().elevated is None
    api.foreground = Mock(side_effect=[TARGET_HWND, None])
    assert api.capture() is None


def test_focus_window_restores_iconic_only():
    api = Windows.__new__(Windows)
    api.is_iconic = Mock(return_value=True)
    api.show_window = Mock(return_value=True)
    api.restore = Mock(return_value=True)
    assert api.focus_window(TARGET_HWND)
    api.show_window.assert_called_once_with(TARGET_HWND, SW_RESTORE)
    api.restore.assert_called_once_with(TARGET_HWND)
    api.is_iconic.return_value = False
    api.show_window.reset_mock()
    api.restore.reset_mock()
    assert api.focus_window(TARGET_HWND)
    api.show_window.assert_not_called()
    api.restore.assert_called_once_with(TARGET_HWND)
