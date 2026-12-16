from PyQt6.QtCore import QSignalBlocker

from . import engine
from .widgets import SecretField


PASSWORD_TITLE = "Password"
MANUAL_HINT = "Type or paste a password"
GENERATED_HINT = "Generate to preview"


def effective_recipe(params):
    if params["mode"] != "password":
        return params
    config = params["config"]
    inactive = {f"min_{pool}" for pool in engine.POOLS if not config[pool]}
    return {**params, "config": {name: value for name, value in config.items() if name not in inactive}}


class EntryPassword(SecretField):
    def __init__(self, copy):
        super().__init__(readonly=True, copy=copy, can_copy=self.usable)
        self.entry.setAccessibleName(PASSWORD_TITLE)
        self.clear()

    def clear(self):
        self.invalidate_generated()
        self.manual_text = ""
        self.manual = False
        self.entry.setReadOnly(True)
        self.entry.setPlaceholderText(GENERATED_HINT)
        self.reset()

    def load(self, account, params):
        self.clear()
        if account:
            if account["mode"] == engine.MANUAL:
                self.manual_text = account["password"]
            else:
                self.set_generated(account["password"], params, preview=False)
        self.show_recipe(params)

    def set_generated(self, password, params, *, preview=True):
        self.preview = preview
        self.generated_for = effective_recipe(params)
        self.generated_text = password
        self.conceal()

    def invalidate_generated(self):
        self.preview = False
        self.generated_for = None
        self.generated_text = ""

    def show_recipe(self, params):
        manual = params["mode"] == engine.MANUAL
        if self.manual and not manual:
            self.manual_text = self.entry.text()
        switched = self.manual != manual
        if switched:
            self.manual = manual
            self.entry.setReadOnly(not manual)
            self.entry.setPlaceholderText(MANUAL_HINT if manual else GENERATED_HINT)
        if manual and not switched:
            return False
        text = self.manual_text
        if not manual:
            text = self.generated_text if self.generated_for == effective_recipe(params) else ""
        changed = switched or text != self.entry.text()
        if changed:
            with QSignalBlocker(self.entry):
                self.conceal()
                self.entry.setText(text)
        return changed

    def snapshot(self):
        return self.entry.text() if self.manual else self.manual_text, self.generated_text

    def usable(self):
        text = self.entry.text()
        if not self.manual:
            return bool(text) and text == self.generated_text
        try:
            return bool(text.encode("utf-8"))
        except UnicodeEncodeError:
            return False
