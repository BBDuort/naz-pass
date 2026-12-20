import ctypes as c
from ctypes import wintypes as w
from dataclasses import replace
import os
from time import monotonic
from unittest.mock import Mock, patch

import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMenu

from pc import engine
from pc.ui.auto_type import GENERIC_MESSAGE, HOTKEY_ID, WM_HOTKEY
from pc.ui.auto_type_input import Mode
from pc.ui.auto_type_match import Target
from pc.ui.auto_type_windows import Windows, windows_backend
from pc.ui.window import VaultWindow


TARGET = Target(5678, os.getpid() + 1, "Example - Sign in", "Browse.exe", False)
OTHER_HWND = TARGET.hwnd + 1
SECRET = "demo🔑"
WAIT_SECONDS = 10
POLL_MS = 10
OVERDUE_SECONDS = 3601
MASTER = b"test master"


def account(label, login, uri):
    return dict(type="account", id=engine.new_id(), label=label, identifier=login, mode=engine.MANUAL,
                config={}, password=SECRET, custom_fields=[], note="", uris=[uri])


@pytest.fixture(scope="session")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "minimal")
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    backend = Mock(spec=Windows)
    backend.register = Mock(return_value=True)
    backend.unregister = Mock()
    backend.restore = Mock()
    backend.foreground = Mock(return_value=TARGET.hwnd)
    backend.pid.return_value = TARGET.pid
    backend.capture.return_value = TARGET
    backend.modifiers_down.return_value = False
    backend.send.return_value = True
    with patch("pc.ui.auto_type.windows_backend", return_value=backend), patch("pc.ui.window.load_gate_theme", return_value="carbon"):
        window = VaultWindow()
    window.show()
    backend.register.assert_not_called()
    window.appkey[:] = MASTER
    vault = engine.empty_vault()
    vault["settings"]["auto_save"] = False
    vault["accounts"]["children"] = [
        account("Personal", "", "remote.example"), account("Work", "alice", "example.com"),
    ]
    window.open_vault(str(tmp_path / "test"), engine.vault_schema.canonical_vault(vault))
    app.processEvents()
    yield window
    wait_for_worker(window)
    window.reset()
    window.close()
    window.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def wait_for_worker(window):
    deadline = monotonic() + WAIT_SECONDS
    while window.thread is not None and monotonic() < deadline:
        QTest.qWait(POLL_MS)
    assert window.thread is None


def hotkey(controller, *, kind=GENERIC_MESSAGE, hwnd=None, message=WM_HOTKEY, identifier=HOTKEY_ID):
    event = w.MSG(hWnd=hwnd or controller.hwnd, message=message, wParam=identifier)
    return controller.nativeEventFilter(kind, c.addressof(event))[0]


def open_picker(window):
    assert hotkey(window.auto_type)
    picker = window.auto_type.picker
    assert picker.isVisible()
    return picker


def open_search_menu(picker):
    menu = picker.search.createStandardContextMenu()
    menu.popup(picker.search.mapToGlobal(picker.search.rect().center()))
    assert QApplication.activePopupWidget() is menu
    return menu


def begin(window):
    picker = open_picker(window)
    picker.type_button.click()
    assert not picker.isVisible()
    assert window.auto_type.picker is None
    return window.auto_type.runner


def assert_cancelled(runner):
    assert not runner.buffer and not runner.offset
    assert runner.target is None
    assert not runner.timer.isActive()


def test_headless_backend_skips_windows(app, monkeypatch):
    for name in ("minimal", "offscreen"):
        monkeypatch.setenv("QT_QPA_PLATFORM", name)
        assert windows_backend() is None


