# Experimental mobile input

Ursina's mobile helpers are an opt-in input layer. They do not convert a
desktop game into an Android application, rewrite project files, or provide
an Android packaging tool.

## Touch controls

The helpers create ordinary Ursina UI entities and send input through
Ursina's regular input dispatch. Enable them explicitly:

```python
from ursina import *
from ursina import mobile

app = Ursina()
mobile.enabled = True
mobile.virtual_keys(['escape', 'space', 'w', 'a', 's', 'd'])
# Alternatively:
# mobile.touch_controls()
app.run()
```

You can also set `URSINA_TOUCH=1` before starting the game. The helpers are
disabled by default, so existing desktop projects keep their current input
behavior unless they opt in.

## Multi-touch backend

`mobile.Multitouch()` is a separate, low-level experimental backend for
Linux/X11 systems with XInput 2.2 or newer. It is not a general Android touch
API and is not required for the on-screen controls above.

## Android note

This change makes selected Ursina dependencies and input helpers more
tolerant of constrained environments. It does not claim native Android
support: Panda3D still needs a working graphics/window backend for the
target device. Android runtime setup and APK packaging belong in a separate
project/tool rather than in Ursina's core package.
