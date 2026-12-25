import subprocess
import sys
import textwrap


def _run(code):
    return subprocess.run([sys.executable, '-c', textwrap.dedent(code)], capture_output=True, text=True, timeout=120)


def test_import_without_optional_dependencies():
    """ursina should import when pyperclip is unavailable."""
    result = _run("""
        import sys
        sys.modules['pyperclip'] = None
        sys.modules['screeninfo'] = None
        import ursina
        from ursina import clipboard, window
        from ursina.prefabs.text_field import TextField
        assert window.get_monitors() == [] if hasattr(window, 'get_monitors') else True
        clipboard.copy('hello')
        assert clipboard.paste() == 'hello'
        print('ok')
    """)
    assert result.returncode == 0 and 'ok' in result.stdout, result.stderr[-2000:]


def test_clipboard_fallback_when_system_clipboard_is_unavailable():
    result = _run("""
        import sys
        import types

        pyperclip = types.ModuleType('pyperclip')
        def unavailable(*args, **kwargs):
            raise RuntimeError('clipboard mechanism unavailable')
        pyperclip.copy = unavailable
        pyperclip.paste = unavailable
        sys.modules['pyperclip'] = pyperclip

        from ursina import clipboard
        clipboard.copy('hello')
        assert clipboard.paste() == 'hello'
        print('ok')
    """)
    assert result.returncode == 0 and 'ok' in result.stdout, result.stderr[-2000:]


if __name__ == '__main__':
    test_import_without_optional_dependencies()
    test_clipboard_fallback_when_system_clipboard_is_unavailable()
    print('passed')