def test_registration_filter_and_rebind(window, app):
    controller = window.auto_type
    api = controller.backend
    hwnd = controller.hwnd
    api.register.assert_called_once_with(hwnd, HOTKEY_ID, "Ctrl+Alt+A")
    assert not hotkey(controller, kind=b"windows_dispatcher_MSG")
    assert not hotkey(controller, hwnd=hwnd + 1)
    assert not hotkey(controller, message=WM_HOTKEY + 1)
    assert not hotkey(controller, identifier=HOTKEY_ID + 1)
    api.capture.assert_not_called()
    with patch.object(window, "effectiveWinId", return_value=OTHER_HWND):
        app.sendEvent(window, QEvent(QEvent.Type.WinIdChange))
    api.unregister.assert_called_once_with(hwnd, HOTKEY_ID)
    api.register.assert_called_with(OTHER_HWND, HOTKEY_ID, "Ctrl+Alt+A")
    assert not hotkey(controller, hwnd=hwnd)
    window.reset()
    api.unregister.assert_called_with(OTHER_HWND, HOTKEY_ID)
    assert not hotkey(controller, hwnd=OTHER_HWND)


def test_settings_capture_disable_conflict_reset_and_auto_save(window):
    workspace = window.workspace
    view = workspace.settings
    workspace.tabs.setCurrentWidget(view)
    api = window.auto_type.backend
    view.hotkey.setText("Ctrl")
    view.hotkey.editingFinished.emit()
    assert not workspace.dirty and view.hotkey.text() == "Ctrl+Alt+A"
    QTest.keyClick(view.hotkey, Qt.Key.Key_B, Qt.KeyboardModifier.AltModifier)
    assert workspace.dirty and workspace.vault["settings"]["auto_type_hotkey"] == "Alt+B"
    api.register.assert_called_with(window.auto_type.hwnd, HOTKEY_ID, "Alt+B")
    view.disable_hotkey.click()
    assert "Disabled" in view.hotkey_status.text() and not window.auto_type.hwnd
    assert workspace.vault["settings"]["auto_type_hotkey"] == ""
    api.register.return_value = False
    view.reset_hotkey.click()
    assert "refused" in view.hotkey_status.text() and not window.auto_type.hwnd
    assert "auto_type_hotkey" not in workspace.vault["settings"]
    api.register.return_value = True
    view.hotkey.setText("shift+alt+f7")
    view.hotkey.editingFinished.emit()
    assert "Active" in view.hotkey_status.text()
    view.auto_save.click()
    wait_for_worker(window)
    assert engine.load_vault(workspace.path, MASTER)["settings"]["auto_type_hotkey"] == "Alt+Shift+F7"


def test_lock_shortcut_stays_local_and_declined_lock_resumes(window):
    view = window.workspace.settings
    view.set_hotkey("Ctrl+L")
    assert not window.auto_type.hwnd
    assert "NazPass" in view.hotkey_status.text()
    view.reset_hotkey.click()
    runner = begin(window)
    with patch.object(window.workspace, "can_leave", return_value=False):
        window.lock()
    assert_cancelled(runner)
    assert window.auto_type.hwnd and window.workspace is not None


def test_target_changes_before_restoration(window):
    api = window.auto_type.backend
    api.foreground.return_value = OTHER_HWND
    assert_cancelled(begin(window))
    api.restore.assert_not_called()
    api.send.assert_not_called()


def test_focus_changes_inside_send(window):
    api = window.auto_type.backend

    def switch(events):
        api.foreground.return_value = OTHER_HWND
        return True

    api.send.side_effect = switch
    assert_cancelled(begin(window))
    api.send.assert_called_once()


@pytest.mark.parametrize("mode,expected", [(Mode.LOGIN, "alice"), (Mode.PASSWORD, SECRET)])
def test_picker_single_field_modes(window, mode, expected):
    picker = open_picker(window)
    picker.mode.setCurrentIndex(picker.mode.findData(mode))
    window.auto_type.backend.modifiers_down.return_value = True
    picker.type_button.click()
    assert window.auto_type.runner.buffer.decode("utf-16-le") == expected


