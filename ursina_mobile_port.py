"""Conservative source-code helpers for preparing an Ursina project for touch input.

This module only edits Python files when explicitly requested through
``ursina.mobile.auto_port``. It creates backups and supports dry runs.
The transformation is intentionally limited: it can replace ``mouse.velocity``
with the touch-aware helper and add inferred virtual keys after ``Ursina()``.
It does not attempt to rewrite platform-specific APIs or guarantee that an
arbitrary desktop game will work on Android.
"""

import ast
import os
import shutil
import stat
import tempfile


_SKIP_DIRS = {
    '.git', '.venv', 'venv', '__pycache__', '.pytest_cache', '.mypy_cache',
    '.ruff_cache', '.tox', 'build', 'dist', '.port_backup',
}
_KEY_ORDER = [
    'escape', 'enter', 'space', 'shift', 'control', 'alt', 'right mouse',
    'tab', 'backspace', 'up arrow', 'down arrow', 'left arrow', 'right arrow',
]
_SKIP_KEYS = ('gamepad', 'scroll', 'touch', 'left mouse', 'middle mouse')


def _python_files(root):
    for current, dirs, filenames in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
        for filename in sorted(filenames):
            if filename.endswith('.py') and filename not in ('mobile_port.py', 'ursina_mobile.py', 'ursina_mobile_port.py'):
                yield os.path.join(current, filename)


def _find_entry(root, entry=None):
    if entry:
        candidate = entry if os.path.isabs(entry) else os.path.join(root, entry)
        if not os.path.isfile(candidate):
            raise FileNotFoundError(f'Entry file not found: {entry}')
        return os.path.normpath(candidate)

    main = os.path.join(root, 'main.py')
    if os.path.isfile(main):
        return os.path.normpath(main)

    for path in _python_files(root):
        if os.path.basename(path) in ('mobile_port.py', 'ursina_mobile.py'):
            continue
        try:
            tree = ast.parse(_read(path))
        except (OSError, SyntaxError, UnicodeError):
            continue
        if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'Ursina'
               for n in ast.walk(tree)):
            return os.path.normpath(path)
    raise FileNotFoundError('Could not find the game entry point; pass entry="main.py".')


def _read(path):
    with open(path, encoding='utf-8') as stream:
        return stream.read()


def _normal_key(value):
    if not isinstance(value, str) or not value or any(part in value for part in _SKIP_KEYS):
        return None
    if value.startswith('right mouse'):
        return 'right mouse'
    if 'mouse' in value:
        return None
    for suffix in (' up', ' hold', ' double'):
        if value.endswith(suffix):
            value = value[:-len(suffix)]
    if not value.isascii():
        return None
    if len(value) == 1 and value.isalpha():
        value = value.lower()
    if value in _KEY_ORDER or len(value) == 1 or (value.startswith('f') and value[1:].isdigit()):
        return value
    return None


