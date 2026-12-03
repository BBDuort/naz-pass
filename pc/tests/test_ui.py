"""Desktop regressions using temporary vaults and a private Qt test session."""

import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from PyQt6.QtCore import QAbstractAnimation, QEvent, QPoint, QTimer, Qt
from PyQt6.QtGui import QDrag, QPalette, QTextCursor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton, QStyle, QStyleOptionButton

from pc import engine
from pc.ui.account_editor import AccountEditor
from pc.ui.accounts_tree import FolderPicker
from pc.ui.banner import NotificationBanner
from pc.ui.system import PROTECTED_NAMES, _source_filenames, check_vault_path
from pc.ui.theme import DARK, LIGHT, TOKENS
from pc.ui.transitions import FadeTabs
from pc.ui.widgets import CLIPBOARD_TIMEOUT_MS, SecretField
from pc.ui.window import VaultWindow


def folder(name):
    return {"type": "folder", "id": engine.new_id(), "name": name, "children": []}


class ProtectedNameTests(unittest.TestCase):
    def test_source_filenames_are_protected_case_insensitively(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("main.py", "vault_crypto.py", "transitions.py", "account_editor.py", "test_ui.py",
                         "engine.py", "ui.py"):
                with self.subTest(name=name):
                    self.assertIn(name, PROTECTED_NAMES)
                    with self.assertRaisesRegex(engine.VaultError, "app source file"):
                        check_vault_path(root / name.upper())
            check_vault_path(root / "vault.json")

    def test_filename_discovery_includes_new_nested_modules(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "new" / "feature"
            nested.mkdir(parents=True)
            (nested / "Future_Module.py").touch()
            (nested / "ignored.txt").touch()
            (nested / "folder.py").mkdir()
            self.assertEqual(_source_filenames(root), {"future_module.py"})


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "minimal")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name, "vault")
        self.win = VaultWindow()
        self.win.appkey[:] = b"master"
        vault = engine.empty_vault()
        self.group = folder("Gaming")
        self.entry = dict(type="account", id=engine.new_id(), label="Example", identifier="alias",
                          version=1001, mode="pin", config={}, password="123456",
                          custom_fields=[{"key": "Player", "value": "One"}], note="hint")
        vault["accounts"]["children"].extend([self.group, self.entry])
        self.win.open_vault(str(self.path), vault)
        self.w = self.win.workspace
        self.win.show()
        self.app.processEvents()

    def await_worker(self):
        deadline = time.monotonic() + 10
        while self.win.thread is not None and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertIsNone(self.win.thread)

    def await_fade(self, widget):
        deadline = time.monotonic() + 3
        while widget.graphicsEffect() is not None and time.monotonic() < deadline:
            QTest.qWait(20)
        self.assertIsNone(widget.graphicsEffect())

    def click_editor_button(self, text):
        button = next(button for button in self.w.editor.findChildren(QPushButton) if button.text() == text)
        button.click()

    def tearDown(self):
        self.await_worker()
        self.win.reset()
        self.win.close()
        self.win.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.directory.cleanup()

    def test_inspect_edit_generate_and_remember(self):
        w = self.w
        self.assertIsInstance(w.editor, AccountEditor)
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[self.entry["id"]])
        self.assertIs(w.panes.currentWidget(), w.detail)
        self.assertEqual(w.detail.pills[2].value, "6-Digit PIN")
        self.assertEqual(w.detail.fields.item(0, 1).text(), "One")
        w.edit_entry()
        note = "Key 2 reminder\nRecovery email 🔑"
        w.editor.note.setPlainText(note)
        w.editor.add_field()
        self.assertEqual(w.editor.fields.cellWidget(1, 0).placeholderText(), "e.g. Website, Recovery Email")
        self.assertEqual(w.editor.fields.cellWidget(1, 1).placeholderText(), "e.g. https://...")
        w.editor.remove_field()
        self.click_editor_button("Save Entry")
        self.assertEqual(self.entry["version"], 1001)
        self.assertEqual(self.entry["password"], "123456")
        self.assertEqual(self.entry["note"], note)
        self.assertEqual(w.detail.note.toPlainText(), note)
        self.assertTrue(w.detail.note.isReadOnly())
        self.assertTrue(w.detail.note.isVisible())
        with patch.object(w.detail.note, "copy_value", return_value=True) as private_copy:
            w.detail.note.selectAll()
            QTest.keyClick(w.detail.note, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
            private_copy.assert_called_once_with(note)
        w.new_entry()
        w.editor.label.setText("fb")
        w.editor.identifier.setEditText("a@gmail.com")
        w.editor.key2.entry.setText("sample key 2")
        self.assertFalse(w.editor.copy_password.isEnabled())
        self.click_editor_button("Save Entry")
        self.assertEqual(w.banner.badge.property("severity"), "warning")
        self.click_editor_button("Generate Password")
        self.await_worker()
        self.assertEqual(w.editor.password.entry.text(), "RVa8w&L4HU%ds$0f")
        self.assertTrue(w.editor.copy_password.isEnabled())
        with patch.object(w.editor, "copy") as managed_copy:
            w.editor.copy_password.click()
            managed_copy.assert_called_once_with(w.editor.password.entry.text())
        self.assertEqual(w.editor.password.reveal.text(), "Show")
        self.click_editor_button("Save Entry")
        w.editor.remember.setChecked(True)
        w.save()
        self.await_worker()
        self.win.lock()
        self.assertIsNone(self.win.workspace)
        self.win.gate.set_path(str(self.path), creating=False)
        self.win.gate.key.entry.setText("master")
        self.win.gate.submit()
        self.await_worker()
        w = self.win.workspace
        self.assertEqual(w.editor.key2.entry.text(), "sample key 2")
        self.assertTrue(w.editor.remember.isChecked())
        account = w.vault["accounts"]["children"][1]
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[account["id"]])
        self.assertEqual(w.detail.note.toPlainText(), note)
        w.edit_entry()
        w.editor.note.clear()
        w.editor.save_entry()
        self.assertTrue(w.detail.note.isHidden())
        w.editor.remember.setChecked(False)
        w.save()
        self.await_worker()
        self.assertEqual(engine.load_vault(self.path, b"master")["saved_key2"], "")

    def test_editor_identifier_version_and_back_controls(self):
        w = self.w
        editor = w.editor
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[self.entry["id"]])
        w.edit_entry()
        self.assertFalse(editor.version.isVisible())
        self.assertEqual(editor.legacy_version_label.text(), "1001")
        self.click_editor_button("Change Version")
        self.assertTrue(editor.version.isVisible())
        self.assertEqual(editor.params()["version"], engine.LIMITS["version"][1])
        self.assertEqual(w.indicator.text(), "Entry draft")
        editor.identifier.setEditText("new alias")
        self.click_editor_button("Add")
        self.assertEqual(w.vault["identifiers"], ["new alias"])
        self.click_editor_button("Remove")
        self.assertEqual(w.vault["identifiers"], [])
        self.assertEqual(editor.identifier.currentText(), "new alias")
        with patch("pc.ui.workspace.confirm", side_effect=[False, True]):
            self.click_editor_button("Back to Details")
            self.assertIs(w.panes.currentWidget(), editor)
            self.click_editor_button("Back to Details")
        self.assertIs(w.panes.currentWidget(), w.detail)
        self.assertEqual(editor.params()["version"], 1001)
        self.assertEqual(editor.identifier.currentText(), "alias")
        self.assertFalse(editor.draft())

    def test_note_edits_keep_untouched_separators_and_use_managed_copy(self):
        note = self.w.editor.note
        text = "first\r\nsecond\u2029third\u2028fourth\U0001f511"
        note.setPlainText(text)
        note.moveCursor(QTextCursor.MoveOperation.End)
        QTest.keyClicks(note, " end")
        self.assertEqual(note.vault_text(), text + " end")
        edit = self.w.notes.editor
        with patch.object(edit, "copy_value", return_value=True) as private_copy:
            edit.setPlainText("private note")
            edit.selectAll()
            QTest.keyClick(edit, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
            private_copy.assert_called_once_with("private note")

    def test_stale_workspace_save_keeps_external_revision_and_local_edits(self):
        external = engine.empty_vault()
        external["identifiers"] = ["external"]
        engine.save_vault(self.path, bytearray(b"external key"), external)
        self.w.mark_dirty()
        self.w.save()
        self.await_worker()
        self.assertTrue(self.w.dirty)
        self.assertIn("changed on disk", self.w.banner.message.text())
        self.assertEqual(engine.load_vault(self.path, b"external key"), external)

    def test_idle_lock_drops_pending_editor_result(self):
        w = self.w
        editor = w.editor
        w.new_entry()
        editor.label.setText("private label")
        editor.key2.entry.setText("private key")
        self.click_editor_button("Generate Password")
        self.assertIs(self.win.work_screen, w)
        self.win.auto_lock()
        self.assertIsNone(self.win.workspace)
        self.assertIsNone(self.win.work_done)
        self.assertEqual(editor.key2.entry.text(), "")
        self.assertEqual(editor.label.text(), "")
        self.assertEqual(editor.password.entry.text(), "")
        self.assertFalse(w.explorer.tree.items or w.explorer.tree.nodes)
        self.assertFalse(w.notes.tree.items or w.notes.tree.nodes)
        self.await_worker()
        self.assertTrue(self.win.gate.isEnabled())

    def test_rotate_dialog_and_failed_write(self):
        w = self.w
        w.save()
        self.await_worker()
        original = json.loads(self.path.read_bytes())
        original_key = self.win.appkey

        attempts = []

        def submit():
            dialog = self.app.activeModalWidget()
            current, new, repeat = dialog.findChildren(SecretField)
            button = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Change Key 1")
            feedback = dialog.findChild(NotificationBanner)
            attempts.append(feedback.isVisible())
            new.entry.setText("replacement")
            repeat.entry.setText("replacement")
            for value in ("", "incorrect"):
                current.entry.setText(value)
                button.click()
                attempts.append((dialog.isVisible(), feedback.message.text()))
            current.entry.setText("master")
            button.click()
            if dialog.isVisible():
                dialog.reject()

        QTimer.singleShot(0, submit)
        w.change_master_key()
        self.assertEqual(attempts, [False, (True, "Current master key is incorrect."),
                                    (True, "Current master key is incorrect.")])
        self.await_worker()
        envelope = json.loads(self.path.read_bytes())
        for key in ("salt", "iv"):
            self.assertNotEqual(original[key], envelope[key])
        self.assertFalse(any(original_key))
        self.assertEqual(self.win.appkey, b"replacement")
        self.assertEqual(engine.load_vault(self.path, b"replacement"), w.vault)
        with self.assertRaises(engine.VaultError):
            engine.load_vault(self.path, b"master")
        candidate = bytearray(b"failed change")
        with patch.object(engine, "save_vault", side_effect=engine.VaultError("Write failed.")):
            w.write_vault(candidate)
            self.await_worker()
        self.assertFalse(any(candidate))
        self.assertEqual(self.win.appkey, b"replacement")
        self.assertEqual(w.banner.badge.property("severity"), "error")

    def test_two_step_overwrite(self):
        self.win.reset()
        gate = self.win.gate
        self.path.write_bytes(b"existing contents")
        gate.set_path(str(self.path), creating=True)
        gate.key.entry.setText("new master")
        gate.confirm_key.entry.setText("new master")
        with patch("pc.ui.gate.confirm", side_effect=[False, True]) as confirm:
            gate.submit()
            confirm.assert_not_called()
            self.assertTrue(gate.replace.isVisible())
            self.assertTrue(gate.banner.isVisible())
            self.assertIsNone(self.win.thread)
            gate.replace.setChecked(True)
            gate.submit()
            confirm.assert_called_once_with(
                gate, "Confirm file replacement",
                f"Are you absolutely sure?\nThis will permanently overwrite all existing contents of:\n{self.path}",
            )
            self.assertIsNone(self.win.thread)
            self.assertEqual(self.path.read_bytes(), b"existing contents")
            gate.submit()
            self.await_worker()
        self.assertEqual(engine.load_vault(self.path, b"new master"), engine.empty_vault())

    def test_idle_banner_and_fade_cleanup(self):
        banner = self.w.banner
        self.assertFalse(banner.isVisible())
        banner.countdown(CLIPBOARD_TIMEOUT_MS)
        self.assertTrue(banner.isVisible())
        banner.notify("Busy")
        banner.clear()
        self.assertTrue(banner.isVisible())
        banner.countdown(0)
        QTest.qWait(TOKENS["expiry_hold_ms"] + 100)
        self.assertFalse(banner.isVisible())
        self.w.explorer.tree.setCurrentItem(self.w.explorer.tree.items[self.entry["id"]])
        self.assertIsNotNone(self.w.detail.graphicsEffect())
        self.w.edit_entry()
        self.assertIsNone(self.w.detail.graphicsEffect())
        self.await_fade(self.w.editor)
        self.win.reset()
        self.assertFalse(self.win.gate.banner.isVisible())
        self.win.gate.banner.notify("Choose a vault")
        self.assertTrue(self.win.gate.banner.isVisible())
        self.win.gate.banner.clear()
        self.assertFalse(self.win.gate.banner.isVisible())
        QTest.qWait(TOKENS["fade_ms"] + 100)
        self.assertIsNone(self.win.gate.graphicsEffect())

    def test_theme_fade_reverses_and_updates_both_screens(self):
        transition = self.win.theme_transition
        animation = transition.animation
        button = self.w.theme_button
        self.assertEqual(button.text(), "Switch to Light")

        def check_finished(colors):
            deadline = time.monotonic() + 2
            while animation.state() == QAbstractAnimation.State.Running and time.monotonic() < deadline:
                QTest.qWait(10)
            self.assertFalse(transition.isVisible())
            self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name(), colors["base"])

        button.click()
        self.assertTrue(transition.isVisible())
        self.assertEqual(animation.state(), QAbstractAnimation.State.Running)
        animation.setCurrentTime(animation.duration() // 3)
        self.assertGreater(transition.veil.alphaF(), 0)
        button.click()
        self.assertEqual(animation.direction(), QAbstractAnimation.Direction.Backward)
        check_finished(DARK)

        button.click()
        check_finished(LIGHT)
        self.assertEqual(button.text(), "Switch to Dark")
        self.win.lock()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        gate_button = self.win.gate.theme_button
        self.assertEqual(gate_button.text(), "Switch to Dark")
        gate_button.click()
        check_finished(DARK)
        self.assertEqual(gate_button.text(), "Switch to Light")

    def test_tab_fades_follow_visible_pages_and_clean_up(self):
        w = self.w
        bar = w.tabs.tabBar()
        QTest.mouseClick(bar, Qt.MouseButton.LeftButton, pos=bar.tabRect(1).center())
        self.assertIs(w.tabs.currentWidget(), w.notes)
        self.assertLess(w.notes.graphicsEffect().opacity(), 1)
        QTest.mouseClick(bar, Qt.MouseButton.LeftButton, pos=bar.tabRect(0).center())
        self.assertIsNone(w.notes.graphicsEffect())
        self.assertIsNotNone(w.accounts.graphicsEffect())

        w.edit_entry()
        w.editor.tabs.setCurrentIndex(1)
        rules_page = w.editor.tabs.currentWidget()
        self.assertIsNone(w.accounts.graphicsEffect())
        self.assertIsNone(w.editor.graphicsEffect())
        self.assertIsNotNone(rules_page.graphicsEffect())

        rules = w.editor.generator.findChild(FadeTabs)
        rules.setCurrentIndex(1)
        self.assertIsNotNone(rules.currentWidget().graphicsEffect())
        self.assertIsNone(rules_page.graphicsEffect())

        w.editor.generator.mode.setCurrentIndex(w.editor.generator.mode.findData("pin"))
        self.assertIsNone(rules.currentWidget().graphicsEffect())
        page = w.editor.generator.stack.currentWidget()
        self.assertIsNotNone(page.graphicsEffect())
        self.await_fade(page)
        self.assertEqual(w.editor.generator.settings()[0], "pin")

    def test_checkbox_indicators_in_both_themes(self):
        self.w.edit_entry()
        self.w.editor.tabs.setCurrentIndex(1)
        QTest.qWait(TOKENS["fade_ms"] + 100)
        check = self.w.editor.remember

        def indicator_colors():
            option = QStyleOptionButton()
            check.initStyleOption(option)
            rect = check.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, check)
            image = check.grab(rect).toImage()
            return {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())}

        for colors in (DARK, LIGHT):
            with self.subTest(theme=colors["base"]):
                check.setEnabled(True)
                check.setTristate(False)
                check.setChecked(False)
                check.setFocus()
                self.assertTrue({colors["inset"], colors["focus"]} <= indicator_colors())
                QTest.keyClick(check, Qt.Key.Key_Space)
                self.assertTrue(check.isChecked())
                self.assertTrue({colors["mark"], colors["check_ink"]} <= indicator_colors())
                check.setCheckState(Qt.CheckState.PartiallyChecked)
                self.assertIn(colors["check_ink"], indicator_colors())
                check.setEnabled(False)
                self.assertTrue({colors["disabled_mark"], colors["disabled_check_ink"]} <= indicator_colors())
                check.setChecked(False)
                self.assertIn(colors["disabled_bg"], indicator_colors())
            if colors is DARK:
                self.win.toggle_theme()
                QTest.qWait(TOKENS["theme_ms"] + 100)

    def test_tree_moves_depth_and_selection(self):
        w = self.w
        explorer = w.explorer
        source_id = self.entry["id"]
        group_id = self.group["id"]
        self.assertTrue(explorer.tree.dragEnabled())
        self.assertEqual(explorer.tree.items[group_id].text(0), "Gaming · 0 items")
        explorer.tree.setCurrentItem(explorer.tree.items[source_id])
        self.assertTrue(explorer.tree.move_item(explorer.tree.items[source_id], explorer.tree.items[group_id]))
        self.assertIs(self.group["children"][0], self.entry)
        self.assertEqual(explorer.tree.items[group_id].text(0), "Gaming · 1 item")
        self.assertEqual(w.detail.path.value, "Accounts / Gaming")
        self.assertIsNotNone(explorer.tree.itemWidget(explorer.tree.items[source_id], 1))
        self.assertFalse(explorer.tree.move_item(explorer.tree.items[group_id], explorer.tree.items[source_id]))
        picker = FolderPicker(explorer.root, self.entry, self.group, explorer)
        self.assertEqual(picker.tree.topLevelItem(0).text(0), "Accounts")
        picker.reject()
        notes = w.notes
        self.assertTrue(notes.tree.dragEnabled())
        root = notes.tree.nodes["root"]
        parent = root
        for depth in range(engine.MAX_TREE_DEPTH):
            child = folder(str(depth))
            parent["children"].append(child)
            parent = child
        other = folder("Other")
        note = dict(type="note", id=engine.new_id(), name="Text", content="original")
        root["children"].extend([other, note])
        notes.after_move("root")
        self.assertEqual(notes.tree.items[other["id"]].text(0), "Other · 0 items")
        self.assertFalse(notes.tree.move_item(notes.tree.items[other["id"]], notes.tree.items[parent["id"]]))
        self.assertEqual(w.banner.badge.property("severity"), "warning")
        first = root["children"][0]
        self.assertFalse(notes.tree.move_item(notes.tree.items[first["id"]], notes.tree.items[parent["id"]]))
        self.assertTrue(notes.tree.move_item(notes.tree.items[note["id"]], notes.tree.items[parent["id"]]))
        self.assertEqual(notes.tree.items[parent["id"]].text(0), f"{parent['name']} · 1 item")
        notes.editor.setPlainText("changed")
        self.assertEqual(parent["children"][0]["content"], "changed")
        self.assertTrue(notes.tree.move_item(notes.tree.items[note["id"]], notes.tree.topLevelItem(0), 0))
        self.assertEqual(notes.tree.items[parent["id"]].text(0), f"{parent['name']} · 0 items")
        self.assertIs(root["children"][0], note)
        engine.validate_vault(w.vault)
        self.assertEqual(w.indicator.text(), "Unsaved")

    def test_idle_lock_during_rotation_wipes_live_containers(self):
        w = self.w
        account_fields = self.entry["custom_fields"]
        note = dict(type="note", id=engine.new_id(), name="Test", content="text")
        w.vault["notes"]["children"].append(note)
        old_key = self.win.appkey
        pending = bytearray(b"next master")
        self.assertEqual(self.win.idle_timer.interval(), 300000)
        w.write_vault(pending)
        self.win.auto_lock()
        self.assertIsNone(self.win.workspace)
        self.assertFalse(any(old_key))
        self.assertFalse(any(pending))
        for container in (self.entry, self.group, account_fields, note, w.vault):
            self.assertFalse(container)
        self.await_worker()
        self.assertIn("new key", self.win.gate.banner.message.text())
        self.assertTrue(engine.load_vault(self.path, b"next master")["accounts"]["children"])

    def test_native_drag_gesture_in_both_explorers(self):
        if self.app.platformName() != "minimal":
            self.skipTest("The minimal Qt platform provides a self-contained drag loop")
        w = self.w
        notes = w.notes
        note = dict(type="note", id=engine.new_id(), name="Text", content="original")
        group = folder("Archive")
        notes.tree.nodes["root"]["children"].extend([note, group])
        notes.after_move("root")
        for tab, explorer, source, destination in (
            (w.accounts, w.explorer, self.entry, self.group),
            (notes, notes, note, group),
        ):
            w.tabs.setCurrentWidget(tab)
            self.app.processEvents()
            tree = explorer.tree
            def point(node):
                rect = tree.visualItemRect(explorer.tree.items[node["id"]])
                pos = QPoint(rect.left() + 12, rect.center().y())
                return self.win.mapFromGlobal(tree.viewport().mapToGlobal(pos))

            start, end = point(source), point(destination)
            handle = self.win.windowHandle()
            left, no_modifiers = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
            QTest.mousePress(handle, left, no_modifiers, start)
            QTimer.singleShot(60, lambda: QTest.mouseMove(handle, end))
            QTimer.singleShot(100, lambda: QTest.mouseMove(handle, end + QPoint(1, 0)))
            QTimer.singleShot(150, lambda: QTest.mouseRelease(handle, left, no_modifiers, end))
            timeout = QTimer()
            timeout.setSingleShot(True)
            timeout.timeout.connect(QDrag.cancel)
            timeout.start(2000)
            QTest.mouseMove(handle, start + QPoint(self.app.startDragDistance() + 2, 0))
            QTest.qWait(180)
            timeout.stop()
            self.assertEqual(destination["children"], [source])
            self.assertEqual(explorer.tree.items[source["id"]].parent(), explorer.tree.items[destination["id"]])

    def test_keyboard_activity_restarts_idle_timer(self):
        self.win.idle_timer.start(300)
        QTest.qWait(160)
        QTest.keyClicks(self.w.explorer.search, "abc")
        self.assertGreater(self.win.idle_timer.remainingTime(), 200)
        QTest.qWait(350)
        self.assertIsNone(self.win.workspace)
        self.assertIn("inactivity", self.win.gate.banner.message.text())

    def test_clipboard_expiry_and_manual_clear(self):
        if os.name != "nt":
            self.skipTest("Exercises the Win32 ownership guard")
        with patch("pc.ui.window.windows_clipboard", return_value=31) as clipboard:
            self.win.copy_password("test value")
            self.assertEqual(self.w.banner.seconds.text(), "20s")
            self.assertTrue(self.win.clipboard_timer.isActive())
            QTest.qWait(120)
            self.assertLess(self.w.banner.progress.value(), 20000)
            self.w.banner.clip.findChild(QPushButton).click()
            clipboard.assert_called_with(int(self.win.winId()), expected_sequence=31)
            self.assertFalse(self.win.clipboard_timer.isActive())
            self.win.copy_password("identifier")
            with patch.object(self.win, "clipboard_elapsed") as elapsed:
                elapsed.elapsed.return_value = 20000
                self.win.tick_clipboard()
            self.assertIsNone(self.win.clipboard_sequence)
            self.assertEqual(self.w.banner.seconds.text(), "0s")
            self.assertEqual(self.w.banner.progress.value(), 0)
            self.assertFalse(self.w.banner.clear_button.isVisible())