def test_picker_rejects_expired_selection_before_copy(window):
    picker = open_picker(window)
    window.last_activity = monotonic() - OVERDUE_SECONDS
    with patch.object(window, "copy_password") as copy:
        picker.copy.click()
        copy.assert_not_called()
    assert window.workspace is None and not picker.results
    window.auto_type.backend.send.assert_not_called()


@pytest.mark.parametrize("protect", [False, True])
def test_picker_search_modes_screenshot_protection_and_escape(window, protect):
    window.workspace.vault["settings"]["protect_screenshots"] = protect
    with patch("pc.ui.window.set_screenshot_protection") as protection:
        picker = open_picker(window)
        protection.assert_any_call(picker, protect)
    assert picker.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert picker.title.text() == TARGET.title and picker.process.text() == TARGET.process
    assert picker.items.item(0).text().startswith("Work")
    assert all(SECRET not in picker.items.item(i).text() for i in range(picker.items.count()))
    assert picker.mode.currentData() == Mode.BOTH
    assert picker.mode.findData(Mode.LOGIN) >= 0
    picker.search.setText("nobody")
    assert not picker.copy.isEnabled() and not picker.type_button.isEnabled()
    picker.search.setText("REMOTE")
    assert picker.mode.currentData() == Mode.PASSWORD
    assert picker.mode.count() == 1
    picker.search.setText("Alice")
    assert picker.items.count() == 1
    QTest.keyClick(picker.search, Qt.Key.Key_Escape)
    assert not picker.isVisible() and not picker.search.text() and not picker.search.isUndoAvailable()
    assert not picker.items.count() and not picker.title.text() and not picker.process.text()
    assert not picker.ranked and not picker.results and window.auto_type.target is None
    window.auto_type.backend.send.assert_not_called()


@pytest.mark.parametrize("elevated", [True, None])
def test_protected_target_only_allows_managed_copy(window, elevated):
    api = window.auto_type.backend
    api.capture.return_value = replace(TARGET, elevated=elevated, uipi=elevated is True)
    picker = open_picker(window)
    assert not picker.type_button.isEnabled() and not picker.mode.isEnabled()
    assert ("UIPI" if elevated else "Cannot verify") in picker.notice.text()
    with patch.object(window, "copy_password") as copy:
        picker.type_button.click()
        copy.assert_not_called()
        picker.copy.click()
        copy.assert_called_once_with(SECRET)
    assert not picker.results and not picker.isVisible()
    api.send.assert_not_called()


@pytest.mark.parametrize("popup_kind", ["mode", "search"])
def test_picker_only_ignores_deactivation_for_its_own_popup(window, app, popup_kind):
    picker = open_picker(window)
    if popup_kind == "mode":
        picker.mode.showPopup()
    else:
        open_search_menu(picker)
    popup = app.activePopupWidget()
    assert popup is not None
    app.sendEvent(picker, QEvent(QEvent.Type.WindowDeactivate))
    assert window.auto_type.picker is picker and picker.isVisible() and picker.results
    popup.close()
    assert app.activePopupWidget() is None
    app.sendEvent(picker, QEvent(QEvent.Type.WindowDeactivate))
    assert window.auto_type.picker is None and not picker.isVisible() and not picker.results


def test_unrelated_popup_does_not_keep_picker_open(window, app):
    picker = open_picker(window)
    menu = QMenu(window)
    with patch.object(QApplication, "activePopupWidget", return_value=menu):
        app.sendEvent(picker, QEvent(QEvent.Type.WindowDeactivate))
    assert window.auto_type.picker is None and not picker.isVisible() and not picker.results


