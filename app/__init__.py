"""The phone app package.

The rules import lxml. The Android build does not ship it, because its C code
does not compile against the Python version the packer uses. Install the
stand-in here, before any rule module loads on the phone.
"""

from app import xmlcompat

xmlcompat.install()
