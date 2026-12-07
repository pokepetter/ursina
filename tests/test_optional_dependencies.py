import subprocess
import sys
import textwrap


def _run(code):
    return subprocess.run([sys.executable, '-c', textwrap.dedent(code)], capture_output=True, text=True, timeout=120)


def test_import_without_optional_dependencies():
    """ursina should be importable when pyperclip and screeninfo are not available (e.g. on Android)."""
    result = _run("""
        import sys
        sys.modules['pyperclip'] = None     # makes `import pyperclip` raise ImportError
        sys.modules['screeninfo'] = None
        import ursina
        from ursina.prefabs.text_field import TextField
        from ursina import window
        assert window.get_monitors() == [] if hasattr(window, 'get_monitors') else True
        print('ok')
    """)
    assert result.returncode == 0 and 'ok' in result.stdout, result.stderr[-2000:]


def test_text_field_clipboard_fallback():
    """copy/paste inside the app keeps working without a system clipboard."""
    result = _run("""
        import sys
        sys.modules['pyperclip'] = None
        from ursina.prefabs import text_field
        text_field._clipboard_copy('hello')
        assert text_field._clipboard_paste() == 'hello'
        print('ok')
    """)
    assert result.returncode == 0 and 'ok' in result.stdout, result.stderr[-2000:]


if __name__ == '__main__':
    test_import_without_optional_dependencies()
    test_text_field_clipboard_fallback()
    print('passed')