@pytest.mark.parametrize("operation", ["lock", "auto_lock", "close", "reset", "unregister", "inactive"])
def test_minimized_vault_keeps_protected_modal_picker_independent(window, app, operation):
    window.showMinimized()
    app.processEvents()
    assert window.isMinimized()
    with patch("pc.ui.window.set_screenshot_protection") as protection:
        picker = open_picker(window)
        app.processEvents()
        protection.assert_any_call(picker, True)
    assert picker.parentWidget() is None and picker.windowHandle().transientParent() is None
    assert picker.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert picker.isVisible() and not picker.isMinimized() and window.isMinimized()
    assert picker.styleSheet() and picker.styleSheet() == window.styleSheet()
    assert app.activeModalWidget() is picker and picker.windowModality() == Qt.WindowModality.ApplicationModal
    picker.search.setText("Alice")
    menu = open_search_menu(picker)
    if operation == "inactive":
        app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationInactive)
    elif operation == "unregister":
        window.auto_type.unregister()
    else:
        getattr(window, operation)()
    assert not menu.isVisible() and not picker.isVisible()
    assert window.auto_type.picker is None and window.auto_type.target is None
    assert not picker.search.text() and not picker.items.count() and not picker.results and not picker.ranked
    window.auto_type.backend.send.assert_not_called()


def test_picker_arrows_keep_search_focus_and_activate_selected_row(window, app):
    picker = open_picker(window)
    app.processEvents()
    for key, row in ((Qt.Key.Key_Down, 1), (Qt.Key.Key_Down, 1), (Qt.Key.Key_Up, 0), (Qt.Key.Key_Up, 0)):
        QTest.keyClick(picker.search, key)
        assert picker.search.hasFocus() and picker.items.currentRow() == row
    QTest.keyClick(picker.search, Qt.Key.Key_Down)
    selected = picker.results[1]
    with patch.object(window.auto_type.runner, "start") as start:
        QTest.keyClick(picker.search, Qt.Key.Key_Return)
        start.assert_called_once_with(TARGET, selected, Mode.PASSWORD)


@pytest.mark.parametrize("elevated", [False, True, None])
@pytest.mark.parametrize("activation", ["return", "enter", "list", "double_click"])
def test_picker_primary_action_uses_selection_and_target(window, app, elevated, activation):
    controller = window.auto_type
    target = replace(TARGET, elevated=elevated)
    controller.backend.capture.return_value = target
    picker = open_picker(window)
    app.processEvents()
    selected = picker.results[0]
    picker.mode.setCurrentIndex(picker.mode.findData(Mode.LOGIN))
    with patch.object(controller.runner, "start") as start, patch.object(window, "copy_password") as copy:
        if activation == "double_click":
            point = picker.items.visualItemRect(picker.items.currentItem()).center()
            QTest.mouseClick(picker.items.viewport(), Qt.MouseButton.LeftButton, pos=point)
            assert picker.isVisible()
            QTest.mouseDClick(picker.items.viewport(), Qt.MouseButton.LeftButton, pos=point)
        elif activation == "list":
            picker.items.setFocus()
            QTest.keyClick(picker.items, Qt.Key.Key_Return)
        else:
            QTest.keyClick(picker.search, Qt.Key.Key_Return if activation == "return" else Qt.Key.Key_Enter)
        if elevated is False:
            start.assert_called_once_with(target, selected, Mode.LOGIN)
            copy.assert_not_called()
        else:
            start.assert_not_called()
            copy.assert_called_once_with(SECRET)
    assert controller.picker is None and not picker.isVisible() and not picker.results


@pytest.mark.parametrize("elevated", [False, True])
def test_picker_never_activates_without_selection(window, elevated):
    controller = window.auto_type
    controller.backend.capture.return_value = replace(TARGET, elevated=elevated)
    picker = open_picker(window)
    with patch.object(controller.runner, "start") as start, patch.object(window, "copy_password") as copy:
        picker.items.clearSelection()
        QTest.keyClick(picker.search, Qt.Key.Key_Return)
        picker.search.setText("nobody")
        for key in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_Enter, Qt.Key.Key_Return):
            QTest.keyClick(picker.search, key)
        QTest.keyClick(picker.items, Qt.Key.Key_Return)
        assert not picker.items.count() and picker.isVisible()
        start.assert_not_called()
        copy.assert_not_called()
    QTest.keyClick(picker.search, Qt.Key.Key_Escape)
    assert controller.picker is None


