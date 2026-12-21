import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from threading import Event
from unittest.mock import MagicMock, patch

from PyQt6.QtCore import QAbstractAnimation, QEvent, QPoint, QSettings, QSignalBlocker, QTimer, Qt
from PyQt6.QtGui import QColor, QContextMenuEvent, QDrag, QPalette, QTextCursor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import (
    QApplication, QColorDialog, QDialog, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton,
    QTabWidget, QWidget, QWIDGETSIZE_MAX,
)

from pc import engine
from pc.ui.account_editor import AccountEditor
from pc.ui.key2_profiles import FINGERPRINT_COLUMN, ProfileDialog, REFERENCES_COLUMN
from pc.ui.key2_source import CUSTOM, INVALID_KEY, SESSION, Key2Source
from pc.ui.tree_actions import FolderPicker
from pc.ui.banner import NotificationBanner
from pc.ui.buttons import (
    COPIED, COPY, CopyButton, EDITOR_PASSWORD_SOURCE, THEME_JSON_SOURCE,
    account_field_source, account_note_source, account_password_source, account_username_source,
)
from pc.ui.controls import TOGGLE_WIDTH
from pc.ui.motion import MotionTimer
from pc.ui.reveal_dialogs import RenameReveal
from pc.ui.reveal_widgets import LineReveal
from pc.ui.settings import SettingsView
from pc.ui.reveal import (
    GLYPH_TICK_MS, REVEAL_MS, REVEAL_SWEEP_MS, SCRAMBLE_HOLD_MS,
    reveal_animations_enabled, revealable_graphemes, settled_count, substitute_glyph,
)
from pc.ui.system import (
    CF_UNICODETEXT, CLIPBOARD_CLOUD_OPT_OUT_FORMAT, CLIPBOARD_HISTORY_OPT_OUT_FORMAT,
    CLIPBOARD_MONITOR_EXCLUDE_DATA, CLIPBOARD_MONITOR_EXCLUDE_FORMAT, CLIPBOARD_OPT_OUT_DWORD,
    PROTECTED_NAMES, RECENT_VAULT_PATH_KEY, WDA_EXCLUDEFROMCAPTURE, WDA_MONITOR, WDA_NONE,
    _source_filenames, check_vault_path, clear_recent_vault_path, load_gate_theme,
    load_recent_vault_path, save_gate_theme, save_recent_vault_path, set_screenshot_protection,
    windows_clipboard,
)
from pc.ui.palettes import COLOR_TOKENS, DEFAULT_THEME, PRESETS, THEME_NAMES, control_colors, resolve_colors
from pc.ui.theme_studio import COPY_JSON, color_feedback
from pc.ui.theme import TOKENS
from pc.ui.transitions import remaining_page_fade
from pc.ui.vault_saves import NOTEPAD_DEBOUNCE_MS
from pc.ui.widgets import (
    CLIPBOARD_TIMEOUT_MS, IDLE_LOCK_MS, MILLISECONDS_PER_MINUTE, MILLISECONDS_PER_SECOND, SecretField,
)
from pc.ui.window import VaultWindow
from pc.ui.workspace import matches_key


WORKER_TIMEOUT_SECONDS = 10
JSON_INDENT = 2
EVENT_POLL_MS = 10
MODAL_TIMEOUT_MS = 5000
ANIMATION_TIMEOUT_SECONDS = 3
DEBOUNCE_MARGIN_MS = 200
CUSTOM_BACKGROUND = "#192a38"
CUSTOM_ACCENT = "#7DBBCA"
CLIPBOARD_SEQUENCE = 31
FAKE_HWND = 4242
CHANGED_HWND = 9090
IDLE_OVERAGE_SECONDS = 1
SHORTER_ELAPSED_SECONDS = 90
UNPAIRED_SURROGATE = "\ud800"
FAKE_CLIPBOARD_HANDLE_BASE = 100
CUSTOM_THEME_ACCENT = "#44aa88"
CUSTOM_THEME_BACKGROUND = "#12161a"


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


