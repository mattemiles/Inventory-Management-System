import unittest
from rendering import configure_rendering

class RenderingTests(unittest.TestCase):
    def test_normal_graphics_preserves_existing_settings(self):
        settings = {'QTWEBENGINE_CHROMIUM_FLAGS': '--lang=en-US', 'QT_QUICK_BACKEND': 'opengl'}
        original = dict(settings)
        configure_rendering(False, settings)
        self.assertEqual(settings, original)

    def test_compatibility_mode_changes_rendering_without_disabling_sandbox(self):
        settings = {'QTWEBENGINE_CHROMIUM_FLAGS': '--lang=en-US'}
        configure_rendering(True, settings)
        configure_rendering(True, settings)
        self.assertEqual(settings['QTWEBENGINE_CHROMIUM_FLAGS'].split().count('--disable-gpu'), 1)
        self.assertIn('--lang=en-US', settings['QTWEBENGINE_CHROMIUM_FLAGS'])
        self.assertNotIn('--no-sandbox', settings['QTWEBENGINE_CHROMIUM_FLAGS'])
        self.assertNotIn('QTWEBENGINE_DISABLE_SANDBOX', settings)
        self.assertEqual(settings['QT_QUICK_BACKEND'], 'software')
