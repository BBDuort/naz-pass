import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from threading import Event
from unittest.mock import patch

from PyQt6.QtCore import QAbstractAnimation, QEvent, QPoint, QTimer, Qt
from PyQt6.QtGui import QDrag, QPalette, QTextCursor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton, QStyle, QStyleOptionButton, QTabWidget

from pc import engine
from pc.ui.account_editor import AccountEditor
from pc.ui.accounts_tree import FolderPicker
from pc.ui.banner import NotificationBanner
from pc.ui.reveal import GLYPH_TICK_MS, REVEAL_MS, REVEAL_SWEEP_MS, SCRAMBLE_HOLD_MS
from pc.ui.reveal import revealable_graphemes, settled_count, substitute_glyph
from pc.ui.system import PROTECTED_NAMES, _source_filenames, check_vault_path
from pc.ui.palettes import COLOR_TOKENS, DEFAULT_THEME, PRESETS, THEME_NAMES, control_colors, resolve_colors
from pc.ui.theme import TOKENS
from pc.ui.vault_saves import NOTEPAD_DEBOUNCE_MS
from pc.ui.widgets import (
    CLIPBOARD_TIMEOUT_MS, IDLE_LOCK_MS, MILLISECONDS_PER_MINUTE, MILLISECONDS_PER_SECOND, SecretField,
)
from pc.ui.window import VaultWindow