def test_expired_hotkey_never_captures_target(window):
    window.last_activity = monotonic() - OVERDUE_SECONDS
    assert hotkey(window.auto_type)
    window.auto_type.backend.capture.assert_not_called()
    assert window.workspace is None and not window.auto_type.hwnd


@pytest.mark.parametrize("operation", ["lock", "auto_lock", "close", "reset", "deactivate"])
def test_picker_teardown_is_synchronous(window, app, operation):
    picker = open_picker(window)
    picker.search.setText("Alice")
    if operation == "deactivate":
        app.sendEvent(picker, QEvent(QEvent.Type.WindowDeactivate))
    else:
        getattr(window, operation)()
        assert not window.auto_type.hwnd
    assert not picker.isVisible() and window.auto_type.picker is None
    assert not picker.results and not picker.ranked and not picker.search.text()


def test_focus_and_modifiers_wait_then_send_and_wipe(window):
    api = window.auto_type.backend
    api.foreground.return_value = None
    api.modifiers_down.return_value = True
    sent = []

    def send(events):
        sent.append(events[0].ki.wScan or events[0].ki.wVk)
        return True

    api.send.side_effect = send
    runner = begin(window)
    api.restore.assert_called_once_with(TARGET.hwnd)
    api.send.assert_not_called()
    api.foreground.return_value = TARGET.hwnd
    runner.step()
    api.send.assert_not_called()
    assert runner.timer.isActive()
    api.modifiers_down.return_value = False
    for _ in "alice\t" + SECRET:
        runner.step()
    assert sent == [ord(ch) for ch in "alice\tdemo"] + [0xD83D]
    assert all(not any(bytes(call.args[0])) for call in api.send.call_args_list)
    assert_cancelled(runner)


@pytest.mark.parametrize("wait_for_focus", [True, False])
def test_timeout_sends_nothing(window, wait_for_focus):
    api = window.auto_type.backend
    if wait_for_focus:
        api.foreground.return_value = None
    api.modifiers_down.return_value = True
    runner = begin(window)
    assert runner.buffer and runner.timer.isActive()
    with patch("pc.ui.auto_type_runner.monotonic", return_value=runner.deadline):
        runner.step()
    api.send.assert_not_called()
    assert_cancelled(runner)


@pytest.mark.parametrize("operation", ["lock", "auto_lock", "close", "reset", "focus", "pid", "idle", "modifier", "disable"])
def test_cancel_during_typing(window, operation):
    api = window.auto_type.backend
    runner = begin(window)
    assert runner.timer.isActive()
    buffer = runner.buffer
    assert buffer
    if operation == "focus":
        api.foreground.return_value = OTHER_HWND
    elif operation == "pid":
        api.pid.return_value = os.getpid()
    elif operation == "idle":
        window.last_activity = monotonic() - OVERDUE_SECONDS
    elif operation == "modifier":
        api.modifiers_down.return_value = True
    elif operation == "disable":
        window.workspace.settings.disable_hotkey.click()
        assert_cancelled(runner)
    else:
        getattr(window, operation)()
        assert_cancelled(runner)
        assert not window.auto_type.hwnd
    runner.step()
    assert not buffer
    assert_cancelled(runner)
    api.send.assert_called_once()


def test_partial_native_input_stops_without_retry_or_copy(window):
    native = Windows.__new__(Windows)
    native.send_input = Mock(return_value=1)
    window.auto_type.backend.send.side_effect = native.send
    with patch.object(window, "copy_password") as copy:
        runner = begin(window)
        runner.step()
        assert_cancelled(runner)
        native.send_input.assert_called_once()
        copy.assert_not_called()
