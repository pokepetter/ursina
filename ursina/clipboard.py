"""A small, shared clipboard wrapper with an in-app fallback.

System clipboard support is optional. When it is unavailable (for example on
headless Linux or Android setups without a clipboard bridge), copy and paste
continue to work inside the Ursina application.
"""
try:
    import pyperclip
except ImportError:
    pyperclip = None


_internal_clipboard = ''
_use_internal_clipboard = pyperclip is None


def copy(text):
    """Copy text to the system clipboard when available, otherwise internally."""
    global _internal_clipboard, _use_internal_clipboard
    _internal_clipboard = text

    if pyperclip is None:
        _use_internal_clipboard = True
        return

    try:
        pyperclip.copy(text)
    except Exception:
        _use_internal_clipboard = True
    else:
        _use_internal_clipboard = False


def paste():
    """Return clipboard text, falling back to the in-app clipboard on errors."""
    global _use_internal_clipboard

    if pyperclip is None or _use_internal_clipboard:
        return _internal_clipboard

    try:
        return pyperclip.paste()
    except Exception:
        _use_internal_clipboard = True
        return _internal_clipboard