WORKER_TIMEOUT_SECONDS = 10
EVENT_POLL_MS = 10
DEBOUNCE_MARGIN_MS = 200
CUSTOM_BACKGROUND = "#192a38"
CUSTOM_ACCENT = "#7DBBCA"
CLIPBOARD_SEQUENCE = 31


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
        deadline = time.monotonic() + WORKER_TIMEOUT_SECONDS
        while self.win.thread is not None and time.monotonic() < deadline:
            QTest.qWait(EVENT_POLL_MS)
        self.assertIsNone(self.win.thread)

    def saved_vault(self):
        self.await_worker()
        return engine.load_vault(self.path, b"master")

    def create_note(self):
        w = self.w
        w.tabs.setCurrentWidget(w.notes)
        with patch.object(w.notes, "prompt_name", return_value="Daily"):
            w.notes.create_item("note")
        self.await_worker()
        return w.notes.editor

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

    def set_mode(self, mode):
        selector = self.w.editor.generator.mode
        selector.setCurrentIndex(selector.findData(mode))
        self.assertEqual(selector.currentData(), mode)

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
        editor.key2.entry.setText("demo")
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

    def test_generate_and_save_commits_once_after_remembered_key_write(self):
        w = self.w
        editor = w.editor
        w.new_entry()
        editor.label.setText("Service")
        editor.identifier.setEditText("demo")
        editor.key2.entry.setText("demo key")
        editor.remember.click()
        self.assertIsNotNone(self.win.thread)
        params = editor.params()
        self.click_editor_button("Generate && Save")
        self.assertIsNotNone(self.win.queued_work)
        self.assertIsNone(w.selected)
        saved = self.saved_vault()
        self.assertEqual(saved["accounts"]["children"], [self.group, self.entry, w.selected])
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
        editor.key2.entry.setText("demo")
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
        for widget in (panel.preset, panel.entropy, panel.advanced, editor.key2, editor.remember,
                       editor.fingerprint, editor.generate_button):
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
            copy.assert_called_once_with(value)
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
        editor.key2.entry.setText("demo key")
        params = editor.params()
        editor.primary.click()
        upgraded = self.saved_vault()["accounts"]["children"][-1]
        self.assertEqual(upgraded["mode"], "passphrase")
        self.assertEqual(upgraded[engine.DERIVATION_FIELD], engine.FRAMED_DERIVATION)
        self.assertEqual(upgraded["password"], engine.generate_secret(
            "demo key", **params, derivation=engine.FRAMED_DERIVATION))
        for account in (manual, upgraded):
            self.assertEqual(account["version"], original_version)
            self.assertEqual({key: account[key] for key in metadata}, metadata)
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
                editor.key2.entry.setText("demo")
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
        editor.key2.entry.setText("demo")
        with patch.object(editor, "run_task") as run:
            for change in (lambda: editor.key2.entry.setText("other"), lambda: w.tabs.setCurrentWidget(w.notes),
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
        editor.key2.entry.setText("demo")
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
        editor.key2.entry.setText("new key")
        self.assertEqual(editor.password.entry.text(), "")
        self.assertFalse(editor.copy_password.isEnabled())
        self.assertEqual(editor.primary.text(), "Generate && Save")
        self.win.auto_lock()
        self.assertEqual(editor.password.snapshot(), ("", ""))
        self.assertIsNone(editor.password.generated_for)
        self.assertIsNone(editor.baseline)
        self.assertFalse(self.path.exists())

    def test_inspect_edit_generate_and_remember(self):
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
        w.editor.key2.entry.setText("sample key 2")
        self.assertFalse(w.editor.copy_password.isEnabled())
        self.assertTrue(w.editor.primary.isEnabled())
        self.assertEqual(w.editor.primary.text(), "Generate && Save")
        self.click_editor_button("Generate")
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
        w.editor.extra.note.clear()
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

        w.editor.key2.entry.setText("sample key 2")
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
        generator_key = editor.key2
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

    def test_native_rename_and_delete_dialogs_reveal_their_prefilled_values(self):
        w = self.w
        tree = w.explorer.tree
        tree.setCurrentItem(tree.items[self.group["id"]])
        observations = []

        def inspect_rename():
            dialog = self.app.activeModalWidget()
            field = dialog.findChild(QLineEdit)
            observations.append((field.text(), field.scramble.active))
            QTest.keyClicks(field, "X")
            observations.append(field.scramble.active)
            dialog.reject()

        def inspect_delete():
            dialog = self.app.activeModalWidget()
            path = next(label for label in dialog.findChildren(QLabel) if hasattr(label, "scramble"))
            observations.append((path.text(), path.scramble.active))
            dialog.reject()

        QTimer.singleShot(GLYPH_TICK_MS, inspect_rename)
        w.explorer.rename()
        QTimer.singleShot(GLYPH_TICK_MS, inspect_delete)
        w.explorer.delete()
        self.assertEqual(observations, [(self.group["name"], True), False, ("Accounts / Gaming", True)])
        self.assertIn(self.group["id"], tree.items)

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

    def test_discrete_account_folder_preset_and_remembered_key_saves(self):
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
        w.editor.key2.entry.setText("remembered")
        self.assertIsNone(self.win.thread)
        w.editor.remember.setChecked(True)
        self.assertEqual(engine.saved_key2(self.saved_vault()), "remembered")
        w.editor.remember.setChecked(False)
        self.assertEqual(engine.saved_key2(self.saved_vault()), "")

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
                w.editor.key2.entry.setText("first")
                w.editor.remember.setChecked(True)
                w.editor.key2.entry.setText("latest")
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
        editor.key2.entry.setText("private key")
        self.click_editor_button("Generate && Save")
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
        self.assertEqual(banner.animation.state(), QAbstractAnimation.State.Stopped)
        self.assertEqual(banner.progress.value(), banner.progress.minimum())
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

    def test_theme_selector_and_neutral_gate(self):
        w = self.w
        selector = w.settings.theme
        self.assertEqual(tuple(PRESETS), engine.BUILTIN_THEMES)
        for theme, colors in PRESETS.items():
            with self.subTest(theme=theme):
                self.assertEqual(tuple(colors), COLOR_TOKENS)
                selector.setCurrentIndex(selector.findData(theme))
                self.assertEqual(selector.currentText(), THEME_NAMES[theme])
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
        self.assertEqual(w.settings.theme.currentData(), DEFAULT_THEME)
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
        view = w.settings
        w.tabs.setCurrentWidget(view)
        for invalid in ('{', '[]', 'null', '{"text":4}', '{"x":"one","x":"two"}', r'{"x":"\ud800"}'):
            with self.subTest(value=invalid):
                view.colors.setPlainText(invalid)
                self.assertFalse(view.apply.isEnabled())
                self.assertTrue(view.feedback.text())
                view.apply.click()
                self.assertEqual(w.vault["settings"]["custom_colors"], {})
                self.assertFalse(w.dirty)
        overrides = dict(background=CUSTOM_BACKGROUND, text="bad", future=CUSTOM_ACCENT)
        view.colors.setPlainText(json.dumps(overrides))
        self.assertTrue(view.apply.isEnabled())
        self.assertIn("ignored", view.feedback.text())
        self.assertIsNone(self.win.thread)
        view.apply.click()
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name(), CUSTOM_BACKGROUND)
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Text).name(), PRESETS[DEFAULT_THEME]["text"])
        self.assertEqual(self.saved_vault()["settings"]["custom_colors"], overrides)
        view.theme.setCurrentIndex(view.theme.findData(engine.vault_fields.THEME_CARBON))
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name(), CUSTOM_BACKGROUND)
        view.reset.click()
        self.assertEqual(view.colors.toPlainText(), "{}")
        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Window).name(),
                         PRESETS[view.theme.currentData()]["background"])
        self.assertEqual(self.saved_vault()["settings"]["custom_colors"], {})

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
        QTest.keyClick(w.settings.colors, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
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
        self.w.edit_entry()
        QTest.qWait(TOKENS["fade_ms"] + 100)
        check = self.w.editor.remember

        def indicator_colors():
            option = QStyleOptionButton()
            check.initStyleOption(option)
            rect = check.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, check)
            image = check.grab(rect).toImage()
            return {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())}

        for theme in engine.BUILTIN_THEMES:
            self.w.settings.theme.setCurrentIndex(self.w.settings.theme.findData(theme))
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
