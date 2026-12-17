from PyQt6.QtCore import QSignalBlocker, pyqtSignal
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget

from . import engine
from .theme import TOKENS
from .widgets import SecretField, StyledComboBox, editor_row


SOURCE_TITLE = "Key 2 Source"
KEY_TITLE = "Key 2"
FINGERPRINT_TITLE = "Fingerprint"
CUSTOM = "custom"
SESSION = "session"
CUSTOM_TITLE = "Custom for this account"
SESSION_TITLE = "Enter manually (not saved)"
DETACHED_TITLE = "Detached profile"
CUSTOM_DETAIL = "Custom"
SESSION_DETAIL = "Manual / Unsaved"
INVALID_KEY = "Invalid key text"


def same_profile_id(left, right):
    if not left or not right:
        return False
    if left in (CUSTOM, SESSION) or right in (CUSTOM, SESSION):
        return left == right
    return left.lower() == right.lower()


def find_profile(profiles, profile_id):
    if not profile_id or profile_id in (CUSTOM, SESSION):
        return None
    target = profile_id.lower()
    return next((profile for profile in profiles if profile["id"].lower() == target), None)


def safe_fingerprint(key):
    try:
        return engine.fingerprint(key)
    except engine.VaultError:
        return INVALID_KEY


def source_name(account, profiles):
    if account.get("custom_key2"):
        return CUSTOM_DETAIL
    profile_id = account.get("key2_profile_id")
    if not profile_id:
        return SESSION_DETAIL
    profile = find_profile(profiles, profile_id)
    return profile["name"] if profile else DETACHED_TITLE


class FingerprintBadge(QLabel):
    def __init__(self):
        super().__init__()
        self.setProperty("mono", True)
        self.setProperty("badge", True)
        self.show_key("")

    def show_key(self, key):
        self.setText(f"{FINGERPRINT_TITLE}  {safe_fingerprint(key)}")


class Key2Source(QWidget):
    changed = pyqtSignal()

    def __init__(self, profiles, copy):
        super().__init__()
        self.profiles = profiles
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["no_margins"])
        layout.setSpacing(TOKENS["form_spacing"])
        row, _ = editor_row(layout, SOURCE_TITLE)
        self.selector = StyledComboBox()
        self.selector.setAccessibleName(SOURCE_TITLE)
        self.selector.setSizeAdjustPolicy(StyledComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        row.addWidget(self.selector, 1)
        self.fingerprint = FingerprintBadge()
        row.addWidget(self.fingerprint)
        key_row, self.key_label = editor_row(layout, KEY_TITLE)
        self.custom = SecretField(copy=copy)
        self.session = SecretField(copy=copy)
        for field, title in ((self.custom, CUSTOM_TITLE), (self.session, SESSION_TITLE)):
            field.entry.setAccessibleName(f"{KEY_TITLE} · {title}")
            field.entry.setPlaceholderText(KEY_TITLE)
            field.entry.textChanged.connect(self.input_changed)
            key_row.addWidget(field, 1)
        self.selector.currentIndexChanged.connect(self.source_changed)

    def default_source(self):
        profile = find_profile(self.profiles, engine.DEFAULT_KEY2_PROFILE_ID) or next(iter(self.profiles), None)
        return profile["id"] if profile else SESSION

    def load(self, account):
        self.reset()
        self.new_account = account is None
        if self.new_account:
            source = self.default_source()
        elif account.get("custom_key2"):
            source = CUSTOM
            with QSignalBlocker(self.custom.entry):
                self.custom.entry.setText(account["custom_key2"])
        else:
            source = account.get("key2_profile_id") or SESSION
            profile = find_profile(self.profiles, source)
            if profile:
                source = profile["id"]
            elif source != SESSION:
                self.detached = source
        self.populate(source)
        self.baseline = self.snapshot()

    def populate(self, source):
        profile = find_profile(self.profiles, source)
        if profile is not None:
            source = profile["id"]
        with QSignalBlocker(self.selector):
            self.selector.clear()
            for profile in self.profiles:
                self.selector.addItem(profile["name"], profile["id"])
            self.selector.addItem(CUSTOM_TITLE, CUSTOM)
            self.selector.addItem(SESSION_TITLE, SESSION)
            if self.detached:
                self.selector.addItem(DETACHED_TITLE, self.detached)
            self.selector.setCurrentIndex(self.selector.findData(source))
        self.display()

    def refresh(self, profile_id, key_changed):
        source = self.selector.currentData()
        selected = same_profile_id(source, profile_id)
        removed = find_profile(self.profiles, profile_id) is None
        fallback = self.default_source() if self.new_account else SESSION
        if removed and self.baseline is not None and same_profile_id(self.baseline[0], profile_id):
            self.baseline = (fallback, "")
        if selected and removed:
            source = fallback
        elif self.new_account and source == SESSION and not self.draft() and self.profiles:
            source = fallback
            self.baseline = (source, "")
        self.populate(source)
        return selected and (key_changed or removed)

    def resolved(self):
        source = self.selector.currentData()
        if source is None:
            return ""
        if source == CUSTOM:
            return self.custom.entry.text()
        if source == SESSION:
            return self.session.entry.text()
        profile = find_profile(self.profiles, source)
        return profile["key"] if profile else ""

    def fields(self):
        source = self.selector.currentData()
        if source == CUSTOM:
            key = self.custom.entry.text()
            return {"custom_key2": key} if key else {}
        if source == SESSION:
            return {}
        return {"key2_profile_id": source}

    def snapshot(self):
        source = self.selector.currentData()
        return source, self.resolved() if source in (CUSTOM, SESSION) else ""

    def draft(self):
        return self.snapshot() != self.baseline

    def input_changed(self):
        self.fingerprint.show_key(self.resolved())
        self.changed.emit()

    def source_changed(self):
        self.display()
        self.changed.emit()

    def display(self):
        self.conceal()
        source = self.selector.currentData()
        self.key_label.setVisible(source in (CUSTOM, SESSION))
        self.custom.setVisible(source == CUSTOM)
        self.session.setVisible(source == SESSION)
        self.fingerprint.show_key(self.resolved())

    def conceal(self):
        self.custom.conceal()
        self.session.conceal()

    def reset(self):
        self.baseline = None
        self.detached = None
        with QSignalBlocker(self.selector), QSignalBlocker(self.custom.entry), QSignalBlocker(self.session.entry):
            self.selector.clear()
            self.custom.reset()
            self.session.reset()
        self.fingerprint.clear()
