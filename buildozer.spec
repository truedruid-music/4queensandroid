[app]

# The title on the launcher and in the task switcher.
title = 4Queens

# org.queens.queens4 is the application id Android shows in settings.
# A package part must not start with a digit, so the domain is org.queens.
package.name = queens4
package.domain = org.queens

source.dir = .
source.include_exts = py,png,jpg,jpeg,ttf,xml,json,ini,wav,mp3

# Everything else stays in the repo but does not go on the phone.
source.exclude_dirs = tests,tools,__pycache__,engine/__pycache__,engine/net/__pycache__
source.exclude_patterns = _shot*.png,*.md,*.spec.bak,.gitignore,*.pyc,*.backup*

version = 0.1.18

# Kivy 2.3 is the last line that still supports OpenGL ES 2.0 cleanly, which is
# what a 2020 phone gives us. lxml is not built: its C code fails against the
# Python 3.14 the packer now uses. app/xmlcompat.py covers the calls the rules
# make, so the build has no native XML dependency.
requirements = python3,kivy==2.3.0,requests,websockets,openssl

# Pin the Android packer. Newer releases build Python 3.14, and Kivy 2.3.0's C
# code does not compile against it ("call to undeclared function
# '_PyInterpreterState_GetConfig'"). This release builds Python 3.11.5, which
# Kivy 2.3.0 is made for. Buildozer reads this key from the [app] section.
p4a.branch = v2024.01.21

orientation = portrait
fullscreen = 0

# Loading screen: the Classical Sages logo on the app's dark colour.
presplash.filename = %(source.dir)s/assets/presplash.jpg

# Launcher icon: the 4Q mark.
icon.filename = %(source.dir)s/assets/icon.png

# Plan D9: Android 7 minimum, target the current API level.
android.api = 36
android.minapi = 24
# The CI job installs the SDK parts itself (see .github/workflows/android.yml),
# because buildozer always chases the newest build-tools, and the newest one in
# Google's index (38.0.0rc1) cannot be downloaded.
android.skip_update = True
android.archs = arm64-v8a, armeabi-v7a
android.permissions = INTERNET, VIBRATE
android.presplash_color = #12100f
android.allow_backup = True

# The CI runner has no interactive prompt to accept the SDK licences.
android.accept_sdk_license = True

# Keep the window dark before the first frame is drawn.
android.entrypoint = org.kivy.android.PythonActivity

[buildozer]
log_level = 2
warn_on_root = 1
