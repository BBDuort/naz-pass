import json
import math


class VaultError(ValueError):
    pass


class _JsonFloat(float):
    def __new__(cls, token):
        value = super().__new__(cls, token)
        value.token = token
        return value

    def __getnewargs__(self):
        return (self.token,)


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise VaultError("Duplicate JSON field in vault.")
    return result


def _invalid_json_constant(_value):
    raise VaultError("Invalid or damaged vault file.")


def parse_json(contents):
    return json.loads(contents.decode("utf-8"), object_pairs_hook=_unique_object,
                      parse_float=_JsonFloat, parse_constant=_invalid_json_constant)


def _text(value):
    if not isinstance(value, str):
        raise VaultError("Invalid text field in vault.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise VaultError("Invalid UTF-8 text in vault.") from None


def validate_json(value):
    if isinstance(value, dict):
        for key, item in value.items():
            _text(key)
            validate_json(item)
    elif isinstance(value, list):
        for item in value:
            validate_json(item)
    elif isinstance(value, str):
        _text(value)
    elif value is None or type(value) in (bool, int):
        return
    elif isinstance(value, _JsonFloat):
        if type(json.loads(value.token, parse_constant=_invalid_json_constant)) is not float:
            raise VaultError("Invalid JSON number in vault.")
    elif not isinstance(value, float) or not math.isfinite(value):
        raise VaultError("Invalid JSON value in vault.")


def _compact(value):
    if isinstance(value, dict):
        return "{" + ",".join(f"{_compact(key)}:{_compact(item)}" for key, item in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(map(_compact, value)) + "]"
    if isinstance(value, _JsonFloat):
        return value.token
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def encode_json(value):
    return _compact(value).encode("utf-8")
