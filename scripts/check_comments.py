import ast
import re
import sys
import tokenize
from io import StringIO
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SOURCE_TREES = ("pc", "spec", "scripts", "android/app/src")
IGNORED = {".venv", "build", "app", "apps", ".gradle", ".pytest_cache", "__pycache__"}
DOCSTRING_OWNERS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
FIRST_LINE = 1

CODE = re.compile(r'''//|/\*|"""|"|'(?:\\.|[^'\\])+'|`[^`]*`|[{}]''')
STRING = re.compile(r'\\.|"|\$\{')
RAW_STRING = re.compile(r'"""+|\$\{')
BLOCK = re.compile(r'/\*|\*/')


def scan_error(error):
    sys.exit(f"Cannot scan project files: {error}")


def project_files():
    yield ROOT / "build_apps.py"
    for tree in SOURCE_TREES:
        for directory, folders, files in (ROOT / tree).walk(on_error=scan_error):
            folders[:] = sorted(folder for folder in folders if folder not in IGNORED)
            for name in sorted(files):
                if name.endswith((".py", ".kt")):
                    yield directory / name


def python_violations(source):
    for token in tokenize.generate_tokens(StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            yield token.start[0], "Python comment"
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, DOCSTRING_OWNERS) and ast.get_docstring(node, clean=False) is not None:
            yield node.body[0].lineno, "Python docstring"


def kotlin_violations(source):
    contexts = []
    for number, line in enumerate(StringIO(source), start=FIRST_LINE):
        position = 0
        while True:
            context = contexts[-1] if contexts else CODE
            match = context.search(line, position)
            if not match:
                break
            position = match.end()
            token = match.group()
            if context is BLOCK:
                if token == "*/":
                    contexts.pop()
                else:
                    contexts.append(BLOCK)
            elif context is STRING or context is RAW_STRING:
                if token.startswith('"'):
                    contexts.pop()
                elif token == '${':
                    contexts.append(CODE)
            elif token == "//":
                yield number, "Kotlin line comment"
                break
            elif token == "/*":
                yield number, "Kotlin block comment"
                contexts.append(BLOCK)
            elif token == '"""':
                contexts.append(RAW_STRING)
            elif token == '"':
                contexts.append(STRING)
            elif token == "{":
                contexts.append(CODE)
            elif token == "}" and contexts:
                contexts.pop()


def check_file(path):
    try:
        if path.suffix == ".py":
            with tokenize.open(path) as stream:
                yield from python_violations(stream.read())
        else:
            yield from kotlin_violations(path.read_text(encoding="utf-8"))
    except SyntaxError as error:
        yield error.lineno or FIRST_LINE, error.msg
    except tokenize.TokenError as error:
        message, (line, _) = error.args
        yield line, message
    except (OSError, UnicodeError) as error:
        yield FIRST_LINE, str(error)


def main():
    checked = violations = 0
    for path in project_files():
        checked += 1
        for line, message in sorted(check_file(path)):
            print(f"{path.relative_to(ROOT).as_posix()}:{line}: {message}", file=sys.stderr)
            violations += 1
    print(f"{checked} files checked, {violations} violations")
    return bool(violations)


if __name__ == "__main__":
    sys.exit(main())
