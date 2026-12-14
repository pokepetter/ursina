"""Compatibility import for the standalone mobile port helper.

The implementation lives at the repository root so it can also be shipped
beside ursina_mobile.py for projects using an older PyPI release.
"""

from ursina_mobile_port import auto_port

__all__ = ['auto_port']
