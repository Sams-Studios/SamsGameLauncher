import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QMessageBox

import main


class _FinishedWorker:
    error = None
    exit_code = 0

    def deleteLater(self):
        pass


class LaunchUiStateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_collection_refresh_keeps_controls_locked_until_game_closes(self):
        with tempfile.TemporaryDirectory(prefix='ui-launch-state-', dir='tests') as temp:
            root = Path(temp)
            version = root / '7 Days To Die V3.4'
            game = version / 'Game'
            appdata = version / 'AppData'
            collections = version / 'Colecciones'
            for path in (game, appdata, collections):
                path.mkdir(parents=True)
            (collections / 'Realist').mkdir()
            (collections / 'Vanilla').mkdir()
            second = root / '7 Days To Die V3.5'
            for path in (
                second / 'Game', second / 'AppData',
                second / 'Colecciones' / 'FusionWorld',
            ):
                path.mkdir(parents=True)

            old_local_app_data = os.environ.get('LOCALAPPDATA')
            os.environ['LOCALAPPDATA'] = str(root / 'config')
            try:
                with patch.object(main, 'launcher_base_directory', return_value=root):
                    window = main.Window()
                try:
                    self.assertTrue(window.play_button.isEnabled())
                    window.worker = _FinishedWorker()
                    window._set_running(True)

                    window._refresh_collections()

                    controls = (
                        window.version_combo,
                        window.collection_combo,
                        window.appdata_button,
                        window.mods_button,
                        window.eac_checkbox,
                        window.play_button,
                    )
                    self.assertTrue(all(not control.isEnabled() for control in controls))

                    with patch.object(QMessageBox, 'information'):
                        window._launch_finished()

                    self.assertTrue(all(control.isEnabled() for control in controls))
                    window.collection_combo.setCurrentIndex(1)
                    self.assertEqual(window.current_collection().name, 'Vanilla')
                    window.version_combo.setCurrentIndex(1)
                    self.assertEqual(window.current_version().name, '7 Days To Die V3.5')
                    self.assertEqual(window.current_collection().name, 'FusionWorld')
                    self.assertTrue(window.play_button.isEnabled())
                finally:
                    window.close()
                    self.app.processEvents()
            finally:
                if old_local_app_data is None:
                    os.environ.pop('LOCALAPPDATA', None)
                else:
                    os.environ['LOCALAPPDATA'] = old_local_app_data

    def test_switching_installation_type_updates_the_controls(self):
        with tempfile.TemporaryDirectory(
            prefix='ui-installation-type-', dir='tests'
        ) as temp:
            root = Path(temp).resolve()
            version = root / '7 Days To Die Overhaul'
            game = version / 'Game'
            appdata = version / 'AppData'
            collections = version / 'Colecciones'
            for path in (
                game, appdata, collections,
                collections / 'Legacy', collections / 'Alternative',
            ):
                path.mkdir(parents=True)
            (game / '7DaysToDie.exe').touch()

            old_local_app_data = os.environ.get('LOCALAPPDATA')
            os.environ['LOCALAPPDATA'] = str(root / 'config')
            try:
                with patch.object(main, 'launcher_base_directory', return_value=root):
                    window = main.Window()
                try:
                    selected = window.current_version()
                    self.assertFalse(selected.is_overhaul)
                    self.assertTrue(window.collection_combo.isEnabled())
                    self.assertEqual(window.mods_button.text(), 'Abrir Mods')
                    self.assertTrue(window.eac_checkbox.isEnabled())
                    window.collection_combo.setCurrentText('Alternative')

                    selected.installation_type = 'OVERHAUL'
                    selected.eac = True
                    window._refresh_collections()

                    self.assertEqual(window.collection_combo.currentText(), 'No aplicable')
                    self.assertFalse(window.collection_combo.isEnabled())
                    self.assertEqual(window.mods_button.text(), 'Abrir Juego')
                    self.assertFalse(window.eac_checkbox.isEnabled())
                    self.assertFalse(window.eac_checkbox.isChecked())
                    self.assertFalse(selected.eac)
                    self.assertTrue(window.play_button.isEnabled())

                    window._set_running(True)
                    window._refresh_collections()
                    self.assertFalse(window.version_combo.isEnabled())
                    self.assertFalse(window.play_button.isEnabled())

                    window.worker = _FinishedWorker()
                    with patch.object(QMessageBox, 'information'):
                        window._launch_finished()

                    self.assertTrue(window.version_combo.isEnabled())
                    self.assertTrue(window.play_button.isEnabled())
                    self.assertFalse(window.collection_combo.isEnabled())
                    self.assertFalse(window.eac_checkbox.isEnabled())

                    selected.installation_type = 'MODULAR'
                    window._refresh_collections()

                    self.assertTrue(window.collection_combo.isEnabled())
                    self.assertEqual(window.collection_combo.currentText(), 'Alternative')
                    self.assertEqual(window.mods_button.text(), 'Abrir Mods')
                    self.assertTrue(window.eac_checkbox.isEnabled())
                finally:
                    window.close()
                    self.app.processEvents()
            finally:
                if old_local_app_data is None:
                    os.environ.pop('LOCALAPPDATA', None)
                else:
                    os.environ['LOCALAPPDATA'] = old_local_app_data


if __name__ == '__main__':
    unittest.main()