class RevealTimingTests(unittest.TestCase):
    def test_hold_cubic_sweep_and_glyph_cycle(self):
        sample_count = 8
        midpoint = SCRAMBLE_HOLD_MS + REVEAL_SWEEP_MS // 2
        self.assertEqual(REVEAL_MS, 840)
        self.assertEqual(settled_count(sample_count, SCRAMBLE_HOLD_MS), 0)
        self.assertEqual(settled_count(sample_count, midpoint), 1)
        self.assertEqual(settled_count(sample_count, REVEAL_MS), sample_count)
        self.assertEqual(substitute_glyph(0, 0), substitute_glyph(0, GLYPH_TICK_MS - 1))
        self.assertNotEqual(substitute_glyph(0, 0), substitute_glyph(0, GLYPH_TICK_MS))

    def test_grapheme_ranges_use_utf16_and_skip_whitespace_and_controls(self):
        value = "A\u0301 B\n👩\u200d💻\tC\x00"
        self.assertEqual(list(revealable_graphemes(value)), [(0, 2), (3, 4), (5, 10), (11, 12)])


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "minimal")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.settings_directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name, "vault")
        self.gate_ini = str(Path(self.settings_directory.name, "gate.ini"))
        self.qsettings_patch = patch(
            "pc.ui.system.QSettings",
            side_effect=lambda *args, **kwargs: QSettings(self.gate_ini, QSettings.Format.IniFormat),
        )
        self.qsettings_patch.start()
        self.addCleanup(self.qsettings_patch.stop)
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
        deadline = time.monotonic() + WORKER_TIMEOUT_SECONDS
        while self.win.thread is not None and time.monotonic() < deadline:
            QTest.qWait(EVENT_POLL_MS)
        self.assertIsNone(self.win.thread)

    def saved_vault(self):
        self.await_worker()
        return engine.load_vault(self.path, b"master")

    def save_profile(self, name, key, *, edit=False):
        manager = self.w.settings.profiles
        dialogs = []

        def fill(dialog):
            dialogs.append(dialog)
            dialog.name.setText(name)
            dialog.key.entry.setText(key)
            dialog.save.click()

        with patch.object(ProfileDialog, "exec", fill):
            (manager.edit if edit else manager.add).click()
        self.assertEqual(dialogs[0].key.entry.text(), "")
        self.assertFalse(dialogs[0].key.entry.isUndoAvailable())
        self.assertEqual(dialogs[0].key.entry.echoMode(), QLineEdit.EchoMode.Password)
        return manager.selected()

    def create_note(self):
        w = self.w
        w.tabs.setCurrentWidget(w.notes)
        with patch.object(w.notes, "prompt_name", return_value="Daily"):
            w.notes.create_item("note")
        self.await_worker()
        return w.notes.editor

    def await_fade(self, widget):
        deadline = time.monotonic() + ANIMATION_TIMEOUT_SECONDS
        while widget.graphicsEffect() is not None and time.monotonic() < deadline:
            QTest.qWait(EVENT_POLL_MS)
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
        self.settings_directory.cleanup()

    def set_mode(self, mode):
        selector = self.w.editor.generator.mode
        selector.setCurrentIndex(selector.findData(mode))
        self.assertEqual(selector.currentData(), mode)

    def test_profile_dialog_validation_masking_and_lock_cleanup(self):
        w = self.w
        manager = w.settings.profiles
        dialog = ProfileDialog(manager, None)
        dialog.name.setText(" \t ")
        dialog.key.entry.setText("private")
        self.assertFalse(dialog.save.isEnabled())
        self.assertEqual(dialog.key.entry.echoMode(), QLineEdit.EchoMode.Password)
        self.assertIn(engine.fingerprint("private"), dialog.fingerprint.text())
        dialog.key.reveal.click()
        self.assertEqual(dialog.key.entry.echoMode(), QLineEdit.EchoMode.Normal)
        dialog.reject()
        self.assertFalse(dialog.key.entry.text())
        self.assertFalse(dialog.key.entry.isUndoAvailable())
        self.assertFalse(w.dirty)
        w.new_entry()
        keys = w.editor.keys
        keys.session.entry.setText("temporary")
        keys.session.reveal.click()
        QTest.keyClicks(keys.session.entry, " key")
        self.assertEqual(keys.session.entry.echoMode(), QLineEdit.EchoMode.Normal)
        self.assertIn(engine.fingerprint("temporary key"), keys.fingerprint.text())
        keys.selector.setCurrentIndex(keys.selector.findData(CUSTOM))
        self.assertEqual(keys.session.entry.echoMode(), QLineEdit.EchoMode.Password)
        self.assertFalse(keys.custom.entry.text())
        keys.custom.entry.setText("custom")
        keys.custom.reveal.click()
        w.editor.generate_button.click()
        self.await_worker()
        self.assertTrue(w.editor.password.entry.text())
        w.editor.password.reveal.click()
        QTest.keyClicks(keys.custom.entry, "!")
        self.assertEqual(keys.custom.entry.echoMode(), QLineEdit.EchoMode.Normal)
        self.assertIn(engine.fingerprint("custom!"), keys.fingerprint.text())
        self.assertFalse(w.editor.password.entry.text())
        self.assertEqual(w.editor.password.entry.echoMode(), QLineEdit.EchoMode.Password)
        w.tabs.setCurrentWidget(w.notes)
        self.assertEqual(keys.custom.entry.echoMode(), QLineEdit.EchoMode.Password)
        w.tabs.setCurrentWidget(w.accounts)
        keys.custom.reveal.click()
        self.set_mode(engine.MANUAL)
        self.assertEqual(keys.custom.entry.echoMode(), QLineEdit.EchoMode.Password)
        self.set_mode("password")
        keys.custom.reveal.click()
        self.assertEqual(keys.custom.entry.echoMode(), QLineEdit.EchoMode.Normal)
        dialog = ProfileDialog(manager, None)
        dialog.key.entry.setText("draft")
        dialog.show()
        self.win.auto_lock()
        for field in (dialog.key, keys.custom, keys.session):
            self.assertEqual(field.entry.echoMode(), QLineEdit.EchoMode.Password)
            self.assertFalse(field.entry.text())
            self.assertFalse(field.entry.isUndoAvailable())
        self.assertFalse(self.path.exists())

    def test_profile_live_sync_counts_and_non_destructive_detach(self):
        w = self.w
        w.settings.auto_save.click()
        manager = w.settings.profiles
        profile = self.save_profile("  Home  ", "private profile key")
        self.assertEqual(profile["name"], "Home")
        profile["future"] = {"data": [None, True]}
        profile_id = profile["id"]
        self.entry["key2_profile_id"] = profile_id.upper()
        other = self.entry | dict(id=engine.new_id(), custom_key2="override")
        self.group["children"].append(other)
        w.explorer.rebuild(self.entry["id"])
        w.load_form(self.entry)
        w.detail.recipe.toggle.click()
        self.assertEqual(w.detail.key_source.text(), "Key 2: Home")
        w.edit_entry()
        keys = w.editor.keys
        self.assertFalse(keys.custom.isVisible() or keys.session.isVisible())
        self.assertFalse(keys.custom.entry.text() or keys.session.entry.text())
        self.assertEqual(keys.selector.currentData(), profile_id)
        self.assertFalse(w.editor.draft())
        w.editor.extra.note.setPlainText("keep my draft")
        w.editor.generate_button.click()
        self.await_worker()
        preview = w.editor.password.entry.text()
        self.assertTrue(preview)
        w.tabs.setCurrentWidget(w.settings)
        self.assertIs(self.save_profile("Personal", profile["key"], edit=True), profile)
        self.assertEqual(w.editor.password.entry.text(), preview)
        self.assertEqual(keys.selector.currentText(), "Personal")
        self.assertEqual(w.detail.key_source.text(), "Key 2: Personal")
        self.save_profile("Personal", "new secret", edit=True)
        self.assertEqual(profile["id"], profile_id)
        self.assertEqual(profile["future"], {"data": [None, True]})
        self.assertIn(engine.fingerprint("new secret"), keys.fingerprint.text())
        self.assertFalse(w.editor.password.entry.text() or w.editor.copy_password.isEnabled())
        row = manager.tree.currentItem()
        columns = [row.text(column) for column in range(manager.tree.columnCount())]
        self.assertEqual(columns, ["Personal", engine.fingerprint("new secret"), "2 accounts"])
        with patch("pc.ui.key2_profiles.confirm", return_value=False) as confirm:
            manager.delete.click()
            warning = confirm.call_args.args[-1]
            for word in ("2 accounts", "detached", "passwords", "intact"):
                self.assertIn(word, warning)
        self.assertEqual(w.vault["key2_profiles"], [profile])
        with patch("pc.ui.key2_profiles.confirm", return_value=True):
            manager.delete.click()
        self.assertFalse(w.vault["key2_profiles"])
        for entry in (self.entry, other):
            self.assertEqual(entry["password"], "123456")
            self.assertNotIn("key2_profile_id", entry)
        self.assertEqual(other["custom_key2"], "override")
        self.assertEqual(keys.selector.currentData(), SESSION)
        self.assertEqual(w.detail.key_source.text(), "Key 2: Manual / Unsaved")
        self.assertEqual(w.editor.extra.note.vault_text(), "keep my draft")
        self.assertFalse(w.editor.generate_button.isEnabled())
        self.assertFalse(self.path.exists())

    def test_default_profile_source_changes_update_account_references(self):
        w = self.w
        w.settings.auto_save.click()
        manager = w.settings.profiles
        first = self.save_profile("First", "first key")
        second = self.save_profile("Default", "default key")
        second["id"] = engine.DEFAULT_KEY2_PROFILE_ID
        manager.refresh()
        w.new_entry()
        keys = w.editor.keys
        self.assertEqual(keys.selector.currentData(), second["id"])
        self.assertTrue(w.editor.primary.isEnabled())
        w.editor.label.setText("Created")
        w.editor.primary.click()
        self.await_worker()
        account = w.selected
        self.assertEqual(account["key2_profile_id"], second["id"])

        def references():
            return [manager.tree.topLevelItem(index).text(REFERENCES_COLUMN)
                    for index in range(manager.tree.topLevelItemCount())]

        self.assertEqual(references(), ["0 accounts", "1 account"])
        w.edit_entry()
        keys.selector.setCurrentIndex(keys.selector.findData(CUSTOM))
        self.assertFalse(w.editor.copy_password.isEnabled() or w.editor.primary.isEnabled())
        keys.custom.entry.setText("account key")
        w.editor.primary.click()
        self.await_worker()
        self.assertEqual(references(), ["0 accounts", "0 accounts"])
        self.assertEqual(account["custom_key2"], "account key")
        self.assertNotIn("key2_profile_id", account)
        self.assertEqual(w.detail.key_source.text(), "Key 2: Custom")
        w.edit_entry()
        keys.selector.setCurrentIndex(keys.selector.findData(SESSION))
        self.assertFalse(keys.session.entry.text())
        keys.session.entry.setText("session only")
        w.editor.primary.click()
        self.await_worker()
        self.assertNotIn("custom_key2", account)
        self.assertNotIn("key2_profile_id", account)
        self.assertNotIn("session only", str(w.vault))
        w.edit_entry()
        keys.selector.setCurrentIndex(keys.selector.findData(first["id"]))
        w.editor.primary.click()
        self.await_worker()
        self.assertEqual(references(), ["1 account", "0 accounts"])
        with patch("pc.ui.accounts_tree.confirm", return_value=True):
            w.delete_entry()
        self.assertEqual(references(), ["0 accounts", "0 accounts"])

    def test_detached_note_save_and_manual_conversion_preserve_uuid(self):
        w = self.w
        profile = self.save_profile("Other", "available")
        self.await_worker()
        missing = engine.new_id().upper()
        self.entry["key2_profile_id"] = missing
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[self.entry["id"]])
        self.assertEqual(w.detail.key_source.text(), "Key 2: Detached profile")
        w.edit_entry()
        editor = w.editor
        keys = editor.keys
        self.assertEqual(keys.selector.currentText(), "Detached profile")
        self.assertFalse(editor.draft() or editor.generate_button.isEnabled())
        editor.extra.note.setPlainText("note only")
        editor.primary.click()
        self.assertEqual(self.saved_vault()["accounts"]["children"][-1]["key2_profile_id"], missing)
        self.assertEqual(self.entry["password"], "123456")
        w.edit_entry()
        keys.selector.setCurrentIndex(keys.selector.findData(profile["id"]))
        self.assertTrue(editor.generate_button.isEnabled())
        self.set_mode(engine.MANUAL)
        editor.password.entry.setText("direct")
        editor.primary.click()
        self.await_worker()
        self.assertEqual(self.entry["key2_profile_id"], missing)
        self.assertTrue(w.detail.key_source.isHidden())
        self.entry["custom_key2"] = "old override"
        w.load_form(self.entry)
        w.edit_entry()
        editor.extra.note.setPlainText("still manual")
        editor.primary.click()
        self.await_worker()
        self.assertEqual(self.entry["key2_profile_id"], missing)
        self.assertEqual(self.entry["custom_key2"], "old override")

    def test_recipe_disclosure_resets_and_manual_hides_generated_metadata(self):
        w = self.w
        detail = w.detail
        manual = self.entry | dict(id=engine.new_id(), mode=engine.MANUAL, identifier="", custom_fields=[], note="")
        w.vault["accounts"]["children"].append(manual)
        w.explorer.rebuild(self.entry["id"])
        w.load_form(self.entry)
        self.assertTrue(detail.login.isVisible() and detail.copy_login.isEnabled())
        self.assertTrue(detail.note.isVisible() and detail.fields.isVisible())
        self.assertTrue(detail.password.isVisible())
        self.assertFalse(any(pill.isVisible() for pill in detail.pills))
        self.assertFalse(detail.entropy_summary.isVisible())
        detail.recipe.toggle.click()
        self.assertTrue(all(pill.isVisible() and pill.value for pill in detail.pills))
        self.assertTrue(detail.entropy_summary.isVisible())
        self.assertIn("bits", detail.pills[-1].value)
        detail.recipe.toggle.click()
        self.await_fade(detail.recipe.body)
        self.assertFalse(detail.recipe.body.isVisible())
        detail.recipe.toggle.click()
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[manual["id"]])
        self.assertIs(w.selected, manual)
        self.assertFalse(detail.recipe.body.isVisible())
        for widget in (detail.login_label, detail.login, detail.copy_login, detail.note, detail.fields):
            self.assertFalse(widget.isVisible())
        detail.recipe.toggle.click()
        self.assertEqual([pill.value for pill in detail.pills if pill.isVisible()],
                         [f"v{manual['version']}", "Manual", "Entropy unavailable"])
        self.assertIn("Manual", detail.entropy_summary.text())
        w.edit_entry()
        w.editor.back.click()
        self.assertFalse(detail.recipe.toggle.isChecked())

    def test_single_scroll_flow_mode_rules_and_optional_fields(self):
        w = self.w
        editor = w.editor
        panel = editor.generator
        w.new_entry()
        self.assertFalse(editor.findChildren(QTabWidget))
        self.assertTrue(editor.scroll.widgetResizable())
        self.assertEqual([panel.mode.itemText(i) for i in range(panel.mode.count())],
                         ["Password", "Pattern", "Passphrase", "PIN", "Manual"])
        self.assertFalse(editor.extra.body.isVisible())
        self.assertFalse(panel.advanced.body.isVisible())
        self.assertTrue(panel.preset.isVisible() and panel.entropy.isVisible())
        self.assertFalse(editor.primary.isEnabled() or editor.generate_button.isEnabled())
        panel.advanced.toggle.click()
        self.assertFalse(editor.draft())
        self.assertTrue(editor.version.isVisible() and panel.remove.isVisible())
        editor.keys.session.entry.setText("demo")
        for mode, settings in engine.DEFAULTS.items():
            with self.subTest(mode=mode):
                self.set_mode(mode)
                self.assertEqual(panel.settings(), (mode, settings))
                self.assertTrue(all(control.isVisible() for control in panel.controls[mode].values()))
                self.assertIn("bits", panel.entropy.text())
                self.assertTrue(editor.primary.isEnabled() and editor.generate_button.isEnabled())
        self.set_mode("pattern")
        pattern = panel.controls["pattern"]["pattern"]
        pattern.clear()
        self.assertFalse(editor.primary.isEnabled() or editor.generate_button.isEnabled())
        self.assertIn("Pattern length", panel.entropy.text())
        pattern.setText("UU-dd")
        self.assertTrue(editor.primary.isEnabled())
        panel.advanced.toggle.click()
        self.await_fade(panel.advanced.body)
        self.assertFalse(pattern.isVisible())
        editor.extra.toggle.click()
        self.click_editor_button("Add Field")
        editor.extra.fields.cellWidget(0, 0).setText("Website")
        self.click_editor_button("Remove Field")
        self.assertEqual(editor.extra.custom_fields(), [])
        for note, fields in (("", []), ("Note", []), ("", self.entry["custom_fields"])):
            w.load_form(self.entry | dict(note=note, custom_fields=fields))
            w.edit_entry()
            self.assertEqual(editor.extra.body.isVisible(), bool(note or fields))
            self.assertFalse(panel.advanced.body.isVisible())
            self.assertFalse(editor.draft())

    def test_generate_and_save_commits_once_after_profile_write(self):
        w = self.w
        editor = w.editor
        w.new_entry()
        editor.label.setText("Service")
        editor.identifier.setEditText("demo")
        profile = self.save_profile("Work", "demo key")
        self.assertEqual(editor.keys.selector.currentData(), profile["id"])
        self.assertIsNotNone(self.win.thread)
        params = editor.params()
        self.click_editor_button("Generate && Save")
        self.assertIsNotNone(self.win.queued_work)
        self.assertIsNone(w.selected)
        saved = self.saved_vault()
        self.assertEqual(saved["accounts"]["children"], [self.group, self.entry, w.selected])
        self.assertEqual(w.selected["key2_profile_id"], profile["id"])
        self.assertEqual(w.selected["password"], engine.generate_secret(
            "demo key", **params, derivation=engine.FRAMED_DERIVATION))
        self.assertEqual(w.selected[engine.DERIVATION_FIELD], engine.FRAMED_DERIVATION)
        self.assertIs(w.panes.currentWidget(), w.detail)
        self.assertFalse(editor.draft() or w.dirty)
        self.assertEqual(w.indicator.text(), "Saved")

    def test_generate_and_save_with_auto_save_off_and_failed_generation_retry(self):
        w = self.w
        editor = w.editor
        w.settings.auto_save.click()
        w.new_entry()
        editor.label.setText("Pattern")
        self.set_mode("pattern")
        editor.keys.session.entry.setText("demo")
        with patch.object(engine, "generate_secret", side_effect=engine.VaultError("Try again")):
            editor.primary.click()
            self.await_worker()
        self.assertEqual(w.banner.message.text(), "Try again")
        self.assertTrue(editor.draft() and editor.primary.isEnabled())
        self.assertEqual(w.vault["accounts"]["children"], [self.group, self.entry])
        editor.primary.click()
        self.await_worker()
        self.assertEqual(w.selected["mode"], "pattern")
        self.assertTrue(w.dirty)
        self.assertFalse(self.path.exists())
        w.save()
        self.assertEqual(self.saved_vault(), w.vault)

    def test_manual_create_copy_edit_and_ctrl_s_draft_isolation(self):
        w = self.w
        editor = w.editor
        panel = editor.generator
        w.new_entry()
        self.set_mode(engine.MANUAL)
        for widget in (panel.preset, panel.entropy, panel.advanced, editor.keys, editor.generate_button):
            self.assertFalse(widget.isVisible())
        password = editor.password.entry
        self.assertFalse(password.isReadOnly())
        self.assertEqual(password.echoMode(), QLineEdit.EchoMode.Password)
        self.assertEqual(editor.primary.text(), "Save Entry")
        self.assertFalse(editor.primary.isEnabled() or editor.copy_password.isEnabled())
        value = "  🗝️ 密碼 e\u0301  "
        password.insert(value)
        self.assertTrue(editor.primary.isEnabled() and editor.copy_password.isEnabled())
        with patch.object(editor, "copy") as copy:
            editor.copy_password.click()
            copy.assert_called_once_with(value, source=EDITOR_PASSWORD_SOURCE)
        editor.password.reveal.click()
        self.assertEqual(password.echoMode(), QLineEdit.EchoMode.Normal)
        self.set_mode("password")
        self.assertTrue(password.isReadOnly())
        self.assertEqual(password.text(), "")
        self.assertFalse(editor.primary.isEnabled())
        self.set_mode(engine.MANUAL)
        self.assertEqual(password.text(), value)
        self.assertEqual(password.echoMode(), QLineEdit.EchoMode.Password)
        QTest.keyClick(password, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.saved_vault()["accounts"]["children"], [self.group, self.entry])
        self.assertTrue(editor.draft())
        with patch.object(engine, "generate_secret") as generate:
            editor.primary.click()
            account = self.saved_vault()["accounts"]["children"][-1]
            generate.assert_not_called()
        self.assertEqual(account["password"], value)
        self.assertEqual(account["version"], engine.LIMITS["version"][0])
        self.assertEqual(account["config"], {})
        self.assertNotIn(engine.DERIVATION_FIELD, account)
        self.assertNotIn("key2_profile_id", account)
        self.assertNotIn("custom_key2", account)
        self.assertEqual(w.detail.password.entry.text(), value)
        w.edit_entry()
        self.assertFalse(editor.draft())
        password.clear()
        self.assertFalse(editor.primary.isEnabled())
        password.setText(" ")
        editor.primary.click()
        self.assertEqual(self.saved_vault()["accounts"]["children"][-1]["password"], " ")

    def test_v4_extensions_and_key_overrides_survive_manual_conversion_and_upgrade(self):
        w = self.w
        editor = w.editor
        metadata = dict(key2_profile_id=engine.new_id(), custom_key2="override", future={"flag": [True, None]})
        config_extra = {"future_rule": {"list": ["a", "b"]}}
        field_extra = {"field_data": {"format": "private"}}
        self.entry.update(metadata, config=config_extra | {"no_repeats": True}, derivation=engine.FRAMED_DERIVATION)
        self.entry["custom_fields"][0].update(field_extra)
        original_version = self.entry["version"]
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[self.entry["id"]])
        w.edit_entry()
        editor.extra.fields.cellWidget(0, 1).setText("Updated")
        editor.extra.note.setPlainText("Updated note")
        editor.primary.click()
        self.await_worker()
        self.assertEqual(self.entry["config"]["future_rule"], config_extra["future_rule"])
        w.edit_entry()
        self.set_mode(engine.MANUAL)
        self.assertFalse(editor.primary.isEnabled())
        editor.password.entry.setText("direct")
        editor.primary.click()
        manual = self.saved_vault()["accounts"]["children"][-1]
        self.assertEqual(manual["mode"], engine.MANUAL)
        self.assertEqual(manual["config"], config_extra)
        self.assertNotIn(engine.DERIVATION_FIELD, manual)
        w.edit_entry()
        self.set_mode("passphrase")
        self.assertTrue(editor.password.entry.isReadOnly())
        self.assertFalse(editor.copy_password.isEnabled())
        self.assertEqual(editor.password.entry.text(), "")
        self.assertEqual(editor.keys.selector.currentData(), CUSTOM)
        self.assertEqual(editor.keys.custom.entry.text(), metadata["custom_key2"])
        editor.keys.custom.entry.setText("demo key")
        params = editor.params()
        editor.primary.click()
        upgraded = self.saved_vault()["accounts"]["children"][-1]
        self.assertEqual(upgraded["mode"], "passphrase")
        self.assertEqual(upgraded[engine.DERIVATION_FIELD], engine.FRAMED_DERIVATION)
        self.assertEqual(upgraded["password"], engine.generate_secret(
            "demo key", **params, derivation=engine.FRAMED_DERIVATION))
        self.assertEqual(manual["custom_key2"], metadata["custom_key2"])
        self.assertEqual(upgraded["custom_key2"], "demo key")
        for account in (manual, upgraded):
            self.assertEqual(account["version"], original_version)
            self.assertNotIn("key2_profile_id", account)
            self.assertEqual(account["future"], metadata["future"])
            self.assertEqual(account["note"], "Updated note")
            self.assertEqual(account["config"]["future_rule"], config_extra["future_rule"])
            self.assertEqual(account["custom_fields"], [field_extra | {"key": "Player", "value": "Updated"}])

    def test_legacy_generation_keeps_explicit_or_implicit_format_until_version_change(self):
        w = self.w
        editor = w.editor
        w.settings.auto_save.click()
        self.entry["version"] = engine.LIMITS["version"][0]
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[self.entry["id"]])
        for explicit in (False, True):
            with self.subTest(explicit=explicit):
                if explicit:
                    self.entry[engine.DERIVATION_FIELD] = engine.LEGACY_DERIVATION
                w.load_form(self.entry)
                w.edit_entry()
                editor.keys.session.entry.setText("demo")
                editor.label.setText(f"Renamed {explicit}")
                params = editor.params()
                editor.primary.click()
                self.await_worker()
                self.assertEqual(engine.DERIVATION_FIELD in self.entry, explicit)
                self.assertEqual(self.entry["password"], engine.generate_secret(
                    "demo", **params, derivation=engine.LEGACY_DERIVATION))
        w.edit_entry()
        editor.generator.advanced.toggle.click()
        editor.version.stepUp()
        editor.keys.session.entry.setText("demo")
        params = editor.params()
        self.assertFalse(editor.copy_password.isEnabled())
        editor.primary.click()
        self.await_worker()
        self.assertEqual(self.entry[engine.DERIVATION_FIELD], engine.FRAMED_DERIVATION)
        self.assertEqual(self.entry["password"], engine.generate_secret(
            "demo", **params, derivation=engine.FRAMED_DERIVATION))

    def test_late_generate_and_save_cannot_commit_after_navigation_or_draft_changes(self):
        w = self.w
        editor = w.editor
        w.new_entry()
        editor.label.setText("Draft")
        editor.keys.session.entry.setText("demo")
        with patch.object(editor, "run_task") as run:
            for change in (lambda: editor.keys.session.entry.setText("other"), lambda: w.tabs.setCurrentWidget(w.notes),
                           lambda: w.load_form(self.entry)):
                editor.primary.click()
                done = run.call_args.args[-1]
                change()
                done("stale")
                self.assertFalse(w.dirty)
                self.assertFalse(self.path.exists())
                self.assertNotEqual(editor.password.entry.text(), "stale")
                w.tabs.setCurrentWidget(w.accounts)
        self.assertEqual(self.entry["password"], "123456")
        self.assertEqual(w.vault["accounts"]["children"], [self.group, self.entry])

    def test_preview_and_manual_drafts_are_isolated_and_wiped_on_idle_lock(self):
        w = self.w
        editor = w.editor
        w.new_entry()
        self.set_mode(engine.MANUAL)
        editor.password.entry.setText("unsaved manual value")
        self.set_mode("password")
        self.assertTrue(editor.draft())
        with patch("pc.ui.workspace.confirm", return_value=False) as confirm:
            editor.back.click()
            confirm.assert_called_once()
        editor.keys.session.entry.setText("demo")
        editor.generate_button.click()
        self.await_worker()
        self.assertIs(w.panes.currentWidget(), editor)
        self.assertFalse(self.path.exists())
        self.assertEqual(editor.primary.text(), "Save Entry")
        preview = editor.password.entry.text()
        self.assertTrue(preview)
        self.set_mode(engine.MANUAL)
        self.assertEqual(editor.password.entry.text(), "unsaved manual value")
        self.set_mode("password")
        self.assertEqual(editor.password.entry.text(), preview)
        editor.keys.session.entry.setText("new key")
        self.assertEqual(editor.password.entry.text(), "")
        self.assertFalse(editor.copy_password.isEnabled())
        self.assertEqual(editor.primary.text(), "Generate && Save")
        self.win.auto_lock()
        self.assertEqual(editor.password.snapshot(), ("", ""))
        self.assertIsNone(editor.password.generated_for)
        self.assertIsNone(editor.baseline)
        self.assertFalse(self.path.exists())

    def test_inspect_edit_generate_and_reopen_without_session_key(self):
        w = self.w
        self.assertIsInstance(w.editor, AccountEditor)
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[self.entry["id"]])
        self.assertIs(w.panes.currentWidget(), w.detail)
        self.assertEqual(w.detail.pills[2].value, "6-Digit PIN")
        self.assertEqual(w.detail.fields.item(0, 1).text(), "One")
        w.edit_entry()
        note = "Key 2 reminder\nRecovery email 🔑"
        w.editor.extra.note.setPlainText(note)
        w.editor.extra.add_field()
        self.assertEqual(w.editor.extra.fields.cellWidget(1, 0).placeholderText(), "e.g. Website, Recovery Email")
        self.assertEqual(w.editor.extra.fields.cellWidget(1, 1).placeholderText(), "e.g. https://...")
        w.editor.extra.remove_field()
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
        w.editor.keys.session.entry.setText("sample key 2")
        self.assertFalse(w.editor.copy_password.isEnabled())
        self.assertTrue(w.editor.primary.isEnabled())
        self.assertEqual(w.editor.primary.text(), "Generate && Save")
        self.click_editor_button("Generate")
        self.await_worker()
        self.assertEqual(w.editor.password.entry.text(), "RVa8w&L4HU%ds$0f")
        self.assertTrue(w.editor.copy_password.isEnabled())
        with patch.object(w.editor, "copy") as managed_copy:
            w.editor.copy_password.click()
            managed_copy.assert_called_once_with(w.editor.password.entry.text(), source=EDITOR_PASSWORD_SOURCE)
        self.assertEqual(w.editor.password.reveal.text(), "Show")
        self.click_editor_button("Save Entry")
        self.assertNotIn("key2_profile_id", w.selected)
        self.assertNotIn("custom_key2", w.selected)
        self.assertEqual(w.editor.keys.session.entry.text(), "")
        w.save()
        self.await_worker()
        self.win.lock()
        self.assertIsNone(self.win.workspace)
        self.win.gate.set_path(str(self.path), creating=False)
        self.win.gate.key.entry.setText("master")
        self.win.gate.submit()
        self.await_worker()
        w = self.win.workspace
        self.assertEqual(w.editor.keys.session.entry.text(), "")
        self.assertFalse(w.vault["key2_profiles"])
        account = w.vault["accounts"]["children"][1]
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[account["id"]])
        self.assertEqual(w.detail.note.toPlainText(), note)
        w.edit_entry()
        w.editor.extra.note.clear()
        w.editor.save_entry()
        self.assertTrue(w.detail.note.isHidden())
        w.save()
        self.await_worker()
        self.assertFalse(self.saved_vault()["key2_profiles"])

    def test_editor_identifier_version_and_back_controls(self):
        w = self.w
        editor = w.editor
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[self.entry["id"]])
        w.edit_entry()
        editor.generator.advanced.toggle.click()
        self.assertFalse(editor.version.isVisible())
        self.assertEqual(editor.legacy_version_label.text(), "1001")
        self.click_editor_button("Change Version")
        self.assertTrue(editor.version.isVisible())
        self.assertEqual(editor.params()["version"], engine.LIMITS["version"][1])
        self.assertEqual(w.indicator.text(), "Entry draft")
        editor.identifier.setEditText(" \t ")
        self.click_editor_button("Save")
        self.assertEqual(w.vault["identifiers"], [])
        editor.identifier.setEditText("new alias")
        self.click_editor_button("Save")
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

    def test_custom_preset_selection_restores_the_matching_preset(self):
        panel = self.w.editor.generator
        standard = panel.preset.findText("Standard (16)")
        panel.preset.setCurrentIndex(standard)
        panel.preset.activated.emit(standard)
        settings = panel.settings()

        custom = panel.preset.findText("Custom settings")
        panel.preset.setCurrentIndex(custom)
        panel.preset.activated.emit(custom)

        self.assertEqual(panel.preset.currentText(), "Standard (16)")
        self.assertEqual(panel.settings(), settings)
        self.assertFalse(panel.remove.isEnabled())

    def test_new_draft_keeps_its_folder_when_search_clears_the_selection(self):
        w = self.w
        tree = w.explorer.tree
        tree.setCurrentItem(tree.items[self.group["id"]])
        w.new_entry()
        w.editor.label.setText("Nested draft")
        w.explorer.search.setText("no matching accounts")
        self.assertIsNone(tree.currentItem())
        self.assertFalse(tree.selectedItems())
        self.assertIs(w.panes.currentWidget(), w.editor)
        self.assertEqual(w.draft_parent_id, self.group["id"])

        w.editor.keys.session.entry.setText("sample key 2")
        w.editor.generate()
        self.await_worker()
        w.editor.save_entry()
        self.assertEqual(self.group["children"][0]["label"], "Nested draft")

    def test_search_deselects_hidden_details_and_rename_keeps_advanced_rules_open(self):
        w = self.w
        tree = w.explorer.tree
        tree.setCurrentItem(tree.items[self.entry["id"]])
        w.explorer.search.setText("  Example  ")
        self.assertIs(w.selected, self.entry)
        w.explorer.search.setText("  ")
        self.assertFalse(tree.currentItem().isHidden())
        w.explorer.search.setText("no matching accounts")
        self.assertIsNone(tree.currentItem())
        self.assertIsNone(w.selected)
        self.assertEqual(w.panes.currentIndex(), 0)
        self.assertEqual(w.explorer.empty_state.text(), "No matching accounts.")

        w.explorer.search.clear()
        tree.setCurrentItem(tree.items[self.entry["id"]])
        w.edit_entry()
        w.editor.generator.advanced.toggle.click()
        w.explorer.search.setText("no matching accounts")
        self.assertIsNone(w.selected)
        self.assertIs(w.editing_account, self.entry)
        w.explorer.search.clear()
        tree.setCurrentItem(tree.items[self.entry["id"]])
        w.explorer.rename()
        self.assertTrue(w.editor.generator.advanced.body.isVisible())

        w.new_entry()
        w.editor.label.setText("Discard this draft")
        with patch("pc.ui.workspace.confirm", side_effect=[False, True]):
            self.click_editor_button("Cancel")
            self.assertIs(w.panes.currentWidget(), w.editor)
            self.click_editor_button("Cancel")
        self.assertEqual(w.panes.currentIndex(), 0)
        self.assertIsNone(w.draft_parent_id)

    def test_preview_copy_uses_the_same_freshness_rule_as_save(self):
        editor = self.w.editor
        recipe = {"upper": False}
        entry = self.entry | {"version": 1, "mode": "password", "config": recipe, "password": "aaaaaaaaaaaaa1!b"}
        editor.load(entry)
        minimum = editor.generator.controls["password"]["min_upper"]
        self.assertFalse(minimum.isEnabled())
        minimum.setValue(minimum.maximum())
        self.assertTrue(editor.copy_password.isEnabled())
        editor.password.toggle()
        editor.password.entry.selectAll()
        with patch.object(editor.password.entry, "copy_value", return_value=True) as selection_copy:
            editor.password.entry.copy_selection()
            selection_copy.assert_called_once_with(entry["password"])
            editor.label.setText("Changed recipe")
            self.assertFalse(editor.copy_password.isEnabled())
            editor.password.entry.copy_selection()
            selection_copy.assert_called_once()

        with patch("pc.ui.window.windows_clipboard") as native_clipboard:
            self.assertFalse(self.win.copy_password(""))
            native_clipboard.assert_not_called()

    def test_note_edits_keep_untouched_separators_and_use_managed_copy(self):
        note = self.w.editor.extra.note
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

    def test_readonly_password_reveal_changes_paint_without_changing_copy_or_selection(self):
        w = self.w
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[self.entry["id"]])
        field = w.detail.password
        widget = field.entry
        self.await_fade(w.detail)
        field.toggle()
        self.assertTrue(widget.scramble.active)
        self.assertEqual(widget.scramble.duration(), REVEAL_MS)
        widget.setFocus()
        widget.selectAll()
        self.assertTrue(widget.scramble.active)
        selection = (widget.selectionStart(), widget.selectionEnd(), widget.cursorPosition())
        widget.scramble.setCurrentTime(0)
        with patch("pc.ui.reveal.substitute_glyph", wraps=substitute_glyph) as paint_glyph:
            scrambled = widget.grab().toImage()
            self.assertTrue(any(call.args[1] == 0 for call in paint_glyph.call_args_list))
            widget.scramble.setCurrentTime(GLYPH_TICK_MS)
            widget.grab()
            self.assertTrue(any(call.args[1] == GLYPH_TICK_MS for call in paint_glyph.call_args_list))
        with patch.object(widget, "copy_value", return_value=True) as copy:
            QTest.keyClick(widget, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
            copy.assert_called_once_with(self.entry["password"])
        self.assertEqual((widget.selectionStart(), widget.selectionEnd(), widget.cursorPosition()), selection)
        self.assertTrue(widget.scramble.active)
        widget.scramble.cancel()
        self.assertNotEqual(widget.grab().toImage(), scrambled)
        field.toggle()
        field.toggle()
        self.assertTrue(widget.scramble.active)
        field.toggle()
        self.assertFalse(widget.scramble.active)
        self.assertEqual(widget.echoMode(), QLineEdit.EchoMode.Password)
        self.assertEqual(widget.text(), self.entry["password"])

    def test_prefilled_reveals_interrupt_on_focus_and_section_hide(self):
        w = self.w
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[self.entry["id"]])
        detail = w.detail
        self.assertTrue(detail.title.scramble.active)
        self.assertTrue(detail.login.scramble.active)
        self.assertTrue(detail.note.scramble.active)
        self.assertTrue(detail.field_reveal.scramble.active)
        detail.grab()
        w.edit_entry()
        self.assertFalse(detail.title.scramble.active)
        self.assertFalse(detail.field_reveal.scramble.active)
        editor = w.editor
        field_name = editor.extra.fields.cellWidget(0, 0)
        self.assertTrue(editor.label.scramble.active)
        self.assertTrue(editor.identifier.lineEdit().scramble.active)
        self.assertTrue(editor.extra.note.scramble.active)
        self.assertTrue(field_name.scramble.active)
        editor.label.setFocus()
        self.assertFalse(editor.label.scramble.active)
        self.assertTrue(field_name.scramble.active)
        editor.extra.toggle.click()
        self.assertFalse(field_name.scramble.active)
        generator_key = editor.keys.session
        generator_key.entry.setText("sample key")
        generator_key.reveal.setFocus()
        generator_key.toggle()
        self.assertTrue(generator_key.entry.scramble.active)
        generator_key.entry.setFocus()
        self.assertFalse(generator_key.entry.scramble.active)

    def test_notepad_reveal_preserves_unicode_save_and_stops_on_input_and_lock(self):
        w = self.w
        note = {"id": engine.new_id(), "type": "note", "name": "Reveal sample",
                "content": "A\u0301\r\n👩\u200d💻\u2029C"}
        w.vault["notes"]["children"].append(note)
        w.tabs.setCurrentWidget(w.notes)
        w.notes.after_move(note["id"])
        editor = w.notes.editor
        self.assertTrue(editor.scramble.active)
        editor.grab()
        self.assertEqual(editor.vault_text(), note["content"])
        self.assertEqual(w.indicator.text(), "Saving…")
        w.save()
        self.await_worker()
        self.assertEqual(engine.load_vault(self.path, b"master")["notes"]["children"][0], note)

        w.notes.tree.setCurrentItem(w.notes.tree.topLevelItem(0))
        w.notes.tree.setCurrentItem(w.notes.tree.items[note["id"]])
        self.assertTrue(editor.scramble.active)
        editor.moveCursor(QTextCursor.MoveOperation.End)
        QTest.keyClicks(editor, "!")
        self.assertFalse(editor.scramble.active)
        self.assertTrue(editor.vault_text().endswith("C!"))
        editor.start_reveal()
        self.assertTrue(editor.scramble.active)
        self.win.auto_lock()
        self.assertFalse(editor.scramble.active)
        self.assertFalse(editor.scramble.pending)
        self.assertIsNone(editor.scramble.reveal_text)

    def inspect_modal_reveal(self, action, dialog_type, field_type):
        observations = []
        poll = QTimer()
        fallback = QTimer()

        def inspect():
            dialog = self.app.activeModalWidget()
            if not isinstance(dialog, dialog_type):
                return
            field = next((widget for widget in dialog.findChildren(field_type)
                          if hasattr(widget, "scramble") and widget.scramble.active), None)
            if field is None:
                return
            poll.stop()
            try:
                observations.append(field.text())
                if isinstance(field, QLineEdit):
                    QTest.keyClicks(field, "X")
                    observations.append(field.scramble.active)
            finally:
                dialog.reject()

        def reject():
            poll.stop()
            for dialog in self.win.findChildren(QDialog):
                if dialog.isVisible():
                    dialog.reject()

        poll.timeout.connect(inspect)
        fallback.timeout.connect(reject)
        poll.start(EVENT_POLL_MS)
        fallback.start(MODAL_TIMEOUT_MS)
        try:
            with patch("pc.ui.reveal.REVEAL_MS", MODAL_TIMEOUT_MS + REVEAL_MS):
                action()
        finally:
            poll.stop()
            fallback.stop()
        self.assertTrue(observations, "Dialog never showed an active reveal")
        return observations

    def test_native_rename_and_delete_dialogs_reveal_their_prefilled_values(self):
        explorer = self.w.explorer
        explorer.tree.setCurrentItem(explorer.tree.items[self.group["id"]])
        rename = self.inspect_modal_reveal(explorer.rename, QInputDialog, QLineEdit)
        delete = self.inspect_modal_reveal(explorer.delete, QMessageBox, QLabel)
        self.assertEqual(rename, [self.group["name"], False])
        self.assertEqual(delete, ["Accounts / Gaming"])
        self.assertIn(self.group["id"], explorer.tree.items)

    def test_reshowing_rename_dialog_reuses_line_filter(self):
        explorer = self.w.explorer
        dialog = QInputDialog(explorer)
        dialog.setWindowTitle("Rename folder")
        dialog.setTextValue(self.group["name"])
        reveal = RenameReveal(explorer, dialog.windowTitle())
        dialog.installEventFilter(reveal)
        try:
            dialog.show()
            self.app.processEvents()
            field = dialog.findChild(QLineEdit)
            first = field.scramble
            dialog.hide()
            dialog.show()
            self.app.processEvents()
            self.assertIs(field.scramble, first)
            self.assertEqual(field.findChildren(LineReveal), [first])
        finally:
            dialog.reject()

    def test_unloaded_key_source_with_profiles_resolves_empty(self):
        profiles = [dict(id=engine.new_id(), name="Default", key="value")]
        source = Key2Source(profiles, self.win.copy_password)
        self.assertEqual(source.resolved(), "")
        source.load(None)
        self.assertEqual(source.resolved(), profiles[0]["key"])
        source.reset()
        self.assertEqual(source.resolved(), "")

    def test_color_editor_displays_unicode_keys(self):
        vault = engine.empty_vault()
        colors = {"azúl色": CUSTOM_ACCENT}
        vault["settings"]["custom_colors"] = colors
        settings = SettingsView(vault, self.win.copy_password, self.w.change_master_key)
        self.assertIn("azúl色", settings.studio.colors.toPlainText())
        self.assertEqual(settings.studio.validate_colors(), colors)

    def test_failed_write_after_close_and_idle_lock_keeps_gate_open(self):
        error = "Failed to replace file."
        with patch.object(engine, "save_vault", side_effect=engine.VaultError(error)):
            self.w.mark_dirty()
            self.win.close()
            self.assertTrue(self.win.close_pending)
            self.win.auto_lock()
            self.assertIsNone(self.win.workspace)
            self.assertFalse(any(self.win.appkey))
            self.await_worker()
        self.assertFalse(self.win.close_pending)
        self.assertTrue(self.win.isVisible() and self.win.gate.isEnabled())
        self.assertEqual(self.win.gate.banner.badge.property("severity"), "error")
        self.assertIn(error, self.win.gate.banner.message.text())

    def test_minimized_gate_reports_clipboard_expiry(self):
        self.win.lock()
        banner = self.win.gate.banner
        with patch("pc.ui.window.windows_clipboard", return_value=CLIPBOARD_SEQUENCE):
            self.win.copy_password("sample")
            self.win.showMinimized()
            with patch.object(banner.clip, "isVisible", return_value=False):
                self.win.clipboard_timeout_ms = 0
                self.win.tick_clipboard()
            self.assertEqual(banner.message.text(), "Clipboard cleared.")
            self.assertFalse(self.win.clipboard_timer.isActive())

    def test_detail_hides_password_and_only_scrolls_on_expansion(self):
        w = self.w
        detail = w.detail
        w.load_form(self.entry)
        detail.password.toggle()
        w.tabs.setCurrentWidget(w.notes)
        self.assertFalse(detail.password.entry.text())
        self.assertEqual(detail.password.entry.echoMode(), QLineEdit.EchoMode.Password)
        w.tabs.setCurrentWidget(w.accounts)
        self.assertEqual(detail.password.entry.text(), self.entry["password"])
        self.assertEqual(detail.password.reveal.text(), "Show")
        with patch.object(detail.scroll, "ensureWidgetVisible") as scroll:
            detail.recipe.toggle.click()
            self.await_fade(detail.recipe.body)
            scroll.assert_called_once_with(detail.recipe)
            bar = detail.scroll.verticalScrollBar()
            bar.setValue(bar.minimum())
            bar.rangeChanged.emit(bar.minimum(), bar.maximum() + 1)
            self.win.resize(self.win.minimumSize())
            self.app.processEvents()
            self.assertEqual(bar.value(), bar.minimum())
            scroll.assert_called_once()

    def test_stale_workspace_save_keeps_external_revision_and_local_edits(self):
        external = engine.empty_vault()
        external["identifiers"] = ["external"]
        engine.save_vault(self.path, bytearray(b"external key"), external)
        self.w.mark_dirty()
        self.await_worker()
        self.assertTrue(self.w.dirty)
        self.assertEqual(self.w.indicator.text(), "Unsaved")
        self.assertIn("changed on disk", self.w.banner.message.text())
        self.assertEqual(engine.load_vault(self.path, b"external key"), external)

    def test_discrete_account_folder_preset_and_profile_saves(self):
        w = self.w
        tree = w.explorer.tree
        tree.setCurrentItem(tree.items[self.entry["id"]])
        w.edit_entry()
        w.editor.extra.note.setPlainText("new account note")
        self.assertIsNone(self.win.thread)
        w.editor.save_entry()
        self.assertEqual(self.saved_vault(), w.vault)
        with patch("pc.ui.accounts_tree.QInputDialog.getText", return_value=("New", True)):
            w.explorer.create_folder()
        self.assertEqual(self.saved_vault(), w.vault)
        target = w.explorer.current()
        with patch("pc.ui.accounts_tree.rename_text", return_value=("Renamed", True)):
            w.explorer.rename()
        self.assertEqual(target["name"], "Renamed")
        self.assertEqual(self.saved_vault(), w.vault)
        self.assertTrue(tree.move_item(tree.items[self.entry["id"]], tree.items[target["id"]]))
        self.assertEqual(self.saved_vault(), w.vault)
        with patch("pc.ui.accounts_tree.confirm", return_value=True):
            w.delete_entry()
            self.assertEqual(self.saved_vault(), w.vault)
            tree.setCurrentItem(tree.items[target["id"]])
            w.explorer.delete()
        self.assertEqual(self.saved_vault()["accounts"]["children"], [self.group])
        panel = w.editor.generator
        with patch("pc.ui.generator_panel.QInputDialog.getText", return_value=("Personal", True)):
            panel.save_preset()
        self.assertEqual(self.saved_vault()["presets"][0]["name"], "Personal")
        panel.preset.setCurrentIndex(panel.preset.findText("Personal"))
        with patch("pc.ui.generator_panel.confirm", return_value=True):
            panel.delete_preset()
        self.assertEqual(self.saved_vault()["presets"], [])
        profile = self.save_profile("Work", "first")
        self.assertEqual(self.saved_vault()["key2_profiles"], [profile])
        self.save_profile("Home", "second", edit=True)
        self.assertEqual(self.saved_vault()["key2_profiles"], [profile])
        with patch("pc.ui.key2_profiles.confirm", return_value=True):
            w.settings.profiles.delete.click()
        self.assertFalse(self.saved_vault()["key2_profiles"])

    def test_overlapping_edits_coalesce_and_advance_revision(self):
        w = self.w
        started, release = Event(), Event()
        revisions = []
        save_vault = engine.save_vault

        def hold_first(*args, **kwargs):
            if not started.is_set():
                started.set()
                if not release.wait(WORKER_TIMEOUT_SECONDS):
                    raise AssertionError("Timed out waiting for edits")
            revision = save_vault(*args, **kwargs)
            revisions.append(revision)
            return revision

        with patch.object(engine, "save_vault", side_effect=hold_first) as save:
            try:
                w.settings.idle_lock.setValue(w.settings.idle_lock.maximum())
                self.assertTrue(started.wait(WORKER_TIMEOUT_SECONDS))
                self.assertTrue(w.isEnabled())
                self.assertEqual(w.indicator.text(), "Saving…")
                self.save_profile("Work", "first")
                self.save_profile("Home", "latest", edit=True)
                w.settings.clipboard_clear.setValue(w.settings.clipboard_clear.minimum())
                self.assertEqual(save.call_count, 1)
            finally:
                release.set()
            self.assertEqual(self.saved_vault(), w.vault)
            self.assertEqual(save.call_count, 2)
            self.assertEqual(save.call_args.kwargs["expected_revision"], revisions[0])
            for call in save.call_args_list:
                self.assertFalse(any(call.args[1]))
                self.assertFalse(call.args[2])
        self.assertEqual(w.indicator.text(), "Saved")
        self.assertFalse(w.dirty)

    def test_failed_autosave_stops_until_manual_retry(self):
        w = self.w
        editor = self.create_note()
        error = "Could not write vault."
        with patch.object(engine, "save_vault", side_effect=engine.VaultError(error)) as save:
            w.settings.idle_lock.setValue(w.settings.idle_lock.minimum())
            editor.setPlainText("after snapshot")
            self.await_worker()
            self.assertFalse(w.saves.debounce.isActive())
            self.assertEqual(w.banner.message.text(), error)
            self.assertEqual(w.banner.badge.property("severity"), "error")
            self.assertEqual(w.indicator.text(), "Unsaved")
            self.assertTrue(w.dirty)
            w.tabs.setCurrentWidget(w.accounts)
            self.assertEqual(save.call_count, 1)
        w.overflow.menu().actions()[0].trigger()
        self.assertEqual(self.saved_vault(), w.vault)
        self.assertEqual(w.indicator.text(), "Saved")

    def test_disabling_autosave_during_write_keeps_later_changes_manual(self):
        w = self.w
        with patch.object(engine, "save_vault", wraps=engine.save_vault) as save:
            w.settings.idle_lock.setValue(w.settings.idle_lock.maximum())
            w.settings.clipboard_clear.setValue(w.settings.clipboard_clear.minimum())
            w.settings.auto_save.click()
            saved = self.saved_vault()["settings"]
            save.assert_called_once()
        self.assertTrue(saved["auto_save"])
        self.assertEqual(saved["idle_lock_minutes"], w.settings.idle_lock.maximum())
        self.assertNotEqual(saved["clipboard_clear_seconds"], w.settings.clipboard_clear.value())
        self.assertTrue(w.dirty)
        self.assertEqual(w.indicator.text(), "Unsaved")
        w.save_button.click()
        self.assertEqual(self.saved_vault(), w.vault)

    def test_notepad_debounce_and_note_and_tab_flushes(self):
        w = self.w
        editor = self.create_note()
        tree = w.notes.tree
        note = tree.currentItem()
        with patch.object(engine, "save_vault", wraps=engine.save_vault) as save:
            QTest.keyClicks(editor, "first")
            self.assertTrue(w.saves.debounce.isActive())
            self.assertEqual(w.saves.debounce.interval(), NOTEPAD_DEBOUNCE_MS)
            QTest.qWait(NOTEPAD_DEBOUNCE_MS - DEBOUNCE_MARGIN_MS)
            QTest.keyClicks(editor, " second")
            QTest.qWait(DEBOUNCE_MARGIN_MS)
            save.assert_not_called()
            QTest.qWait(NOTEPAD_DEBOUNCE_MS)
            self.assertEqual(self.saved_vault()["notes"]["children"][0]["content"], "first second")
            save.assert_called_once()
            editor.setPlainText("switch note")
            tree.setCurrentItem(tree.topLevelItem(0))
            self.assertFalse(w.saves.debounce.isActive())
            self.assertEqual(self.saved_vault()["notes"]["children"][0]["content"], "switch note")
            tree.setCurrentItem(note)
            editor.setPlainText("switch tab")
            w.tabs.setCurrentWidget(w.settings)
            self.assertFalse(w.saves.debounce.isActive())
            self.assertEqual(self.saved_vault()["notes"]["children"][0]["content"], "switch tab")
            self.assertEqual(save.call_count, 3)

    def test_lock_flushes_notepad_before_disposal(self):
        editor = self.create_note()
        editor.setPlainText("lock")
        self.win.lock()
        self.assertEqual(self.saved_vault()["notes"]["children"][0]["content"], "lock")
        self.assertIsNone(self.win.workspace)
        self.assertFalse(any(self.win.appkey))

    def test_close_failure_keeps_edits_and_close_retries_after_manual_save(self):
        editor = self.create_note()
        editor.setPlainText("recover")
        with patch.object(engine, "save_vault", side_effect=engine.VaultError("Save failed.")):
            self.win.close()
            self.await_worker()
        self.assertTrue(self.win.isVisible())
        self.assertTrue(self.w.isEnabled())
        self.assertTrue(self.w.dirty)
        self.assertEqual(editor.vault_text(), "recover")
        self.w.save()
        self.await_worker()
        editor.setPlainText("close")
        self.win.close()
        self.assertEqual(self.saved_vault()["notes"]["children"][0]["content"], "close")
        self.assertFalse(self.win.isVisible())
        self.assertFalse(any(self.win.appkey))
        self.assertIsNone(self.win.workspace)

    def test_idle_lock_flushes_latest_note_while_save_is_running(self):
        editor = self.create_note()

        def start():
            self.w.settings.idle_lock.setValue(self.w.settings.idle_lock.minimum())
            editor.setPlainText("latest before timeout")
            self.assertTrue(self.w.saves.debounce.isActive())

        self.lock_during_write(start, entered_commit=False)
        self.assertEqual(self.saved_vault()["notes"]["children"][0]["content"], "latest before timeout")
        self.assertFalse(any(self.win.appkey))
        self.assertFalse(self.w.vault)
        self.assertTrue(self.win.gate.isEnabled())
        self.assertIn("Vault saved.", self.win.gate.banner.message.text())

    def test_idle_lock_wipes_queued_snapshot_if_first_write_fails(self):
        editor = self.create_note()
        error = "Could not replace vault."
        with patch.object(engine, "save_vault", side_effect=engine.VaultError(error)) as save:
            self.w.settings.idle_lock.setValue(self.w.settings.idle_lock.minimum())
            editor.setPlainText("queued note")
            self.win.auto_lock()
            queued = self.win.final_write
            self.assertIsNotNone(queued)
            self.assertIsNone(self.win.workspace)
            self.assertFalse(any(self.win.appkey))
            self.await_worker()
            save.assert_called_once()
        self.assertFalse(queued.snapshot)
        self.assertFalse(any(queued.key))
        self.assertIsNone(self.win.final_write)
        self.assertIn(error, self.win.gate.banner.message.text())
        self.assertTrue(self.win.gate.isEnabled())

    def test_idle_lock_drops_pending_editor_result(self):
        w = self.w
        editor = w.editor
        w.new_entry()
        editor.label.setText("private label")
        editor.keys.session.entry.setText("private key")
        self.click_editor_button("Generate && Save")
        self.assertIs(self.win.work_screen, w)
        self.win.auto_lock()
        self.assertIsNone(self.win.workspace)
        self.assertIsNone(self.win.work_done)
        self.assertEqual(editor.keys.session.entry.text(), "")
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
                f"Are you absolutely sure?\nThis will permanently overwrite all existing contents of:\n{os.path.realpath(self.path)}",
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
        self.assertEqual(banner.animation.state(), QAbstractAnimation.State.Stopped)
        self.assertEqual(banner.progress.value(), banner.progress.minimum())
        QTest.qWait(TOKENS["expiry_hold_ms"] + DEBOUNCE_MARGIN_MS)
        self.await_fade(banner)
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
        self.await_fade(self.win.gate.banner)
        self.assertFalse(self.win.gate.banner.isVisible())
        QTest.qWait(TOKENS["fade_ms"] + 100)
        self.assertIsNone(self.win.gate.graphicsEffect())

    def test_theme_selector_and_neutral_gate(self):
        w = self.w
        selector = w.settings.studio.theme
        self.assertEqual(tuple(PRESETS), engine.BUILTIN_THEMES)
        for theme, colors in PRESETS.items():
            with self.subTest(theme=theme):
                self.assertEqual(tuple(colors), COLOR_TOKENS)
                selector.setCurrentIndex(selector.findData(theme))
                self.assertEqual(selector.currentText(), THEME_NAMES[theme])
                self.assertFalse(selector.itemIcon(selector.currentIndex()).isNull())
                self.assertEqual(w.settings.studio.colors.toPlainText(), json.dumps(colors, indent=JSON_INDENT))
                self.assertEqual(w.vault["settings"]["theme"], theme)
                self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name(), colors["background"])
                self.assertEqual(self.app.palette().color(QPalette.ColorRole.Highlight).name(), colors["accent"])
        self.win.lock()
        self.await_worker()
        self.assertIsNone(self.win.workspace)
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name(), PRESETS[DEFAULT_THEME]["background"])
        self.assertEqual(engine.load_vault(self.path, b"master")["settings"]["theme"], engine.vault_fields.THEME_WARM_PAPER)

    def test_unlock_unknown_theme_and_custom_colors_preserves_extensions(self):
        self.win.reset()
        vault = engine.empty_vault()
        fields = engine.vault_fields
        overrides = dict(accent=CUSTOM_ACCENT, text="#fff", border="red", future="url(file)")
        settings = vault["settings"]
        settings.update(theme="future-theme", custom_colors=overrides, future={"keep": [True, None]},
                        idle_lock_minutes=fields.IDLE_LOCK_MINUTES_RANGE[0],
                        clipboard_clear_seconds=fields.CLIPBOARD_CLEAR_SECONDS_RANGE[1])
        engine.save_vault(self.path, b"master", vault)
        original = self.path.read_bytes()
        gate = self.win.gate
        gate.set_path(str(self.path), creating=False)
        gate.key.entry.setText("master")
        gate.submit()
        self.await_worker()
        w = self.win.workspace
        self.assertEqual(w.settings.studio.theme.currentText(), "Custom")
        self.assertEqual(w.vault["settings"], settings)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(resolve_colors("future-theme", overrides), PRESETS[DEFAULT_THEME] | dict(accent=CUSTOM_ACCENT))
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Highlight).name(), CUSTOM_ACCENT.lower())
        self.assertNotIn("url(file)", self.win.styleSheet())
        self.assertEqual(self.win.idle_timer.interval(), settings["idle_lock_minutes"] * MILLISECONDS_PER_MINUTE)
        self.assertEqual(self.win.clipboard_timeout_ms, settings["clipboard_clear_seconds"] * MILLISECONDS_PER_SECOND)
        w.settings.idle_lock.setValue(w.settings.idle_lock.maximum())
        settings["idle_lock_minutes"] = w.settings.idle_lock.maximum()
        self.assertEqual(self.saved_vault()["settings"], settings)
        self.win.lock()
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Highlight).name(), PRESETS[DEFAULT_THEME]["accent"])
        self.assertEqual(self.win.idle_timer.interval(), IDLE_LOCK_MS)
        self.assertFalse(self.win.idle_timer.isActive())
        self.assertEqual(self.win.clipboard_timeout_ms, CLIPBOARD_TIMEOUT_MS)
        self.assertEqual(list(Path(self.directory.name).iterdir()), [self.path])

    def test_color_json_validation_apply_and_reset(self):
        w = self.w
        view = w.settings.studio
        w.tabs.setCurrentWidget(w.settings)
        for invalid in ('{', '[]', 'null', '{"text":4}', '{"x":"one","x":"two"}', r'{"x":"\ud800"}'):
            with self.subTest(value=invalid):
                view.colors.setPlainText(invalid)
                self.assertFalse(view.save_theme.isEnabled())
                self.assertTrue(view.colors.property("invalid"))
                self.assertTrue(view.feedback.text())
                self.assertFalse(view.debounce.isActive())
                self.assertEqual(w.vault["settings"]["custom_colors"], {})
                self.assertFalse(w.dirty)
        overrides = dict(background=CUSTOM_BACKGROUND, text="bad", future=CUSTOM_ACCENT)
        view.colors.setPlainText(json.dumps(overrides))
        self.assertTrue(view.debounce.isActive())
        self.assertIn("ignored", view.feedback.text())
        self.assertIsNone(self.win.thread)
        QTest.qWait(TOKENS["color_debounce_ms"] + DEBOUNCE_MARGIN_MS)
        self.assertEqual(view.theme.currentText(), "Custom")
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name(), CUSTOM_BACKGROUND)
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Text).name(), PRESETS[DEFAULT_THEME]["text"])
        self.assertEqual(self.saved_vault()["settings"]["custom_colors"], overrides)
        view.colors.setPlainText("{")
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name(), CUSTOM_BACKGROUND)
        self.assertEqual(view.colors.toPlainText(), "{")
        view.reset.click()
        self.assertEqual(json.loads(view.colors.toPlainText()), PRESETS[DEFAULT_THEME])
        self.assertEqual(self.saved_vault()["settings"]["custom_colors"], {})
        view.colors.setPlainText(json.dumps(overrides))
        view.theme.setCurrentIndex(view.theme.findData(engine.vault_fields.THEME_MIDNIGHT_SLATE))
        self.assertFalse(view.debounce.isActive())
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name(),
                         PRESETS[view.theme.currentData()]["background"])
        self.assertEqual(self.saved_vault()["settings"]["custom_colors"], {})

    def test_live_studio_saves_updates_renames_copies_and_deletes(self):
        w = self.w
        w.tabs.setCurrentWidget(w.settings)
        w.settings.auto_save.click()
        view = w.settings.studio
        settings = w.vault["settings"]
        base = PRESETS[DEFAULT_THEME]
        changed = base | dict(accent=CUSTOM_ACCENT)
        view.colors.setPlainText(json.dumps(changed, indent=JSON_INDENT))
        QTest.qWait(TOKENS["color_debounce_ms"] + DEBOUNCE_MARGIN_MS)
        self.assertEqual(settings["custom_colors"], dict(accent=CUSTOM_ACCENT))
        self.assertEqual(view.theme.currentText(), "Custom")
        def mock_copy(text, *, source=None):
            self.win.set_clipboard_source(source)
            return True

        with patch.object(view, "copy", side_effect=mock_copy) as copy:
            view.copy_json.click()
            copy.assert_called_once_with(view.colors.toPlainText(), source=THEME_JSON_SOURCE)
            self.assertEqual(view.copy_json.text(), COPIED)
        for name in ("Custom 1", "Custom 2"):
            with patch.object(QInputDialog, "getText", return_value=(name, True)) as prompt:
                view.save_theme.click()
                self.assertEqual(prompt.call_args.kwargs["text"], name)
            self.assertEqual(view.save_theme.text(), "Saved")
            self.assertEqual(view.theme.currentText(), name)
            self.assertEqual(view.active["colors"], changed)
            self.assertEqual(settings["custom_colors"], {})
            self.assertFalse(view.update_theme.isEnabled())
        view.active["extension"] = "keep"
        view.colors.setPlainText(json.dumps(base))
        QTest.qWait(TOKENS["color_debounce_ms"] + DEBOUNCE_MARGIN_MS)
        self.assertTrue(view.update_theme.isEnabled())
        view.update_theme.click()
        self.assertEqual(view.update_theme.text(), "Saved")
        self.assertEqual(view.active["colors"], base)
        self.assertEqual(view.active["extension"], "keep")
        with patch.object(QInputDialog, "getText", return_value=("My Theme", True)) as prompt:
            view.rename.click()
            self.assertEqual(prompt.call_args.kwargs["text"], "Custom 2")
        self.assertEqual(view.theme.currentText(), "My Theme")
        view.theme.setCurrentIndex(view.theme.findText("Custom 1"))
        self.assertEqual(json.loads(view.colors.toPlainText()), changed)
        with patch("pc.ui.theme_studio.confirm", side_effect=[False, True]):
            view.delete.click()
            self.assertEqual(view.theme.currentText(), "Custom 1")
            view.delete.click()
        self.assertEqual(settings["theme"], DEFAULT_THEME)
        self.assertEqual([item["name"] for item in view.themes], ["My Theme"])
        w.save()
        self.assertEqual(self.saved_vault()["settings"], settings)

    def test_picker_previews_without_writing_and_idle_lock_cancels_pending_edits(self):
        w = self.w
        w.tabs.setCurrentWidget(w.settings)
        view = w.settings.studio
        w.settings.auto_save.click()
        chip = view.swatches["accent"]

        def preview(dialog):
            dialog.setCurrentColor(QColor(CUSTOM_ACCENT))
            self.assertEqual(self.app.palette().color(QPalette.ColorRole.Highlight).name(), CUSTOM_ACCENT.lower())
            self.assertEqual(view.settings["custom_colors"], {})
            return result

        with patch.object(QColorDialog, "exec", preview):
            result = QDialog.DialogCode.Rejected
            chip.click()
            self.assertEqual(self.app.palette().color(QPalette.ColorRole.Highlight).name(), PRESETS[DEFAULT_THEME]["accent"])
            result = QDialog.DialogCode.Accepted
            chip.click()
        self.assertEqual(view.settings["custom_colors"], dict(accent=CUSTOM_ACCENT.lower()))
        self.assertEqual(json.loads(view.colors.toPlainText())["accent"], CUSTOM_ACCENT.lower())
        view.colors.setPlainText("{}")
        self.assertTrue(view.debounce.isActive())
        self.win.auto_lock()
        self.assertFalse(view.debounce.isActive())
        self.assert_no_motion()

    def test_picker_dialog_protection_and_instant_idle_dismissal(self):
        self.w.tabs.setCurrentWidget(self.w.settings)
        studio = self.w.settings.studio
        observed = []

        def expire():
            dialog = self.app.activeModalWidget()
            if isinstance(dialog, QColorDialog):
                observed.append(dialog)
                dialog.setCurrentColor(QColor(CUSTOM_ACCENT))
            self.win.auto_lock()

        with patch("pc.ui.window.set_screenshot_protection") as protect:
            QTimer.singleShot(0, expire)
            studio.swatches["accent"].click()
            self.assertTrue(observed)
            protect.assert_any_call(observed[0], True)
        self.assertIsNone(self.win.workspace)
        self.assertFalse(observed[0].isVisible())
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Highlight).name(), PRESETS[DEFAULT_THEME]["accent"])
        self.assert_no_motion()

    def test_picker_idle_lock_preserves_gate_theme_over_vault_theme(self):
        fields = engine.vault_fields
        self.win.set_gate_theme(fields.THEME_CLEAN_LIGHT)
        self.w.tabs.setCurrentWidget(self.w.settings)
        self.w.settings.auto_save.click()
        studio = self.w.settings.studio
        studio.theme.setCurrentIndex(studio.theme.findData(fields.THEME_WARM_PAPER))
        self.assertEqual(
            self.app.palette().color(QPalette.ColorRole.Window).name(),
            PRESETS[fields.THEME_WARM_PAPER]["background"],
        )
        observed = []

        def expire():
            dialog = self.app.activeModalWidget()
            if isinstance(dialog, QColorDialog):
                observed.append(dialog)
                dialog.setCurrentColor(QColor(CUSTOM_ACCENT))
            self.win.auto_lock()

        QTimer.singleShot(0, expire)
        studio.swatches["accent"].click()
        self.assertTrue(observed)
        self.assertIsNone(self.win.workspace)
        self.assertIsNone(studio.settings)
        self.assertEqual(
            self.app.palette().color(QPalette.ColorRole.Window).name(),
            PRESETS[fields.THEME_CLEAN_LIGHT]["background"],
        )
        self.assertEqual(
            self.app.palette().color(QPalette.ColorRole.Highlight).name(),
            PRESETS[fields.THEME_CLEAN_LIGHT]["accent"],
        )
        self.assert_no_motion()

    def test_search_clear_appears_and_restores_focus_in_both_explorers(self):
        for explorer in (self.w.explorer, self.w.notes):
            if explorer is self.w.notes:
                self.w.tabs.setCurrentWidget(explorer)
            field = explorer.search
            button = field.clear_button
            field.setText("missing")
            self.assertTrue(button.fade.running)
            button.fade.settle()
            self.assertTrue(button.isVisible())
            button.click()
            self.assertEqual(field.text(), "")
            self.assertTrue(field.hasFocus())
            button.fade.settle()
            self.assertTrue(button.isHidden())

    def test_gate_toggle_morph_interrupts_and_lock_snaps(self):
        self.win.lock()
        toggle = self.win.gate.theme_toggle
        self.assertEqual(toggle.accessibleName(), "Switch to Light Mode")
        toggle.click()
        self.assertEqual(load_gate_theme(), engine.vault_fields.THEME_CLEAN_LIGHT)
        self.assertEqual(toggle.accessibleName(), "Switch to Dark Mode")
        self.assertTrue(self.win.morph.fade.running)
        toggle.morph.setCurrentTime(TOKENS["theme_ms"] // 2)
        start = toggle.fraction
        self.assertTrue(0 < start < 1)
        toggle.click()
        self.assertEqual(toggle.fraction, start)
        self.assertEqual(load_gate_theme(), DEFAULT_THEME)
        self.win.open_vault(str(self.path), engine.empty_vault())
        self.assertTrue(self.win.morph.image.isNull())
        self.win.auto_lock()
        self.assertEqual(toggle.fraction, 0.0)
        self.assert_no_motion()

    def test_live_session_limits_and_shorter_clipboard_expiry(self):
        view = self.w.settings
        fields = engine.vault_fields
        idle, clip = view.idle_lock, view.clipboard_clear
        self.assertEqual((idle.minimum(), idle.maximum()), fields.IDLE_LOCK_MINUTES_RANGE)
        self.assertEqual((clip.minimum(), clip.maximum()), fields.CLIPBOARD_CLEAR_SECONDS_RANGE)
        idle.setValue(idle.minimum())
        self.assertEqual(self.win.idle_timer.interval(), idle.minimum() * MILLISECONDS_PER_MINUTE)
        self.assertTrue(self.win.idle_timer.isActive())
        with patch("pc.ui.window.windows_clipboard", return_value=CLIPBOARD_SEQUENCE) as clipboard:
            clip.setValue(clip.maximum())
            self.win.copy_password("private")
            banner = self.w.banner
            self.assertEqual(banner.seconds.text(), f"{clip.maximum()}s")
            self.assertEqual(banner.progress.maximum(), clip.maximum() * MILLISECONDS_PER_SECOND)
            self.assertEqual(banner.animation.duration(), banner.progress.maximum())
            with patch.object(self.win, "clipboard_elapsed") as elapsed:
                elapsed.elapsed.return_value = clip.minimum() * MILLISECONDS_PER_SECOND
                clip.setValue(clip.minimum())
            self.assertFalse(self.win.clipboard_timer.isActive())
            self.assertEqual(banner.seconds.text(), "0s")
            if os.name == "nt":
                clipboard.assert_called_with(int(self.win.winId()), expected_sequence=CLIPBOARD_SEQUENCE)
        self.await_worker()
        self.win.auto_lock()
        self.assertIn("1 minute of inactivity", self.win.gate.banner.message.text())

    def test_toolbar_manual_mode_shortcut_and_reenable(self):
        w = self.w
        self.assertEqual([w.tabs.tabText(i) for i in range(w.tabs.count())], ["Accounts", "Notepad", "Settings"])
        self.assertTrue(w.save_button.isHidden())
        self.assertEqual(w.indicator.text(), "Saved")
        self.assertEqual(w.overflow.text(), "⋯")
        actions = w.overflow.menu().actions()
        self.assertEqual([item.text() for item in actions], ["Save Vault", "Change Master Key"])
        actions[0].trigger()
        self.assertEqual(w.indicator.text(), "Saving…")
        self.assertTrue(self.saved_vault()["settings"]["auto_save"])
        w.settings.auto_save.click()
        self.assertTrue(w.save_button.isVisible())
        self.assertEqual(w.indicator.text(), "Unsaved")
        editor = self.create_note()
        editor.setPlainText("manual")
        w.tabs.setCurrentWidget(w.settings)
        self.assertFalse(w.saves.debounce.isActive())
        self.assertIsNone(self.win.thread)
        self.assertEqual(self.saved_vault()["notes"]["children"], [])
        with patch("pc.ui.workspace.confirm", return_value=False) as confirm:
            self.win.lock()
            confirm.assert_called_once()
        self.assertIs(self.win.workspace, w)
        w.save_button.click()
        self.assertFalse(self.saved_vault()["settings"]["auto_save"])
        w.settings.idle_lock.setValue(w.settings.idle_lock.maximum())
        QTest.keyClick(w.settings.studio.colors, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.saved_vault()["settings"], w.vault["settings"])
        editor.setPlainText("keep this")
        self.assertIsNone(self.win.thread)
        w.settings.auto_save.click()
        self.assertTrue(w.save_button.isHidden())
        self.assertEqual(self.saved_vault(), w.vault)
        self.assertEqual(w.indicator.text(), "Saved")
        w.new_entry()
        w.editor.label.setText("never committed")
        self.assertEqual(w.indicator.text(), "Entry draft")
        QTest.keyClick(w.editor.label, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        self.assertIsNotNone(self.win.thread)
        self.assertEqual(self.saved_vault(), w.vault)
        with patch("pc.ui.workspace.confirm", return_value=False) as confirm:
            self.win.close()
            confirm.assert_called_once()
        self.assertIs(self.win.workspace, w)

    def test_explorer_and_editor_alignment_survives_switches_and_resize(self):
        w = self.w
        for size in (self.win.size(), self.win.minimumSize()):
            self.win.resize(size)
            self.app.processEvents()
            search = w.explorer.search
            origin = search.mapTo(self.win, QPoint())
            width = search.width()
            w.tabs.setCurrentWidget(w.notes)
            self.app.processEvents()
            self.assertEqual(w.notes.search.mapTo(self.win, QPoint()), origin)
            self.assertEqual(w.notes.search.width(), width)
            w.tabs.setCurrentWidget(w.accounts)
        w.new_entry()
        self.app.processEvents()
        editor = w.editor
        for field in (editor.identifier, editor.generator.mode, editor.keys.selector,
                      editor.keys.session.entry, editor.generator.preset, editor.password.entry):
            self.assertEqual(field.mapTo(editor, QPoint()).x(), editor.label.mapTo(editor, QPoint()).x())

    def test_interrupt_slide_disclosure_and_gauge_then_idle_lock(self):
        w = self.w
        bar = w.tabs.tabBar()
        w.tabs.setCurrentWidget(w.notes)
        self.assertGreater(remaining_page_fade(w.notes.editor), 0)
        self.assertGreater(w.notes.graphicsEffect().offset.x(), 0)
        bar.slide.setCurrentTime(bar.slide.duration() // 2)
        midway = bar.pill
        w.tabs.setCurrentWidget(w.accounts)
        self.assertEqual(bar.pill, midway)
        self.assertLess(w.accounts.graphicsEffect().offset.x(), 0)
        self.win.resize(self.win.minimumSize())
        self.app.processEvents()
        bar.slide.settle()
        self.assertEqual(bar.pill, bar.target())
        w.new_entry()
        generator = w.editor.generator
        section = generator.advanced
        section.toggle.click()
        section.slide.setCurrentTime(section.slide.duration() // 2)
        self.assertTrue(0 < section.fraction < 1)
        self.assertLess(section.body.maximumHeight(), QWIDGETSIZE_MAX)
        angle = section.toggle.angle
        section.toggle.click()
        self.assertEqual(section.toggle.angle, angle)
        section.toggle.click()
        section.slide.settle()
        self.assertTrue(section.body.isVisible())
        self.assertIsNone(section.body.graphicsEffect())
        self.assertEqual(section.body.maximumHeight(), QWIDGETSIZE_MAX)
        self.set_mode("pin")
        self.assertEqual(generator.gauge.token, "danger")
        self.assertTrue(generator.gauge.fill.running)
        self.set_mode("password")
        section.toggle.click()
        self.win.auto_lock()
        self.assertFalse(any(self.win.appkey))
        self.assertEqual(section.body.maximumHeight(), QWIDGETSIZE_MAX)
        self.assertFalse(section.body.isVisible())
        self.assert_no_motion()

    def assert_no_motion(self):
        self.assertFalse(any(a.state() != QAbstractAnimation.State.Stopped
                             for a in self.win.findChildren(QAbstractAnimation)))
        self.assertFalse(any(timer.isActive() for timer in self.win.findChildren(MotionTimer)))
        self.assertFalse(any(widget.graphicsEffect() is not None for widget in self.win.findChildren(QWidget)))
        self.assertTrue(self.win.morph.image.isNull())

    def test_copy_feedback_restarts_only_on_success_and_stops_on_close(self):
        w = self.w
        w.settings.confirm_password_copy.setChecked(False)
        item = w.explorer.tree.items[self.entry["id"]]
        w.explorer.tree.setCurrentItem(item)
        quick = w.explorer.tree.itemWidget(item, 1)
        buttons = [quick, *w.detail.findChildren(CopyButton)]
        with patch("pc.ui.window.windows_clipboard", return_value=CLIPBOARD_SEQUENCE):
            for button in buttons:
                width = button.sizeHint().width()
                button.click()
                button.morph.setCurrentTime(button.morph.duration() // 2)
                self.assertTrue(0 < button.fraction < 1)
                button.click()
                self.assertEqual(button.text(), COPIED)
                self.assertEqual(button.sizeHint().width(), width)
                self.assertTrue(button.latched)
                self.assertFalse(button.hold.isActive())
            with patch.object(quick, "action", return_value=False):
                quick.click()
            self.assertEqual(quick.text(), COPY)
            self.assertFalse(quick.latched)
            w.edit_entry()
            button = w.editor.copy_password
            button.click()
            self.assertEqual(button.text(), COPIED)
            self.assertTrue(button.latched)
            self.assertFalse(button.hold.isActive())
            self.assertEqual(w.banner.animation.state(), QAbstractAnimation.State.Running)
            self.await_worker()
            self.win.close()
        self.assertFalse(any(self.win.appkey))
        self.assert_no_motion()

    def test_theme_crossfade_recolors_tree_and_clears_on_lock(self):
        w = self.w
        w.tabs.setCurrentWidget(w.settings)
        w.settings.auto_save.click()
        item = w.explorer.tree.items["root"]
        original = item.icon(0).cacheKey()
        w.settings.studio.theme.setCurrentIndex(w.settings.studio.theme.findData(engine.vault_fields.THEME_MIDNIGHT_SLATE))
        self.assertTrue(self.win.morph.fade.running)
        self.assertNotEqual(item.icon(0).cacheKey(), original)
        w.settings.studio.colors.setPlainText(json.dumps(dict(accent=CUSTOM_ACCENT)))
        QTest.qWait(TOKENS["color_debounce_ms"] + DEBOUNCE_MARGIN_MS)
        self.assertTrue(self.win.morph.fade.running)
        image = item.icon(0).pixmap(w.explorer.tree.iconSize()).toImage()
        colors = {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())}
        self.assertIn(CUSTOM_ACCENT.lower(), colors)
        self.win.auto_lock()
        self.assert_no_motion()

    def test_gate_validation_shake_does_not_delay_reset(self):
        self.win.lock()
        gate = self.win.gate
        gate.submit()
        self.assertTrue(gate.shake.running)
        self.assertTrue(gate.banner.message.text())
        gate.submit()
        self.win.reset()
        self.assert_no_motion()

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
        self.assertFalse(w.editor.findChildren(QTabWidget))
        self.assertIsNone(w.accounts.graphicsEffect())
        self.assertIsNotNone(w.editor.graphicsEffect())
        w.editor.generator.advanced.toggle.click()
        w.editor.generator.mode.setCurrentIndex(w.editor.generator.mode.findData("pin"))
        self.assertIsNone(w.editor.graphicsEffect())
        page = w.editor.generator.stack.currentWidget()
        self.assertIsNotNone(page.graphicsEffect())
        self.await_fade(page)
        self.assertEqual(w.editor.generator.settings()[0], "pin")

    def test_checkbox_indicators_in_all_themes(self):
        self.w.tabs.setCurrentWidget(self.w.settings)
        self.await_fade(self.w.settings)
        check = self.w.settings.auto_save

        def indicator_colors():
            check.slide.setCurrentTime(check.slide.duration())
            rect = check.rect()
            rect.setWidth(TOGGLE_WIDTH)
            image = check.grab(rect).toImage()
            return {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())}

        for theme in engine.BUILTIN_THEMES:
            self.w.settings.studio.theme.setCurrentIndex(self.w.settings.studio.theme.findData(theme))
            colors = control_colors(PRESETS[theme])
            with self.subTest(theme=theme):
                check.setEnabled(True)
                check.setTristate(False)
                check.setChecked(False)
                check.setFocus()
                self.assertTrue({colors["background"], colors["accent"]} <= indicator_colors())
                QTest.keyClick(check, Qt.Key.Key_Space)
                self.assertTrue(check.isChecked())
                self.assertTrue({colors["accent"], colors["accent_text"]} <= indicator_colors())
                check.setCheckState(Qt.CheckState.PartiallyChecked)
                self.assertIn(colors["accent_text"], indicator_colors())
                check.setEnabled(False)
                self.assertTrue({colors["disabled_mark"], colors["text"]} <= indicator_colors())
                check.setChecked(False)
                self.assertIn(colors["surface_alt"], indicator_colors())

    def test_tree_action_menus_and_notepad_folder_picker(self):
        w = self.w
        w.settings.auto_save.click()
        explorer = w.explorer
        tree = explorer.tree
        common = ["Move To...", "Rename", "Delete"]

        def labels(actions):
            return [action.text() for action in actions.menu().actions()]

        self.assertFalse(explorer.actions.isEnabled())
        tree.setCurrentItem(tree.items[self.group["id"]])
        self.assertEqual(labels(explorer.actions), common)
        tree.clearSelection()
        self.assertFalse(explorer.actions.isEnabled())
        item = tree.items[self.entry["id"]]
        with patch.object(explorer.actions.menu(), "exec") as show:
            tree.customContextMenuRequested.emit(tree.visualItemRect(item).center())
            show.assert_called_once()
        self.assertEqual(labels(explorer.actions), ["Copy Password", "Copy Username", "Edit", *common])
        with patch("pc.ui.workspace.confirm", return_value=True) as prompt, \
                patch.object(self.win, "copy_password") as copy:
            expected_calls = [
                (self.entry["password"], account_password_source(self.entry["id"])),
                (self.entry["identifier"], account_username_source(self.entry["id"])),
            ]
            for action, (expected_value, expected_source) in zip(explorer.actions.menu().actions(), expected_calls):
                action.trigger()
                copy.assert_called_with(expected_value, source=expected_source)
            prompt.assert_called_once()
        self.entry.update(identifier="", mode=engine.MANUAL)
        explorer.rebuild(self.entry["id"])
        w.load_form(self.entry)
        self.assertEqual(labels(explorer.actions), ["Copy Password", "Edit", *common])
        explorer.rename()
        self.assertNotIn("generate", w.banner.message.text().casefold())
        self.assertIs(w.panes.currentWidget(), w.editor)

        notes = w.notes
        self.assertFalse(notes.actions.isEnabled())
        self.create_note()
        node = notes.tree.node_for(notes.tree.currentItem())
        self.assertEqual(labels(notes.actions), common)
        with patch.object(notes.actions.menu(), "exec") as show:
            notes.tree.customContextMenuRequested.emit(notes.tree.visualItemRect(notes.tree.currentItem()).center())
            show.assert_called_once()
        with patch.object(notes, "prompt_name", return_value="Archive"):
            notes.create_item("folder")
        destination = notes.tree.node_for(notes.tree.currentItem())
        notes.tree.setCurrentItem(notes.tree.items[node["id"]])

        def choose_archive(dialog):
            dialog.tree.setCurrentItem(dialog.tree.topLevelItem(0).child(0))
            return dialog.DialogCode.Accepted

        with patch.object(FolderPicker, "exec", choose_archive):
            notes.actions.menu().actions()[0].trigger()
        self.assertEqual(destination["children"], [node])
        self.assertIs(notes.tree.currentItem(), notes.tree.items[node["id"]])
        self.assertTrue(notes.tree.currentItem().parent().isExpanded())

    def test_tree_shortcuts_and_tab_sensitive_find(self):
        w = self.w
        w.settings.auto_save.click()
        explorer = w.explorer
        tree = explorer.tree
        control = Qt.KeyboardModifier.ControlModifier
        shift = Qt.KeyboardModifier.ShiftModifier
        tree.setCurrentItem(tree.items[self.entry["id"]])
        tree.setFocus()
        with patch("pc.ui.workspace.confirm", return_value=True) as prompt, \
                patch.object(self.win, "copy_password") as copy:
            for key, modifier in ((Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier),
                                  (Qt.Key.Key_Enter, Qt.KeyboardModifier.KeypadModifier)):
                QTest.keyClick(tree, key, modifier)
                copy.assert_called_once_with(self.entry["password"], source=account_password_source(self.entry["id"]))
                prompt.assert_called_once()
                copy.reset_mock()
                prompt.reset_mock()
            for modifier in (control, control | shift):
                QTest.keyClick(tree, Qt.Key.Key_C, modifier)
            copy.assert_not_called()
            prompt.assert_not_called()
            QTest.keyClick(tree, Qt.Key.Key_F2)
            self.assertTrue(w.editor.label.hasFocus())
            self.assertEqual(w.editor.label.selectedText(), self.entry["label"])
            QTest.keyClick(w.editor.label, Qt.Key.Key_C, control)
            QTest.keyClick(w.editor.label, Qt.Key.Key_F, control)
            self.assertTrue(explorer.search.hasFocus())
            explorer.search.setText("Example")
            QTest.keyClick(explorer.search, Qt.Key.Key_C, control)
            QTest.keyClick(explorer.search, Qt.Key.Key_F2)
            copy.assert_not_called()
            explorer.search.clear()
            root = tree.topLevelItem(0)
            tree.setCurrentItem(root)
            tree.setFocus()
            QTest.keyClick(tree, Qt.Key.Key_Return)
            self.assertFalse(root.isExpanded())
            QTest.keyClick(tree, Qt.Key.Key_Enter)
            self.assertTrue(root.isExpanded())
            QTest.keyClick(tree, Qt.Key.Key_F2)
            copy.assert_not_called()
        explorer.search.setText("alias")
        w.tabs.setCurrentWidget(w.settings)
        QTest.keyClick(w.settings.studio.colors, Qt.Key.Key_F, control)
        self.assertIs(w.tabs.currentWidget(), w.accounts)
        self.assertEqual(explorer.search.selectedText(), "alias")
        editor = self.create_note()
        notes = w.notes
        notes.search.setText("Daily")
        QTest.keyClick(editor, Qt.Key.Key_F, control)
        self.assertTrue(notes.search.hasFocus())
        self.assertEqual(notes.search.selectedText(), "Daily")
        with patch.object(notes, "prompt_name", return_value="Daily report") as prompt:
            QTest.keyClick(notes.search, Qt.Key.Key_F2)
            prompt.assert_not_called()
            notes.tree.setFocus()
            QTest.keyClick(notes.tree, Qt.Key.Key_F2)
            prompt.assert_called_once()
        self.assertEqual(notes.tree.currentItem().text(0), "Daily report")

    def test_notepad_search_branches_expansion_and_flushing(self):
        w = self.w
        notes = w.notes
        tree = notes.tree
        self.assertEqual(notes.empty_state.text(), "Add a note or folder.")
        outer, inner = folder("Archive"), folder("Projects")
        first = dict(id=engine.new_id(), name="Expenses", type="note", content="Straße")
        other = dict(id=engine.new_id(), name="List", type="note", content="different")
        inner["children"].extend([first, other])
        outer["children"].append(inner)
        w.vault["notes"]["children"].append(outer)
        w.tabs.setCurrentWidget(notes)
        notes.after_move(first["id"])
        self.await_worker()
        notes.editor.moveCursor(QTextCursor.MoveOperation.End)
        notes.editor.insertPlainText(" pending")
        self.assertTrue(w.saves.debounce.isActive())
        tree.items[inner["id"]].setExpanded(False)
        before = tree.expanded_ids()
        notes.search.setText("  STRASSE ")
        self.assertFalse(tree.items[first["id"]].isHidden())
        self.assertTrue(tree.items[other["id"]].isHidden())
        self.assertTrue(tree.items[inner["id"]].isExpanded())
        self.assertTrue(tree.items[outer["id"]].isExpanded())
        notes.search.setText("arCHive")
        self.assertFalse(tree.items[other["id"]].isHidden())
        notes.search.setText("EXPENSES")
        self.assertTrue(tree.items[other["id"]].isHidden())
        notes.search.setText("missing")
        self.assertFalse(w.saves.debounce.isActive())
        self.assertIsNone(tree.currentItem())
        self.assertFalse(tree.selectedItems() or notes.actions.isEnabled())
        self.assertTrue(notes.editor.isReadOnly())
        self.assertFalse(notes.editor.vault_text() or notes.editor.isUndoAvailable())
        self.assertEqual(notes.empty_state.text(), "No matching notes.")
        self.assertEqual(self.saved_vault()["notes"], w.vault["notes"])
        self.assertEqual(first["content"], "Straße pending")
        notes.search.clear()
        self.assertEqual(tree.expanded_ids(), before)
        self.assertFalse(notes.empty_state.text() or tree.items[other["id"]].isHidden())

    def test_notepad_filtered_mutations_and_content_match_loss(self):
        w = self.w
        w.settings.auto_save.click()
        notes = w.notes
        tree = notes.tree
        w.tabs.setCurrentWidget(notes)
        notes.search.setText("topic")
        with patch.object(notes, "prompt_name", side_effect=["topic", "Other", "Subject", "Topic renamed"]):
            notes.create_item("folder")
            notes.create_item("note")
            note = tree.currentItem()
            self.assertFalse(note.isHidden())
            notes.rename_item()
            self.assertEqual(note.text(0), "Subject")
            self.assertTrue(tree.move_item(note, tree.topLevelItem(0)))
            self.assertIsNone(tree.currentItem())
            self.assertTrue(notes.editor.isReadOnly())
            self.assertFalse(notes.empty_state.text())
            tree.setCurrentItem(tree.topLevelItem(0).child(0))
            notes.rename_item()
        with patch("pc.ui.notepad.confirm", return_value=True):
            notes.delete_item()
        self.assertEqual(notes.empty_state.text(), "No matching notes.")
        notes.search.clear()
        tree.setCurrentItem(tree.topLevelItem(0).child(0))
        notes.editor.setPlainText("Topic here")
        notes.search.setText("topic")
        self.assertFalse(notes.editor.isReadOnly())
        notes.editor.selectAll()
        active = tree.currentItem()
        node = tree.node_for(active)
        QTest.keyClicks(notes.editor, "gone")
        self.assertIs(tree.currentItem(), active)
        self.assertFalse(active.isHidden() or notes.editor.isReadOnly())
        self.assertTrue(notes.editor.isUndoAvailable())
        self.assertEqual(node["content"], "gone")
        self.assertFalse(notes.empty_state.text())
        tree.setCurrentItem(tree.topLevelItem(0))
        self.assertTrue(active.isHidden())
        self.assertTrue(notes.editor.isReadOnly())
        self.assertEqual(notes.empty_state.text(), "No matching notes.")
        notes.search.setText("gone")
        tree.setCurrentItem(active)
        self.assertEqual(notes.editor.vault_text(), "gone")
        notes.editor.selectAll()
        QTest.keyClicks(notes.editor, "finished editing")
        self.assertIs(tree.currentItem(), active)
        self.assertFalse(notes.editor.isReadOnly())
        notes.search.setText("missing")
        self.assertEqual(node["content"], "finished editing")
        self.assertTrue(active.isHidden())
        self.assertIsNone(tree.currentItem())
        self.assertTrue(notes.editor.isReadOnly())
        self.assertEqual(notes.editor.vault_text(), "")
        self.assertEqual(notes.empty_state.text(), "No matching notes.")

    def test_note_coalesced_backspace_undo_redo_preserves_all_separators(self):
        self.w.settings.auto_save.click()
        editor = self.create_note()
        tree = self.w.notes.tree
        node = tree.node_for(tree.currentItem())
        document = editor.document()
        removed = "\r\nA\u2029B\rC\r\n"
        original = "Head" + removed + "Tail"
        editor.setPlainText(original)
        editor.moveCursor(QTextCursor.MoveOperation.End)
        editor.moveCursor(QTextCursor.MoveOperation.StartOfBlock)
        cursor = editor.textCursor()
        initial_step = document.availableUndoSteps()

        def check_note(expected):
            self.assertEqual(len(editor.separators.breaks), document.blockCount() - 1)
            self.assertEqual(editor.vault_text(), expected)
            self.assertEqual(node["content"], expected)

        for index, _ in enumerate(removed.replace("\r\n", "\n")):
            if index:
                cursor.joinPreviousEditBlock()
            else:
                cursor.beginEditBlock()
            QTest.keyClick(editor, Qt.Key.Key_Backspace)
            cursor.endEditBlock()
            self.assertEqual(len(editor.separators.breaks), document.blockCount() - 1)
        check_note("HeadTail")
        final_step = document.availableUndoSteps()
        QTest.keyClick(editor, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(document.availableUndoSteps(), initial_step)
        check_note(original)
        QTest.keyClick(editor, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(document.availableUndoSteps(), final_step)
        check_note("HeadTail")
        editor.undo()
        check_note(original)

    def test_note_undo_preserves_adjacent_breaks_and_drops_abandoned_history(self):
        self.w.settings.auto_save.click()
        editor = self.create_note()
        original = "a\rb\u2029c\r\nd"
        editor.setPlainText(original)
        cursor = editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.NextBlock)
        cursor.insertText("\n")
        self.assertEqual(editor.vault_text(), "a\r\r\nb\u2029c\r\nd")
        editor.undo()
        self.assertEqual(editor.vault_text(), original)
        editor.selectAll()
        editor.insertPlainText("temporary")
        editor.undo()
        self.assertEqual(editor.vault_text(), original)
        editor.moveCursor(QTextCursor.MoveOperation.End)
        editor.insertPlainText("!")
        self.assertFalse(editor.isRedoAvailable())
        self.assertTrue(all(step < editor.document().availableUndoSteps() for step in editor.separators.history))
        editor.undo()
        self.assertEqual(editor.vault_text(), original)
        editor.selectAll()
        editor.insertPlainText("changed\nbody\n")
        self.assertEqual(len(editor.separators.breaks), editor.document().blockCount() - 1)
        editor.undo()
        self.assertEqual(editor.vault_text(), original)
        editor.redo()
        self.assertEqual(editor.vault_text(), "changed\nbody\n")
        editor.clear()
        self.assertFalse(editor.separators.history)
        self.assertFalse(editor.isUndoAvailable() or editor.isRedoAvailable())

    def test_note_undo_redo_shortcuts_context_menu_and_history_isolation(self):
        w = self.w
        editor = self.create_note()
        tree = w.notes.tree
        first = tree.currentItem()
        node = tree.node_for(first)
        original = "first\r\n第二🔑\u2029third"
        editor.setPlainText(original)
        self.assertFalse(editor.isUndoAvailable())
        editor.selectAll()
        editor.insertPlainText("replacement")
        self.assertTrue(editor.isUndoAvailable())
        control = Qt.KeyboardModifier.ControlModifier
        shift = Qt.KeyboardModifier.ShiftModifier
        editor.start_reveal()
        self.assertTrue(editor.scramble.active)
        with patch.object(w.saves, "changed", wraps=w.saves.changed) as changed:
            for key, modifiers, expected in (
                (Qt.Key.Key_Z, control, original), (Qt.Key.Key_Y, control, "replacement"),
                (Qt.Key.Key_Z, control, original), (Qt.Key.Key_Z, control | shift, "replacement"),
            ):
                QTest.keyClick(editor, key, modifiers)
                self.assertFalse(editor.scramble.active)
                self.assertEqual(editor.vault_text(), expected)
                self.assertEqual(node["content"], expected)
                changed.assert_called_once_with(typing=True)
                changed.reset_mock()
        self.assertTrue(w.saves.debounce.isActive())
        event = QContextMenuEvent(QContextMenuEvent.Reason.Keyboard, QPoint())
        for label, expected in (("Undo", original), ("Redo", "replacement")):
            with patch.object(QMenu, "exec"):
                editor.contextMenuEvent(event)
            menu = editor.findChildren(QMenu)[-1]
            action = next(item for item in menu.actions() if item.text() == label)
            self.assertTrue(action.isEnabled())
            action.trigger()
            self.assertEqual(node["content"], expected)
        editor.undo()
        self.assertTrue(editor.isRedoAvailable())
        self.create_note()
        self.assertFalse(editor.isUndoAvailable() or editor.isRedoAvailable())
        editor.redo()
        self.assertEqual(editor.vault_text(), "")
        editor.insertPlainText("second private value")
        tree.setCurrentItem(first)
        editor.undo()
        self.assertEqual(editor.vault_text(), original)
        editor.insertPlainText("new")
        self.assertTrue(editor.isUndoAvailable())
        self.win.auto_lock()
        self.assertFalse(editor.isUndoAvailable() or editor.isRedoAvailable())
        self.assertFalse(editor.separators.history)
        self.assertFalse(editor.vault_text() or editor.toPlainText())
        self.await_worker()

    def test_tree_moves_depth_and_selection(self):
        w = self.w
        explorer = w.explorer
        source_id = self.entry["id"]
        group_id = self.group["id"]
        self.assertTrue(explorer.tree.dragEnabled())
        self.assertEqual(explorer.tree.items[group_id].text(0), "Gaming · 0 items")
        self.assertTrue(explorer.tree.move_item(explorer.tree.items[source_id], explorer.tree.items[group_id]))
        self.assertIs(self.group["children"][0], self.entry)
        self.assertEqual(explorer.tree.items[group_id].text(0), "Gaming · 1 item")
        self.assertIs(w.selected, self.entry)
        self.assertIs(w.panes.currentWidget(), w.detail)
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
        self.assertEqual(w.indicator.text(), "Saving…")

    def test_idle_lock_during_rotation_wipes_live_containers(self):
        w = self.w
        account_fields = self.entry["custom_fields"]
        note = dict(type="note", id=engine.new_id(), name="Test", content="text")
        w.vault["notes"]["children"].append(note)
        old_key = self.win.appkey
        pending = bytearray(b"next master")
        self.assertEqual(self.win.idle_timer.interval(), 300000)
        self.lock_during_write(lambda: w.write_vault(pending), entered_commit=True)
        self.assertFalse(any(old_key))
        self.assertFalse(any(pending))
        for container in (self.entry, self.group, account_fields, note, w.vault):
            self.assertFalse(container)
        self.assertIn("new Key 1", self.win.gate.banner.message.text())
        self.assertTrue(engine.load_vault(self.path, b"next master")["accounts"]["children"])

    def lock_during_write(self, start, *, entered_commit):
        reached_boundary, resume = Event(), Event()
        save_vault = engine.save_vault

        def pause_at_boundary(*args, before_commit, **kwargs):
            def blocked_commit():
                if entered_commit:
                    before_commit()
                reached_boundary.set()
                if not resume.wait(timeout=10):
                    raise AssertionError("Test did not release the commit boundary")
                if not entered_commit:
                    before_commit()
            return save_vault(*args, before_commit=blocked_commit, **kwargs)

        with patch.object(engine, "save_vault", side_effect=pause_at_boundary):
            try:
                start()
                self.assertTrue(reached_boundary.wait(timeout=10))
                self.win.auto_lock()
                self.assertIsNone(self.win.workspace)
            finally:
                resume.set()
            self.await_worker()

    def test_idle_lock_cancels_a_save_before_replacement(self):
        self.lock_during_write(self.w.save, entered_commit=False)
        self.assertFalse(self.path.exists())
        self.assertIn("cancelled before commit", self.win.gate.banner.message.text())

    def test_idle_lock_reports_a_committed_save(self):
        self.lock_during_write(self.w.save, entered_commit=True)
        self.assertTrue(engine.load_vault(self.path, b"master")["accounts"]["children"])
        self.assertIn("Vault saved.", self.win.gate.banner.message.text())

    def test_identical_key_replacement_is_rejected_and_erased(self):
        candidate = bytearray(self.win.appkey)
        self.w.write_vault(candidate)
        self.assertFalse(any(candidate))
        self.assertIn("must differ", self.w.banner.message.text())
        self.assertIsNone(self.win.thread)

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

    def test_custom_theme_resolution_precedence_and_six_presets(self):
        fields = engine.vault_fields
        self.assertEqual(DEFAULT_THEME, fields.THEME_CARBON)
        self.assertEqual(tuple(PRESETS), engine.BUILTIN_THEMES)
        self.assertEqual(tuple(THEME_NAMES), engine.BUILTIN_THEMES)
        custom_id = engine.new_id()
        custom_themes = [dict(
            id=custom_id,
            name="Studio",
            colors=dict(
                background=CUSTOM_THEME_BACKGROUND,
                accent=CUSTOM_THEME_ACCENT,
                text="not-hex",
                future="#123456",
            ),
            future_extension=True,
        )]
        resolved = resolve_colors(custom_id.upper(), None, custom_themes)
        expected = PRESETS[fields.THEME_CARBON] | dict(
            background=CUSTOM_THEME_BACKGROUND,
            accent=CUSTOM_THEME_ACCENT,
        )
        self.assertEqual(resolved, expected)
        overridden = resolve_colors(custom_id.upper(), dict(accent=CUSTOM_ACCENT, border="bad"), custom_themes)
        self.assertEqual(overridden, expected | dict(accent=CUSTOM_ACCENT))
        unknown = resolve_colors("unrecognized-theme", dict(accent=CUSTOM_ACCENT), custom_themes)
        self.assertEqual(unknown, PRESETS[fields.THEME_CARBON] | dict(accent=CUSTOM_ACCENT))

    def test_screenshot_protection_win32_fallback_and_guards(self):
        class StubWidget:
            def __init__(self, handle, created=True):
                self.handle = handle
                self.created = created

            def testAttribute(self, _attribute):
                return self.created

            def winId(self):
                if isinstance(self.handle, Exception):
                    raise self.handle
                return self.handle

        calls = []
        fake_user32 = MagicMock()

        def fake_affinity(hwnd, affinity):
            calls.append((hwnd, affinity))
            return 0 if affinity == WDA_EXCLUDEFROMCAPTURE else 1

        fake_user32.SetWindowDisplayAffinity.side_effect = fake_affinity
        fake_windll = MagicMock(user32=fake_user32)
        widget = StubWidget(FAKE_HWND)
        with patch("ctypes.windll", fake_windll, create=True), patch("pc.ui.system.os.name", "nt"):
            with patch.dict(os.environ, {"QT_QPA_PLATFORM": "windows"}):
                self.assertTrue(set_screenshot_protection(widget, True))
                self.assertEqual(calls, [(FAKE_HWND, WDA_EXCLUDEFROMCAPTURE), (FAKE_HWND, WDA_MONITOR)])
                calls.clear()
                self.assertTrue(set_screenshot_protection(widget, False))
                self.assertEqual(calls, [(FAKE_HWND, WDA_NONE)])
                calls.clear()
                self.assertFalse(set_screenshot_protection(StubWidget(FAKE_HWND, created=False), True))
                self.assertFalse(set_screenshot_protection(StubWidget(RuntimeError("no handle")), True))
                self.assertEqual(calls, [])
            with patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"}):
                self.assertFalse(set_screenshot_protection(widget, True))
                self.assertEqual(calls, [])
        with patch("pc.ui.system.os.name", "posix"):
            self.assertFalse(set_screenshot_protection(widget, True))

    def test_protect_screenshots_toggle_modal_dialogs_and_immediate_relock(self):
        w = self.w
        self.assertTrue(w.settings.protect_screenshots.isChecked())
        self.assertTrue(self.win.screenshot_protection_enabled())
        with patch("pc.ui.window.set_screenshot_protection") as protect:
            w.settings.protect_screenshots.click()
            self.assertFalse(w.vault["settings"]["protect_screenshots"])
            self.assertFalse(self.win.screenshot_protection_enabled())
            self.assertEqual(protect.call_args_list[-1].args, (self.win, False))
            self.assertFalse(self.saved_vault()["settings"]["protect_screenshots"])
            dialog = QDialog(self.win)
            dialog.show()
            self.app.processEvents()
            self.assertIn((dialog, False), [call.args for call in protect.call_args_list])
            dialog.close()
            protect.reset_mock()
            self.win.lock()
            self.assertTrue(self.win.screenshot_protection_enabled())
            self.assertEqual(protect.call_args_list[-1].args, (self.win, True))
            protect.reset_mock()
            self.win.gate.set_path(str(self.path), creating=False)
            self.win.gate.key.entry.setText("master")
            self.win.gate.submit()
            self.await_worker()
            self.assertFalse(self.win.screenshot_protection_enabled())
            self.assertEqual(protect.call_args_list[-1].args, (self.win, False))
            protect.reset_mock()
            self.win.auto_lock()
            self.assertTrue(self.win.screenshot_protection_enabled())
            self.assertEqual(protect.call_args_list[-1].args, (self.win, True))

    def test_gate_theme_preference_persists_and_stays_isolated_from_vault_themes(self):
        fields = engine.vault_fields
        self.assertEqual(load_gate_theme(), fields.THEME_CARBON)
        self.assertEqual(save_gate_theme("invalid"), fields.THEME_CARBON)
        self.assertEqual(save_gate_theme(fields.THEME_CLEAN_LIGHT), fields.THEME_CLEAN_LIGHT)
        self.assertEqual(load_gate_theme(), fields.THEME_CLEAN_LIGHT)
        second = VaultWindow()
        try:
            self.assertEqual(second.gate_theme, fields.THEME_CLEAN_LIGHT)
            self.assertEqual(
                self.app.palette().color(QPalette.ColorRole.Window).name(),
                PRESETS[fields.THEME_CLEAN_LIGHT]["background"],
            )
            vault = engine.empty_vault()
            vault["settings"]["theme"] = fields.THEME_WARM_PAPER
            second.open_vault(str(self.path), vault)
            self.assertEqual(
                self.app.palette().color(QPalette.ColorRole.Window).name(),
                PRESETS[fields.THEME_WARM_PAPER]["background"],
            )
            self.assertEqual(load_gate_theme(), fields.THEME_CLEAN_LIGHT)
            second.reset()
            self.assertEqual(second.gate_theme, fields.THEME_CLEAN_LIGHT)
            self.assertEqual(
                self.app.palette().color(QPalette.ColorRole.Window).name(),
                PRESETS[fields.THEME_CLEAN_LIGHT]["background"],
            )
            second.toggle_gate_theme()
            self.assertEqual(load_gate_theme(), fields.THEME_CARBON)
            self.assertEqual(
                self.app.palette().color(QPalette.ColorRole.Window).name(),
                PRESETS[fields.THEME_CARBON]["background"],
            )
        finally:
            second.reset()
            second.close()
            second.deleteLater()

    def test_blocked_search_clear_hides_clear_button(self):
        field = self.w.explorer.search
        button = field.clear_button
        field.setText("filter")
        button.fade.settle()
        self.assertTrue(button.isVisible())
        with QSignalBlocker(field):
            field.clear()
        button.fade.settle()
        self.assertTrue(button.isHidden())

    def test_banner_countdown_clear_during_slide_out_keeps_cleared_message_hidden(self):
        banner = self.w.banner
        banner.notify("Temporary notice")
        banner.slide.settle()
        self.assertTrue(banner.isVisible())
        banner.clear()
        self.assertTrue(banner.slide.running)
        banner.countdown(None)
        banner.slide.settle()
        self.assertFalse(banner.isVisible())
        self.assertEqual(banner.message.text(), "")

    def test_detail_entropy_pill_keeps_summary_tooltip_after_resize(self):
        w = self.w
        w.load_form(self.entry)
        pill = w.detail.pills[-1]
        expected = w.detail.entropy_summary.text()
        self.assertEqual(pill.toolTip(), expected)
        w.detail.recipe.toggle.click()
        w.detail.recipe.slide.settle()
        pill.resize(pill.width() + 20, pill.height())
        self.app.processEvents()
        self.assertEqual(pill.toolTip(), expected)

    def test_mode_switch_resets_copy_confirmation_for_other_mode_password(self):
        w = self.w
        w.load_form(self.entry)
        w.edit_entry()
        editor = w.editor
        with patch("pc.ui.window.windows_clipboard", return_value=CLIPBOARD_SEQUENCE):
            editor.copy_password.click()
            self.assertEqual(editor.copy_password.text(), COPIED)
            self.set_mode(engine.MANUAL)
            editor.password.entry.setText("manual-secret")
            editor.copy_password.click()
            self.assertEqual(editor.copy_password.text(), COPIED)
            self.set_mode(self.entry["mode"])
            self.assertEqual(editor.copy_password.text(), COPY)
            self.assertFalse(editor.copy_password.hold.isActive())

    def test_extra_details_load_none_synchronously_clears_field_cells(self):
        w = self.w
        w.load_form(self.entry)
        w.edit_entry()
        extra = w.editor.extra
        extra.add_field()
        key_cell = extra.fields.cellWidget(0, 0)
        value_cell = extra.fields.cellWidget(0, 1)
        key_cell.setText("Recovery")
        value_cell.setText("secret-value")
        extra.load(None)
        self.assertEqual(extra.fields.rowCount(), 0)
        self.assertEqual(key_cell.text(), "")
        self.assertEqual(value_cell.text(), "")
        self.assertIsNone(key_cell.original_field)

    def test_monotonic_idle_deadline_locks_on_wake_and_shorter_limit(self):
        clock = [self.win.last_activity]
        with patch("pc.ui.window.monotonic", side_effect=lambda: clock[0]):
            clock[0] += IDLE_LOCK_MS / MILLISECONDS_PER_SECOND + IDLE_OVERAGE_SECONDS
            QTest.keyClicks(self.w.explorer.search, "x")
            self.assertIsNone(self.win.workspace)
            self.assertIn("inactivity", self.win.gate.banner.message.text())

            self.win.open_vault(str(self.path), engine.empty_vault())
            clock[0] = self.win.last_activity + IDLE_LOCK_MS / MILLISECONDS_PER_SECOND + IDLE_OVERAGE_SECONDS
            QApplication.sendEvent(self.win, QEvent(QEvent.Type.WindowActivate))
            self.assertIsNone(self.win.workspace)

            self.win.open_vault(str(self.path), engine.empty_vault())
            clock[0] = self.win.last_activity + SHORTER_ELAPSED_SECONDS
            shortest = engine.vault_fields.IDLE_LOCK_MINUTES_RANGE[0]
            self.win.workspace.settings.idle_lock.setValue(shortest)
            self.assertIsNone(self.win.workspace)
            self.assertIn("inactivity", self.win.gate.banner.message.text())

    def test_win32_clipboard_opt_out_formats_and_cached_owner_hwnd(self):
        import ctypes as c

        registered = {}
        next_format = FAKE_CLIPBOARD_HANDLE_BASE
        allocations = {}
        next_handle = FAKE_CLIPBOARD_HANDLE_BASE
        published = []
        fake_user32 = MagicMock()
        fake_kernel32 = MagicMock()
        fake_user32.OpenClipboard.return_value = 1
        fake_user32.EmptyClipboard.return_value = 1
        fake_user32.GetClipboardSequenceNumber.return_value = CLIPBOARD_SEQUENCE
        fake_user32.CloseClipboard.return_value = 1

        def register_format(name):
            nonlocal next_format
            next_format += 1
            registered[name] = next_format
            return next_format

        def global_alloc(_flags, size):
            nonlocal next_handle
            next_handle += 1
            allocations[next_handle] = bytearray(size)
            return next_handle

        def global_lock(handle):
            return handle

        def memmove(address, data, size):
            allocations[address][:size] = data[:size]

        def set_clipboard_data(fmt, handle):
            published.append((fmt, bytes(allocations[handle])))
            return handle

        fake_user32.RegisterClipboardFormatW.side_effect = register_format
        fake_user32.SetClipboardData.side_effect = set_clipboard_data
        fake_kernel32.GlobalAlloc.side_effect = global_alloc
        fake_kernel32.GlobalLock.side_effect = global_lock
        fake_windll = MagicMock(user32=fake_user32, kernel32=fake_kernel32)
        with patch("ctypes.windll", fake_windll, create=True), patch("ctypes.memmove", side_effect=memmove):
            seq = windows_clipboard(FAKE_HWND, "secret")
        self.assertEqual(seq, CLIPBOARD_SEQUENCE)
        self.assertEqual(
            set(registered),
            {CLIPBOARD_MONITOR_EXCLUDE_FORMAT, CLIPBOARD_HISTORY_OPT_OUT_FORMAT, CLIPBOARD_CLOUD_OPT_OUT_FORMAT},
        )
        by_format = dict(published)
        self.assertEqual(by_format[registered[CLIPBOARD_MONITOR_EXCLUDE_FORMAT]], CLIPBOARD_MONITOR_EXCLUDE_DATA)
        self.assertEqual(by_format[registered[CLIPBOARD_HISTORY_OPT_OUT_FORMAT]], CLIPBOARD_OPT_OUT_DWORD)
        self.assertEqual(by_format[registered[CLIPBOARD_CLOUD_OPT_OUT_FORMAT]], CLIPBOARD_OPT_OUT_DWORD)
        self.assertEqual(by_format[CF_UNICODETEXT], ("secret\0").encode("utf-16-le"))

        if os.name != "nt":
            self.skipTest("Exercises the Win32 owner cache")
        with patch("pc.ui.window.windows_clipboard", return_value=CLIPBOARD_SEQUENCE) as clipboard, \
                patch.object(self.win, "winId", side_effect=[FAKE_HWND, CHANGED_HWND]):
            self.assertTrue(self.win.copy_password("secret"))
            self.assertEqual(self.win.clipboard_owner, FAKE_HWND)
            self.assertTrue(self.win.clear_clipboard())
            clipboard.assert_called_with(FAKE_HWND, expected_sequence=CLIPBOARD_SEQUENCE)
            self.assertIsNone(self.win.clipboard_owner)

    def test_unpaired_surrogates_rejected_in_key1_and_key2_profile_dialog(self):
        w = self.w
        self.assertFalse(matches_key(UNPAIRED_SURROGATE, self.win.appkey))
        attempts = []

        def submit():
            dialog = self.app.activeModalWidget()
            current, new, repeat = dialog.findChildren(SecretField)
            button = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Change Key 1")
            feedback = dialog.findChild(NotificationBanner)
            current.entry.setText("master")
            new.entry.setText(UNPAIRED_SURROGATE)
            repeat.entry.setText(UNPAIRED_SURROGATE)
            button.click()
            attempts.append((dialog.isVisible(), feedback.message.text()))
            dialog.reject()

        QTimer.singleShot(0, submit)
        w.change_master_key()
        self.assertEqual(len(attempts), 1)
        self.assertTrue(attempts[0][0])
        self.assertTrue(attempts[0][1])

        manager = w.settings.profiles
        dialog = ProfileDialog(manager, None)
        dialog.name.setText("Valid Name")
        dialog.key.entry.setText(UNPAIRED_SURROGATE)
        self.assertFalse(dialog.save.isEnabled())
        dialog.accept()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)
        dialog.name.setText(UNPAIRED_SURROGATE)
        dialog.key.entry.setText("valid")
        self.assertFalse(dialog.save.isEnabled())
        dialog.deleteLater()

        w.vault["key2_profiles"].append({"id": engine.new_id(), "name": "Bad", "key": UNPAIRED_SURROGATE})
        manager.refresh()
        self.assertIn(INVALID_KEY, manager.tree.topLevelItem(0).text(FINGERPRINT_COLUMN))

        self.win.reset()
        gate = self.win.gate
        gate.set_path(str(self.path), creating=True)
        gate.key.entry.setText(UNPAIRED_SURROGATE)
        gate.confirm_key.entry.setText(UNPAIRED_SURROGATE)
        gate.submit()
        self.assertIsNone(self.win.workspace)
        self.assertFalse(any(self.win.appkey))
        self.assertEqual(gate.banner.badge.property("severity"), "warning")

    def test_theme_studio_flushes_on_lock_and_close_and_keeps_ignored_warning(self):
        w = self.w
        w.tabs.setCurrentWidget(w.settings)
        view = w.settings.studio
        ignored = dict(background=CUSTOM_BACKGROUND, text="bad", future=CUSTOM_ACCENT)
        view.colors.setPlainText(json.dumps(ignored))
        QTest.qWait(TOKENS["color_debounce_ms"] + DEBOUNCE_MARGIN_MS)
        self.assertIn("2 unsupported", view.feedback.text())
        self.await_worker()

        first = dict(accent=CUSTOM_ACCENT)
        view.colors.setPlainText(json.dumps(first))
        self.assertTrue(view.debounce.isActive())
        self.win.lock()
        self.await_worker()
        self.assertIsNone(self.win.workspace)
        self.assertEqual(self.saved_vault()["settings"]["custom_colors"], first)

        vault = self.saved_vault()
        self.win.appkey[:] = b"master"
        self.win.open_vault(str(self.path), vault)
        w2 = self.win.workspace
        w2.tabs.setCurrentWidget(w2.settings)
        second = dict(accent=CUSTOM_THEME_ACCENT)
        w2.settings.studio.colors.setPlainText(json.dumps(second))
        self.assertTrue(w2.settings.studio.debounce.isActive())
        self.win.close()
        self.await_worker()
        self.assertEqual(self.saved_vault()["settings"]["custom_colors"], second)

    def test_key2_source_refresh_matches_profile_uuids_case_insensitively(self):
        profile = {"id": engine.new_id(), "name": "Main", "key": "secret-key-2"}
        profiles = [profile]
        source = Key2Source(profiles, lambda _text: True)
        account = {"id": engine.new_id(), "type": "account", "key2_profile_id": profile["id"].upper()}
        source.load(account)
        self.assertTrue(source.refresh(profile["id"].upper(), True))
        profiles.clear()
        self.assertTrue(source.refresh(profile["id"].upper(), True))
        self.assertEqual(source.selector.currentData(), SESSION)
        self.assertEqual(source.baseline, (SESSION, ""))
        source.reset()
        self.assertFalse(source.refresh(profile["id"].upper(), True))

    def test_reveal_animation_toggle_cancels_skips_persists_and_resets_on_lock(self):
        w = self.w
        self.assertTrue(reveal_animations_enabled())
        self.assertTrue(w.settings.reveal_animation.isChecked())
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[self.entry["id"]])
        detail = w.detail
        self.assertTrue(detail.title.scramble.active)
        self.assertTrue(detail.login.scramble.active)
        self.assertTrue(detail.field_reveal.scramble.active)
        w.settings.reveal_animation.setChecked(False)
        self.assertFalse(reveal_animations_enabled())
        self.assertFalse(detail.title.scramble.active)
        self.assertFalse(detail.login.scramble.active)
        self.assertFalse(detail.field_reveal.scramble.active)
        self.assertIs(w.vault["settings"]["reveal_animation"], False)
        self.await_worker()
        self.assertIs(self.saved_vault()["settings"]["reveal_animation"], False)
        detail.start_reveal()
        self.assertFalse(detail.title.scramble.active)
        self.assertFalse(detail.login.scramble.active)
        self.assertFalse(detail.note.scramble.active)
        self.assertFalse(detail.field_reveal.scramble.active)
        detail.password.reveal.click()
        self.assertFalse(detail.password.entry.scramble.active)
        entry_id = self.entry["id"]
        self.win.lock()
        self.assertTrue(reveal_animations_enabled())
        self.win.gate.set_path(str(self.path), creating=False)
        self.win.gate.key.entry.setText("master")
        self.win.gate.submit()
        self.await_worker()
        w2 = self.win.workspace
        self.assertFalse(w2.settings.reveal_animation.isChecked())
        self.assertFalse(reveal_animations_enabled())
        w2.settings.reveal_animation.setChecked(True)
        self.assertTrue(reveal_animations_enabled())
        self.assertNotIn("reveal_animation", w2.vault["settings"])
        self.await_worker()
        self.assertNotIn("reveal_animation", self.saved_vault()["settings"])
        w2.explorer.tree.setCurrentItem(w2.explorer.tree.items[entry_id])
        self.assertTrue(w2.detail.title.scramble.active)

    def test_confirm_password_copy_toggle_persists_and_reomits_default(self):
        w = self.w
        self.assertTrue(w.settings.confirm_password_copy.isChecked())
        self.assertNotIn("confirm_password_copy", w.vault["settings"])
        w.settings.confirm_password_copy.setChecked(False)
        self.assertIs(w.vault["settings"]["confirm_password_copy"], False)
        self.await_worker()
        self.assertIs(self.saved_vault()["settings"]["confirm_password_copy"], False)
        self.win.lock()
        self.win.gate.set_path(str(self.path), creating=False)
        self.win.gate.key.entry.setText("master")
        self.win.gate.submit()
        self.await_worker()
        w2 = self.win.workspace
        self.assertFalse(w2.settings.confirm_password_copy.isChecked())
        self.assertIs(w2.vault["settings"]["confirm_password_copy"], False)
        w2.settings.confirm_password_copy.setChecked(True)
        self.assertNotIn("confirm_password_copy", w2.vault["settings"])
        self.await_worker()
        self.assertNotIn("confirm_password_copy", self.saved_vault()["settings"])

    def test_username_labels_preserve_identifier_json_key(self):
        w = self.w
        w.explorer.tree.setCurrentItem(w.explorer.tree.items[self.entry["id"]])
        self.assertEqual(w.detail.login_label.text(), "Username")
        self.assertEqual(w.detail.copy_login.accessibleName(), "Copy username")
        self.assertEqual(w.explorer.search.placeholderText(), "Search by label, username, or field")
        action_labels = [action.text() for action in w.explorer.actions.menu().actions()]
        self.assertIn("Copy Username", action_labels)
        self.assertNotIn("Copy Login", action_labels)
        w.edit_entry()
        label_texts = [label.text() for label in w.editor.findChildren(QLabel)]
        self.assertIn("Username", label_texts)
        self.assertNotIn("Login / Identifier", label_texts)
        suggestion_names = [button.accessibleName() for button in w.editor.findChildren(QPushButton)]
        self.assertIn("Save username suggestion", suggestion_names)
        self.assertIn("Remove username suggestion", suggestion_names)
        w.editor.identifier.setEditText(" \t ")
        self.click_editor_button("Save")
        self.assertIn("username", w.banner.message.text().casefold())
        self.assertNotIn("identifier", w.banner.message.text().casefold())
        w.editor.identifier.setEditText("new-user")
        self.click_editor_button("Save")
        self.assertEqual(w.banner.message.text(), "Username list updated.")
        self.set_mode(engine.MANUAL)
        w.editor.password.entry.setText("manual-pass")
        w.editor.save_entry()
        self.await_worker()
        saved = self.saved_vault()["accounts"]["children"][1]
        self.assertEqual(saved["identifier"], "new-user")
        self.assertNotIn("username", saved)

    def test_persistent_clipboard_latching_navigation_external_overwrite_and_theme_flash(self):
        w = self.w
        w.settings.confirm_password_copy.setChecked(False)
        other = dict(
            type="account", id=engine.new_id(), label="Other", identifier="other-user",
            version=1, mode=engine.MANUAL, config={}, password="other-password",
            custom_fields=[], note="",
        )
        w.vault["accounts"]["children"].append(other)
        w.explorer.rebuild(self.entry["id"])
        w.load_form(self.entry)
        item = w.explorer.tree.items[self.entry["id"]]
        quick = w.explorer.tree.itemWidget(item, 1)
        detail = w.detail
        with patch("pc.ui.window.windows_clipboard", return_value=CLIPBOARD_SEQUENCE), \
                patch("pc.ui.window.windows_clipboard_matches", return_value=False):
            detail.copy_password.click()
            self.assertEqual(self.win.clipboard_source, account_password_source(self.entry["id"]))
            self.assertEqual(detail.copy_password.text(), COPIED)
            self.assertEqual(quick.text(), COPIED)
            self.assertEqual(detail.copy_login.text(), COPY)
            self.assertFalse(detail.copy_password.hold.isActive())

            w.explorer.tree.setCurrentItem(w.explorer.tree.items[other["id"]])
            self.assertEqual(detail.copy_password.text(), COPY)
            w.explorer.tree.setCurrentItem(w.explorer.tree.items[self.entry["id"]])
            self.assertEqual(detail.copy_password.text(), COPIED)
            self.assertEqual(quick.text(), COPIED)

            w.tabs.setCurrentWidget(w.notes)
            w.tabs.setCurrentWidget(w.accounts)
            self.assertEqual(detail.copy_password.text(), COPIED)

            detail.copy_login.click()
            self.assertEqual(self.win.clipboard_source, account_username_source(self.entry["id"]))
            self.assertEqual(detail.copy_login.text(), COPIED)
            self.assertEqual(detail.copy_password.text(), COPY)
            self.assertEqual(quick.text(), COPY)

            field_button = detail.fields.cellWidget(0, 2)
            field_button.click()
            self.assertEqual(self.win.clipboard_source, account_field_source(self.entry["id"], 0))
            self.assertEqual(field_button.text(), COPIED)
            self.assertEqual(detail.copy_login.text(), COPY)

            w.tabs.setCurrentWidget(w.settings)
            studio = w.settings.studio
            studio.copy_json.click()
            self.assertEqual(self.win.clipboard_source, THEME_JSON_SOURCE)
            self.assertEqual(studio.copy_json.text(), COPIED)
            self.assertFalse(studio.copy_json.hold.isActive())
            w.tabs.setCurrentWidget(w.accounts)
            self.assertEqual(field_button.text(), COPY)
            w.tabs.setCurrentWidget(w.settings)
            self.assertEqual(studio.copy_json.text(), COPIED)

            with patch.object(studio, "prompt_name", return_value="Flash Theme"):
                studio.save_theme.click()
            self.assertTrue(studio.save_theme.hold.isActive())
            self.assertFalse(studio.save_theme.latched)

            studio.copy_json.click()
            self.assertEqual(self.win.clipboard_source, THEME_JSON_SOURCE)
            self.assertEqual(studio.copy_json.text(), COPIED)
            with patch.object(QApplication.clipboard(), "ownsClipboard", return_value=False):
                self.win._on_clipboard_data_changed()
            self.assertIsNone(self.win.clipboard_source)
            self.assertEqual(studio.copy_json.text(), COPY_JSON)

            w.tabs.setCurrentWidget(w.accounts)
            detail.copy_password.click()
            self.assertEqual(detail.copy_password.text(), COPIED)
            self.win.copy_password("plain-without-source")
            self.assertIsNone(self.win.clipboard_source)
            self.assertEqual(detail.copy_password.text(), COPY)

            detail.copy_password.click()
            self.assertEqual(detail.copy_password.text(), COPIED)
            with patch.object(self.win, "clipboard_elapsed") as elapsed:
                elapsed.elapsed.return_value = self.win.clipboard_timeout_ms
                self.win.tick_clipboard()
            self.assertIsNone(self.win.clipboard_source)
            self.assertEqual(detail.copy_password.text(), COPY)

            detail.copy_password.click()
            self.assertEqual(detail.copy_password.text(), COPIED)
            self.await_worker()
            self.win.lock()
            self.assertIsNone(self.win.clipboard_source)

    def test_confirm_password_copy_prompts_on_all_account_entries_and_respects_toggle(self):
        w = self.w
        explorer = w.explorer
        tree = explorer.tree
        item = tree.items[self.entry["id"]]
        tree.setCurrentItem(item)
        quick = tree.itemWidget(item, 1)
        detail = w.detail
        control = Qt.KeyboardModifier.ControlModifier
        shift = Qt.KeyboardModifier.ShiftModifier

        with patch("pc.ui.window.windows_clipboard", return_value=CLIPBOARD_SEQUENCE), \
                patch("pc.ui.workspace.confirm", return_value=False) as prompt:
            detail.copy_password.click()
            quick.click()
            explorer.actions.menu().actions()[0].trigger()
            tree.setFocus()
            QTest.keyClick(tree, Qt.Key.Key_Return)
            self.assertEqual(prompt.call_count, 4)
            for call in prompt.call_args_list:
                self.assertEqual(call.args[1], "Copy password?")
                self.assertEqual(call.kwargs["reveal_target"], self.entry["label"])
            QTest.keyClick(tree, Qt.Key.Key_C, control)
            QTest.keyClick(tree, Qt.Key.Key_C, control | shift)
            self.assertEqual(prompt.call_count, 4)
            self.assertIsNone(self.win.clipboard_source)
            self.assertEqual(detail.copy_password.text(), COPY)
            self.assertEqual(quick.text(), COPY)

            detail.copy_login.click()
            self.assertEqual(detail.copy_login.text(), COPIED)
            detail.fields.cellWidget(0, 2).click()
            w.tabs.setCurrentWidget(w.settings)
            w.settings.studio.copy_json.click()
            w.tabs.setCurrentWidget(w.accounts)
            w.edit_entry()
            w.editor.copy_password.click()
            self.assertEqual(w.editor.copy_password.text(), COPIED)
            self.assertEqual(prompt.call_count, 4)

        w.back_to_details()
        dialog_defaults = []

        def inspect_dialog():
            dialog = self.app.activeModalWidget()
            if isinstance(dialog, QMessageBox):
                dialog_defaults.append((dialog.windowTitle(), dialog.defaultButton().text()))
                dialog.button(QMessageBox.StandardButton.Yes).click()

        QTimer.singleShot(0, inspect_dialog)
        with patch("pc.ui.window.windows_clipboard", return_value=CLIPBOARD_SEQUENCE):
            detail.copy_password.click()
        self.assertEqual(len(dialog_defaults), 1)
        self.assertEqual(dialog_defaults[0][0], "Copy password?")
        self.assertIn("No", dialog_defaults[0][1])
        self.assertEqual(self.win.clipboard_source, account_password_source(self.entry["id"]))
        self.assertEqual(detail.copy_password.text(), COPIED)

        w.settings.confirm_password_copy.setChecked(False)
        with patch("pc.ui.window.windows_clipboard", return_value=CLIPBOARD_SEQUENCE), \
                patch("pc.ui.workspace.confirm") as prompt:
            self.win.clear_clipboard()
            tree.setFocus()
            QTest.keyClick(tree, Qt.Key.Key_C, control)
            QTest.keyClick(tree, Qt.Key.Key_C, control | shift)
            self.assertIsNone(self.win.clipboard_source)
            self.assertEqual(detail.copy_password.text(), COPY)
            self.assertEqual(quick.text(), COPY)
            detail.copy_password.click()
            quick.click()
            explorer.actions.menu().actions()[0].trigger()
            prompt.assert_not_called()
            self.assertEqual(detail.copy_password.text(), COPIED)
        self.await_worker()

    def test_recent_vault_path_persists_only_on_open_prefills_and_clears(self):
        self.assertEqual(load_recent_vault_path(), os.path.normpath(str(self.path)))
        vault_file = Path(self.directory.name, "saved.vault")
        engine.save_vault(vault_file, b"master", engine.empty_vault())
        clear_recent_vault_path()
        self.assertEqual(load_recent_vault_path(), "")
        self.win.lock()
        gate = self.win.gate
        self.assertEqual(gate.path, "")
        self.assertTrue(gate.clear_recent_button.isHidden())

        gate.set_path(str(vault_file), creating=False)
        gate.key.entry.setText("wrong")
        gate.submit()
        self.await_worker()
        self.assertEqual(load_recent_vault_path(), "")

        gate.key.entry.setText("master")
        gate.submit()
        self.await_worker()
        self.assertEqual(load_recent_vault_path(), os.path.normpath(str(vault_file)))

        cold = VaultWindow()
        try:
            self.assertEqual(cold.gate.path, os.path.normpath(str(vault_file)))
            self.assertEqual(cold.gate.path_field.text(), os.path.normpath(str(vault_file)))
            self.assertFalse(cold.gate.creating)
            self.assertFalse(cold.gate.clear_recent_button.isHidden())
            self.assertEqual(QSettings(self.gate_ini, QSettings.Format.IniFormat).value(RECENT_VAULT_PATH_KEY),
                             os.path.normpath(str(vault_file)))
            cold.gate.clear_recent_button.click()
            self.assertEqual(load_recent_vault_path(), "")
            self.assertEqual(cold.gate.path, "")
            self.assertEqual(cold.gate.path_field.text(), "")
            self.assertEqual(cold.gate.banner.message.text(), "Remembered vault selection cleared.")
            self.assertEqual(cold.gate.banner.badge.property("severity"), "info")
            self.assertTrue(cold.gate.clear_recent_button.isHidden())
        finally:
            cold.close()
            cold.deleteLater()

        missing = Path(self.directory.name, "deleted.vault")
        save_recent_vault_path(str(missing))
        cold_missing = VaultWindow()
        try:
            self.assertEqual(cold_missing.gate.path, "")
            self.assertEqual(cold_missing.gate.path_field.text(), "")
            self.assertEqual(cold_missing.gate.banner.message.text(), "")
            self.assertFalse(cold_missing.gate.clear_recent_button.isHidden())
        finally:
            cold_missing.close()
            cold_missing.deleteLater()

        save_recent_vault_path(str(vault_file))
        self.win.lock()
        self.assertEqual(self.win.gate.path, os.path.normpath(str(vault_file)))
        self.assertFalse(self.win.gate.clear_recent_button.isHidden())

    def test_account_detail_note_copy_section_order_and_invalidation(self):
        w = self.w
        w.settings.confirm_password_copy.setChecked(True)
        noted = dict(
            type="account", id=engine.new_id(), label="Noted", identifier="alias",
            version=1, mode=engine.MANUAL, config={}, password="noted-password",
            custom_fields=[{"key": "Player", "value": "One"}], note="hint",
        )
        other = dict(
            type="account", id=engine.new_id(), label="No Note", identifier="",
            version=1, mode=engine.MANUAL, config={}, password="other-password",
            custom_fields=[], note="",
        )
        w.vault["accounts"]["children"].extend([noted, other])
        w.explorer.rebuild(noted["id"])
        w.load_form(noted)
        detail = w.detail
        body_layout = detail.scroll.widget().layout()
        order = [body_layout.indexOf(widget) for widget in (
            detail.fields, detail.note_header, detail.note, detail.recipe,
        )]
        self.assertEqual(order, sorted(order))
        self.assertTrue(all(index >= 0 for index in order))
        self.assertFalse(detail.note_header.isHidden())
        self.assertFalse(detail.note.isHidden())
        self.assertEqual(detail.note_label.text(), "Account Note")
        self.assertTrue(detail.copy_note.isEnabled())

        with patch("pc.ui.window.windows_clipboard", return_value=CLIPBOARD_SEQUENCE), \
                patch("pc.ui.window.windows_clipboard_matches", return_value=False), \
                patch("pc.ui.workspace.confirm") as prompt:
            detail.copy_note.click()
            prompt.assert_not_called()
            self.assertEqual(self.win.clipboard_source, account_note_source(noted["id"]))
            self.assertEqual(detail.copy_note.text(), COPIED)
            self.assertTrue(detail.copy_note.latched)

            w.explorer.tree.setCurrentItem(w.explorer.tree.items[other["id"]])
            self.assertTrue(detail.note_header.isHidden())
            self.assertTrue(detail.note.isHidden())
            self.assertFalse(detail.copy_note.isEnabled())
            self.assertEqual(detail.copy_note.text(), COPY)

            w.explorer.tree.setCurrentItem(w.explorer.tree.items[noted["id"]])
            self.assertEqual(detail.copy_note.text(), COPIED)

            w.tabs.setCurrentWidget(w.notes)
            w.tabs.setCurrentWidget(w.accounts)
            self.assertEqual(detail.copy_note.text(), COPIED)

            w.edit_entry()
            w.editor.label.setText("Noted Renamed")
            w.editor.save_entry()
            self.assertEqual(noted["label"], "Noted Renamed")
            self.assertEqual(self.win.clipboard_source, account_note_source(noted["id"]))
            self.assertEqual(detail.copy_note.text(), COPIED)

            w.edit_entry()
            w.editor.extra.note.setPlainText("updated hint")
            w.editor.save_entry()
            self.assertEqual(noted["note"], "updated hint")
            self.assertIsNone(self.win.clipboard_source)
            self.assertEqual(detail.copy_note.text(), COPY)

            detail.copy_note.click()
            self.assertEqual(detail.copy_note.text(), COPIED)
            detail.copy_login.click()
            self.assertEqual(detail.copy_note.text(), COPY)
            self.assertEqual(detail.copy_login.text(), COPIED)

            detail.copy_note.click()
            self.assertEqual(detail.copy_note.text(), COPIED)
            self.win.clear_clipboard()
            self.assertIsNone(self.win.clipboard_source)
            self.assertEqual(detail.copy_note.text(), COPY)

            detail.copy_note.click()
            self.assertEqual(detail.copy_note.text(), COPIED)
            with patch.object(self.win, "clipboard_elapsed") as elapsed:
                elapsed.elapsed.return_value = self.win.clipboard_timeout_ms
                self.win.tick_clipboard()
            self.assertIsNone(self.win.clipboard_source)
            self.assertEqual(detail.copy_note.text(), COPY)

            detail.copy_note.click()
            self.assertEqual(detail.copy_note.text(), COPIED)
            with patch.object(QApplication.clipboard(), "ownsClipboard", return_value=False):
                self.win._on_clipboard_data_changed()
            self.assertIsNone(self.win.clipboard_source)
            self.assertEqual(detail.copy_note.text(), COPY)
        self.await_worker()

    def test_editor_password_copy_source_clears_across_drafts_and_keeps_latch_across_tabs(self):
        w = self.w
        other = dict(
            type="account", id=engine.new_id(), label="Second", identifier="",
            version=1, mode=engine.MANUAL, config={}, password="second-password",
            custom_fields=[], note="",
        )
        w.vault["accounts"]["children"].append(other)
        w.explorer.rebuild(self.entry["id"])
        w.load_form(self.entry)
        w.edit_entry()
        with patch("pc.ui.window.windows_clipboard", return_value=CLIPBOARD_SEQUENCE):
            w.editor.copy_password.click()
            self.assertEqual(self.win.clipboard_source, EDITOR_PASSWORD_SOURCE)
            self.assertEqual(w.editor.copy_password.text(), COPIED)
            w.tabs.setCurrentWidget(w.settings)
            w.tabs.setCurrentWidget(w.accounts)
            self.assertEqual(self.win.clipboard_source, EDITOR_PASSWORD_SOURCE)
            self.assertEqual(w.editor.copy_password.text(), COPIED)
            w.back_to_details()
            self.assertIsNone(self.win.clipboard_source)
            w.explorer.tree.setCurrentItem(w.explorer.tree.items[other["id"]])
            w.edit_entry()
            self.assertIsNone(self.win.clipboard_source)
            self.assertEqual(w.editor.copy_password.text(), COPY)

    def test_settings_headings_hint_and_theme_studio_feedback_pluralization(self):
        w = self.w
        w.tabs.setCurrentWidget(w.settings)
        texts = {label.text() for label in w.settings.findChildren(QLabel)}
        for heading in ("Appearance", "Saving", "Session Timers", "Key 2 Profiles", "Vault Security"):
            self.assertIn(heading, texts)
        self.assertIn("Settings are stored inside this encrypted vault.", texts)
        self.assertEqual(color_feedback({}), "Valid color JSON.")
        self.assertEqual(color_feedback({"bad": "#zzzzzz"}), "1 unsupported token or value will be ignored.")
        self.assertEqual(
            color_feedback({"bad": "#zzzzzz", "extra": "#111"}),
            "2 unsupported tokens or values will be ignored.",
        )

    def test_account_search_unicode_folding_fields_and_folder_expansion_restore(self):
        w = self.w
        nested_account = dict(
            type="account", id=engine.new_id(), label="Straße Account", identifier="user-name",
            version=1, mode=engine.MANUAL, config={}, password="secret-only-value",
            custom_fields=[{"key": "Recovery", "value": "backup-token"}], note="note-only-value",
        )
        self.group["children"].append(nested_account)
        w.explorer.rebuild(self.entry["id"])
        group_item = w.explorer.tree.items[self.group["id"]]
        nested_item = w.explorer.tree.items[nested_account["id"]]
        group_item.setExpanded(False)
        self.assertFalse(group_item.isExpanded())

        w.explorer.search.setText("\u00a0STRASSE\u00a0")
        self.assertFalse(nested_item.isHidden())
        self.assertTrue(group_item.isExpanded())

        for query, expected_visible in (
            ("user-name", True),
            ("recovery", True),
            ("backup-token", True),
            ("secret-only-value", False),
            ("note-only-value", False),
            ("gaming", False),
        ):
            w.explorer.search.setText(query)
            self.assertEqual(not nested_item.isHidden(), expected_visible, query)

        w.explorer.search.setText("\u00a0")
        self.assertFalse(group_item.isExpanded())
        self.assertFalse(nested_item.isHidden())
