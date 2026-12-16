from PyQt6.QtCore import QEvent, QSignalBlocker, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QFormLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from . import engine
from .entry_password import PASSWORD_TITLE, EntryPassword
from .extra_details import ExtraDetails
from .generator_panel import GeneratorPanel
from .reveal_widgets import LineReveal
from .theme import TOKENS
from .transitions import remaining_page_fade
from .widgets import PrivateLineEdit, SecretField, StyledComboBox, StyledSpinBox, add_button, make_line_edit


SERVICE_TITLE = "Service / Label"
LOGIN_TITLE = "Login / Identifier"
SAVE_LOGIN = "Save"
REMOVE_LOGIN = "Remove"
KEY_TITLE = "Key 2"
REMEMBER_TITLE = "Remember Key 2 in vault"
FINGERPRINT_TITLE = "Fingerprint"
VERSION_TITLE = "Version"
CHANGE_VERSION = "Change Version"
COPY_PASSWORD = "Copy password"
COPY = "Copy"
BACK = "Back to Details"
CANCEL = "Cancel"
GENERATE = "Generate"
SAVE_ENTRY = "Save Entry"
GENERATE_AND_SAVE = "Generate && Save"


class AccountEditor(QWidget):
    changed = pyqtSignal()
    vault_changed = pyqtSignal()
    message = pyqtSignal(str, str)
    back_requested = pyqtSignal()
    entry_ready = pyqtSignal(dict)

    def __init__(self, copy, run, vault):
        super().__init__()
        self.run_task = run
        self.copy = copy
        self.identifiers = vault["identifiers"]
        self.loading = True
        self.pending_generation = None
        self.baseline = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["no_margins"])
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        layout.addWidget(self.scroll, 1)
        body = QWidget()
        body.setObjectName("entryBody")
        form = QVBoxLayout(body)
        form.setContentsMargins(*TOKENS["form_margins"])
        form.setSpacing(TOKENS["workspace_spacing"])
        self.build_identity(form)
        self.generator = GeneratorPanel(vault["presets"])
        form.addWidget(self.generator)
        self.build_version(self.generator.advanced.content)
        self.build_password(form)
        form.addWidget(self.generator.advanced)
        self.extra = ExtraDetails(copy)
        form.addWidget(self.extra)
        form.addStretch()
        self.scroll.setWidget(body)
        for control in body.findChildren((StyledComboBox, StyledSpinBox)):
            control.installEventFilter(self)

        actions = QHBoxLayout()
        self.back = add_button(actions, CANCEL, lambda: self.back_requested.emit())
        actions.addStretch()
        self.generate_button = add_button(actions, GENERATE, self.generate)
        self.primary = add_button(actions, SAVE_ENTRY, self.submit)
        self.primary.setProperty("primary", True)
        layout.addLayout(actions)

        self.label.textChanged.connect(self.form_changed)
        self.extra.changed.connect(self.form_changed)
        self.password.entry.textChanged.connect(self.form_changed)
        self.version.valueChanged.connect(self.form_changed)
        self.identifier.editTextChanged.connect(self.form_changed)
        self.generator.changed.connect(self.form_changed)
        self.generator.presets_changed.connect(self.vault_changed)
        self.generator.message.connect(lambda message: self.message.emit(message, "warning"))
        saved_key = engine.saved_key2(vault)
        self.key2.entry.setText(saved_key)
        self.remember.setChecked(bool(saved_key))
        self.key2.entry.textChanged.connect(self.key_changed)
        self.remember.toggled.connect(self.form_changed)
        self.key_changed(saved_key)

    def build_identity(self, layout):
        form = QFormLayout()
        layout.addLayout(form)
        self.label = make_line_edit()
        self.label.scramble = LineReveal(self.label)
        form.addRow(SERVICE_TITLE, self.label)
        self.identifier = StyledComboBox()
        self.identifier.setEditable(True)
        self.identifier.setLineEdit(PrivateLineEdit(self.copy))
        self.identifier.lineEdit().scramble = LineReveal(self.identifier.lineEdit())
        self.identifier.setInsertPolicy(StyledComboBox.InsertPolicy.NoInsert)
        self.identifier.setSizeAdjustPolicy(StyledComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        identifiers = QHBoxLayout()
        identifiers.addWidget(self.identifier, 1)
        for adding, title in ((True, SAVE_LOGIN), (False, REMOVE_LOGIN)):
            button = add_button(identifiers, title, lambda _, save=adding: self.change_identifier(save))
            button.setToolTip(f"{title} login in the vault suggestion list")
            button.setAccessibleName(f"{title} login suggestion")
        form.addRow(LOGIN_TITLE, identifiers)

    def build_version(self, layout):
        self.version = StyledSpinBox()
        self.version.setRange(*engine.LIMITS["version"])
        self.version.setAccessibleName(VERSION_TITLE)
        row = QHBoxLayout()
        row.addWidget(QLabel(VERSION_TITLE))
        row.addWidget(self.version, 1)
        self.legacy_version_label = QLabel()
        self.legacy_version_label.setWordWrap(True)
        row.addWidget(self.legacy_version_label, 1)
        self.change_version_button = add_button(row, CHANGE_VERSION, self.change_version)
        layout.insertLayout(0, row)

    def build_password(self, layout):
        self.key_controls = QWidget()
        keys = QVBoxLayout(self.key_controls)
        keys.setContentsMargins(*TOKENS["no_margins"])
        keys.setSpacing(TOKENS["form_spacing"])
        key_row = QHBoxLayout()
        key_row.addWidget(QLabel(KEY_TITLE))
        self.key2 = SecretField(copy=self.copy)
        self.key2.entry.setAccessibleName(KEY_TITLE)
        key_row.addWidget(self.key2, 1)
        keys.addLayout(key_row)
        options = QHBoxLayout()
        self.remember = QCheckBox(REMEMBER_TITLE)
        options.addWidget(self.remember)
        options.addStretch()
        self.fingerprint = QLabel()
        self.fingerprint.setProperty("mono", True)
        self.fingerprint.setProperty("badge", True)
        options.addWidget(self.fingerprint)
        keys.addLayout(options)
        layout.addWidget(self.key_controls)
        output = QHBoxLayout()
        output.addWidget(QLabel(PASSWORD_TITLE))
        self.password = EntryPassword(self.copy)
        output.addWidget(self.password, 1)
        self.copy_password = add_button(output, COPY, self.copy_preview)
        self.copy_password.setAccessibleName(COPY_PASSWORD)
        layout.addLayout(output)

    def show_entry(self, has_account):
        self.back.setText(BACK if has_account else CANCEL)
        self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().minimum())

    def reveal_details(self):
        delay = remaining_page_fade(self)
        for entry in (self.label, self.identifier.lineEdit()):
            if not entry.hasFocus():
                entry.scramble.play(delay=delay)
        self.extra.reveal(delay)

    def hideEvent(self, event):
        self.pending_generation = None
        super().hideEvent(event)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Wheel and not watched.hasFocus():
            event.ignore()
            return True
        return super().eventFilter(watched, event)

    def form_changed(self):
        if not self.loading:
            self.pending_generation = None
            self.update_actions()
            self.changed.emit()

    def update_actions(self):
        manual = self.generator.manual
        if self.password.manual != manual:
            self.key2.conceal()
        self.key_controls.setVisible(not manual)
        self.generate_button.setVisible(not manual)
        self.password.show_recipe(self.params())
        matching = self.password.usable()
        can_generate = not manual and self.generator.valid and bool(self.key2.entry.text())
        self.copy_password.setEnabled(matching)
        self.generate_button.setEnabled(can_generate)
        self.primary.setText(SAVE_ENTRY if manual or matching else GENERATE_AND_SAVE)
        self.primary.setEnabled(matching or can_generate)

    def copy_preview(self):
        if self.password.usable():
            self.copy(self.password.entry.text())

    def snapshot(self):
        return self.params(), self.extra.custom_fields(), self.password.snapshot(), self.extra.note.vault_text()

    def remembered_key(self):
        return self.key2.entry.text() if self.remember.isChecked() else ""

    def key_changed(self, text):
        self.fingerprint.setText(f"{FINGERPRINT_TITLE}  {engine.fingerprint(text)}")
        self.password.invalidate_generated()
        self.form_changed()

    def draft(self):
        return self.snapshot() != self.baseline

    def refresh_identifiers(self, text):
        with QSignalBlocker(self.identifier):
            self.identifier.clear()
            self.identifier.addItems(self.identifiers)
            self.identifier.setEditText(text)

    def load(self, account):
        self.loading = True
        self.pending_generation = None
        self.key2.conceal()
        self.label.setText(account["label"] if account else "")
        self.refresh_identifiers(account["identifier"] if account else "")
        self.stored_version = account["version"] if account else None
        self.load_version(self.stored_version or self.version.minimum())
        self.generator.load(account["mode"] if account else "password", account["config"] if account else {},
                            reset_modes=True)
        self.extra.load(account)
        generated = account and not self.generator.manual
        self.stored_derivation = account.get(engine.DERIVATION_FIELD) if generated else engine.FRAMED_DERIVATION
        self.password.load(account, self.params())
        self.update_actions()
        self.baseline = self.snapshot()
        self.loading = False

    def params(self):
        mode, config = self.generator.settings()
        return {
            "label": self.label.text(),
            "identifier": self.identifier.currentText(),
            "version": self.legacy_version or self.version.value(),
            "mode": mode,
            "config": config,
        }

    def load_version(self, version):
        is_legacy = version > self.version.maximum()
        self.legacy_version = version if is_legacy else None
        self.version.setValue(min(version, self.version.maximum()))
        self.version.setVisible(not is_legacy)
        self.legacy_version_label.setText(str(version) if is_legacy else "")
        self.legacy_version_label.setVisible(is_legacy)
        self.change_version_button.setVisible(is_legacy)

    def change_version(self):
        self.load_version(self.version.maximum())
        self.version.setFocus()
        self.form_changed()
        self.message.emit("", "info")

    def change_identifier(self, adding):
        identifier = self.identifier.currentText()
        identifiers = self.identifiers
        if adding and identifier.strip() and identifier not in identifiers:
            identifiers.append(identifier)
        elif not adding and identifier in identifiers:
            identifiers.remove(identifier)
        else:
            self.message.emit("Enter a new identifier to save, or select a saved identifier to remove.", "warning")
            return
        self.refresh_identifiers(identifier)
        self.vault_changed.emit()
        self.message.emit("Identifier list updated.", "success")

    def derivation(self, params):
        return self.stored_derivation if params["version"] == self.stored_version else engine.FRAMED_DERIVATION

    def generate(self, *, save=False):
        if self.loading or self.generator.manual or not self.generator.valid or not self.key2.entry.text():
            return
        params = self.params()
        key2 = self.key2.entry.text()
        derivation = self.derivation(params) or engine.LEGACY_DERIVATION
        self.pending_generation = request = object()

        def generated(password):
            if self.pending_generation is not request:
                return
            self.pending_generation = None
            self.password.set_generated(password, params)
            self.form_changed()
            if save:
                self.save_entry()
            else:
                self.message.emit("Password generated. Use Save Entry to keep it.", "success")

        self.run_task("Generating password…",
                      lambda: engine.generate_secret(key2, **params, derivation=derivation), generated)

    def submit(self):
        if self.generator.manual or self.password.usable():
            self.save_entry()
        else:
            self.generate(save=True)

    def save_entry(self):
        if self.loading or not self.password.usable():
            return
        params = self.params()
        derivation = self.derivation(params)
        if not self.generator.manual and derivation is not None:
            params[engine.DERIVATION_FIELD] = derivation
        self.entry_ready.emit({
            **params, "config": self.generator.config_extras | params["config"],
            "custom_fields": self.extra.custom_fields(), "password": self.password.entry.text(),
            "note": self.extra.note.vault_text(),
        })

    def dispose(self):
        self.loading = True
        self.pending_generation = None
        self.key2.reset()
        self.remember.setChecked(False)
        self.password.clear()
        self.label.setText("")
        self.load_version(self.version.minimum())
        self.identifier.clear()
        self.identifier.lineEdit().setText("")
        self.extra.load(None)
        self.generator.dispose()
        self.baseline = None
        self.copy_password.setEnabled(False)