def _literal_strings(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return [value for item in node.elts for value in _literal_strings(item)]
    return []


def _detect_keys(root, exclude_wasd=False):
    found = set()
    for path in _python_files(root):
        try:
            tree = ast.parse(_read(path))
        except (OSError, SyntaxError, UnicodeError):
            continue
        for node in ast.walk(tree):
            values = []
            if isinstance(node, ast.Compare):
                is_key = ((isinstance(node.left, ast.Name) and node.left.id in ('key', 'keys')) or
                          any(isinstance(item, ast.Name) and item.id in ('key', 'keys') for item in node.comparators))
                if is_key:
                    values.extend(_literal_strings(node.left))
                    for item in node.comparators:
                        values.extend(_literal_strings(item))
            elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == 'held_keys':
                values.extend(_literal_strings(node.slice))
            found.update(key for value in values if (key := _normal_key(value)))

    if exclude_wasd:
        found.difference_update('wasd')
    return sorted(found, key=lambda key: (
        (0, _KEY_ORDER.index(key), '') if key in _KEY_ORDER else
        (1, 0, key) if key.isdigit() else (2, 0, key)
    ))[:24]


def _insert_import(tree, lines):
    if any(isinstance(node, ast.ImportFrom) and node.module == 'ursina' and
           any(alias.name == 'mobile' and alias.asname == '_ursina_mobile' for alias in node.names)
           for node in tree.body):
        return lines

    insert_after = 0
    if tree.body and isinstance(tree.body[0], ast.Expr) and isinstance(tree.body[0].value, (ast.Str, ast.Constant)):
        if isinstance(tree.body[0].value, ast.Constant) and isinstance(tree.body[0].value.value, str):
            insert_after = tree.body[0].end_lineno
        elif isinstance(tree.body[0].value, ast.Str):
            insert_after = tree.body[0].end_lineno
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == '__future__':
            insert_after = max(insert_after, node.end_lineno)
    if insert_after and not lines[insert_after - 1].endswith(('\n', '\r')):
        lines[insert_after - 1] += '\n'
    lines.insert(insert_after, 'from ursina import mobile as _ursina_mobile\n')
    return lines


def _transform(source, is_entry, keys, add_touch_controls):
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return source, [f'skipped: syntax error on line {error.lineno}']

    lines = source.splitlines(keepends=True)
    edits = []
    notes = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Attribute) and node.attr == 'velocity' and
                isinstance(node.value, ast.Name) and node.value.id == 'mouse'):
            start = (node.lineno - 1, node.col_offset)
            end = (node.end_lineno - 1, node.end_col_offset)
            edits.append((start, end, '_ursina_mobile.mouse_velocity()'))

    if edits:
        # AST column offsets are UTF-8 byte offsets, not character offsets.
        encoded = source.encode('utf-8')
        offsets = []
        total = 0
        for line in lines:
            offsets.append(total)
            total += len(line.encode('utf-8'))
        for (sl, sc), (el, ec), value in sorted(edits, key=lambda item: (item[0], item[1]), reverse=True):
            start = offsets[sl] + sc
            end = offsets[el] + ec
            encoded = encoded[:start] + value.encode('utf-8') + encoded[end:]
        source = encoded.decode('utf-8')
        notes.append(f'replaced mouse.velocity ({len(edits)})')
        tree = ast.parse(source)
        lines = source.splitlines(keepends=True)

    if is_entry:
        has_keys = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'virtual_keys'
                       for n in ast.walk(tree))
        has_touch = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'touch_controls'
                        for n in ast.walk(tree))
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and
                 isinstance(n.func, ast.Name) and n.func.id == 'Ursina']
        if calls and ((keys and not has_keys) or (add_touch_controls and not has_touch)):
            call = min(calls, key=lambda item: (item.lineno, item.col_offset))
            call_line = lines[call.lineno - 1]
            indent = call_line[:len(call_line) - len(call_line.lstrip(' \\t'))]
            additions = []
            if keys and not has_keys:
                additions.append(f'{indent}_ursina_mobile.virtual_keys({keys!r})')
                notes.append('added virtual_keys() after Ursina()')
            if add_touch_controls and not has_touch:
                additions.append(f'{indent}_ursina_mobile.touch_controls()')
                notes.append('added touch_controls() after Ursina()')
            insert_at = call.end_lineno
            if insert_at and not lines[insert_at - 1].endswith(('\n', '\r')):
                lines[insert_at - 1] += '\n'
            lines[insert_at:insert_at] = [line + '\n' for line in additions]
        elif not calls:
            notes.append('entry point has no Ursina() call; controls were not inserted')

    changed = ''.join(lines) != source
    if changed or '_ursina_mobile.' in source:
        tree = ast.parse(''.join(lines))
        lines = _insert_import(tree, lines)
    result = ''.join(lines)
    ast.parse(result)
    return result, notes


def auto_port(project='.', entry=None, *, touch_controls=False, virtual_keys=False,
              keys=None, dry_run=False, backup=True):
    """Prepare a project for touch input and return a change report.

    ``entry`` is the game script containing ``Ursina()`` (auto-detected when
    omitted). Virtual keyboard buttons are opt-in; set ``virtual_keys=True``
    to add them. Pass ``keys`` to use a precomputed key list; otherwise keys
    are inferred from the project. Files are backed up under ``.port_backup``.
    Set ``dry_run=True`` to inspect the proposed file list without writing.
    This is a conservative source helper, not a universal desktop-to-Android
    converter; platform-specific code still needs manual review.
    """
    root = os.path.abspath(os.fspath(project))
    if not os.path.isdir(root):
        raise NotADirectoryError(root)
    entry_path = _find_entry(root, entry)
    if virtual_keys:
        key_list = list(keys) if keys is not None else _detect_keys(root, exclude_wasd=touch_controls)
        if any(not isinstance(key, str) or not key for key in key_list):
            raise ValueError('keys must contain non-empty strings')
    else:
        key_list = []
    changed, skipped, warnings = [], [], []

    for path in _python_files(root):
        if os.path.basename(path) in ('mobile_port.py', 'ursina_mobile.py'):
            continue
        try:
            original = _read(path)
            updated, notes = _transform(original, os.path.normpath(path) == entry_path,
                                        key_list, touch_controls)
        except (OSError, SyntaxError, UnicodeError) as error:
            skipped.append(os.path.relpath(path, root))
            warnings.append(f'{path}: {error}')
            continue

        if updated == original:
            continue
        relative = os.path.relpath(path, root)
        changed.append(relative)
        if not dry_run:
            if backup:
                backup_path = os.path.join(root, '.port_backup', relative)
                os.makedirs(os.path.dirname(backup_path), exist_ok=True)
                if not os.path.exists(backup_path):
                    shutil.copy2(path, backup_path)
            original_mode = stat.S_IMODE(os.stat(path).st_mode)
            fd, temporary = tempfile.mkstemp(prefix='.ursina-mobile-', dir=os.path.dirname(path), text=True)
            try:
                with os.fdopen(fd, 'w', encoding='utf-8', newline='') as stream:
                    stream.write(updated)
                os.chmod(temporary, original_mode)
                os.replace(temporary, path)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
        if notes:
            warnings.extend(f'{relative}: {note}' for note in notes)

    return {
        'entry': os.path.relpath(entry_path, root),
        'keys': key_list,
        'changed': changed,
        'skipped': skipped,
        'warnings': warnings,
        'dry_run': bool(dry_run),
        'backup_dir': '.port_backup' if backup else None,
    }
