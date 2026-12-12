"""Configure the documented Qt software fallback before a GUI is created."""
import os

def configure_rendering(software, environment=None):
    environment = os.environ if environment is None else environment
    if not software:
        return
    flags = environment.get('QTWEBENGINE_CHROMIUM_FLAGS', '')
    if '--disable-gpu' not in flags.split():
        environment['QTWEBENGINE_CHROMIUM_FLAGS'] = (flags + ' --disable-gpu').strip()
    environment['QT_QUICK_BACKEND'] = 'software'
