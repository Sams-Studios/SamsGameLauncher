import os
import subprocess
import sys

from PySide6.QtCore import QTimer, QThread, Signal, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from sams_launcher.launcher import LaunchError, LaunchService
from sams_launcher.model import (
    GameVersion, Installation, collection_directories, config_path,
    launcher_base_directory, load_versions, save_versions,
    validate_game_version, validate_overhaul_game_version,
)


class LaunchWorker(QThread):
    status_changed = Signal(str)

    def __init__(self, service, installation, installations, overhaul=False):
        super().__init__()
        self.service = service
        self.installation = installation
        self.installations = installations
        self.overhaul = overhaul
        self.exit_code = None
        self.error = None

    def run(self):
        try:
            if self.overhaul:
                self.exit_code = self.service.launch_overhaul_and_wait(
                    self.installation, self.installations,
                    status=self.status_changed.emit,
                )
            else:
                self.exit_code = self.service.launch_and_wait(
                    self.installation, [self.installation],
                    status=self.status_changed.emit,
                )
        except Exception as exc:
            self.error = exc


class RouteDialog(QDialog):
    def __init__(self, parent, version=None):
        super().__init__(parent)
        self.setWindowTitle('Configurar rutas')
        self.version = version
        layout = QVBoxLayout(self)

        self.name_field = QLineEdit()
        self.name_field.setVisible(version is None)
        if version is not None:
            self.name_field.setText(version.name)
        layout.addWidget(QLabel('Nombre de la versión'))
        layout.addWidget(self.name_field)

        layout.addWidget(QLabel('Tipo de instalación'))
        self.type_combo = QComboBox()
        self.type_combo.addItems(['MODULAR', 'OVERHAUL'])
        self.type_combo.setCurrentText(
            version.installation_type if version else 'MODULAR'
        )
        layout.addWidget(self.type_combo)

        self.fields = {}
        for key, label, value in (
            ('game', 'Carpeta Game', version.game if version else ''),
            ('data', 'Carpeta AppData', version.data if version else ''),
            ('collections', 'Carpeta Colecciones', version.collections if version else ''),
        ):
            row = QHBoxLayout()
            field = QLineEdit(value)
            browse = QPushButton('Examinar…')
            browse.clicked.connect(lambda _=False, k=key: self._browse(k))
            row.addWidget(field, 1)
            row.addWidget(browse)
            layout.addWidget(QLabel(label))
            layout.addLayout(row)
            self.fields[key] = field

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(620, 300)

    def _browse(self, key):
        value = QFileDialog.getExistingDirectory(
            self, f'Seleccionar {key}', self.fields[key].text()
        )
        if value:
            self.fields[key].setText(value)

    def result_version(self):
        name = self.name_field.text().strip()
        if not name:
            name = self.version.name if self.version else ''
        if self.version:
            result = self.version
            result.name = name
        else:
            result = GameVersion(name=name)
        result.game = self.fields['game'].text().strip()
        result.data = self.fields['data'].text().strip()
        result.collections = self.fields['collections'].text().strip()
        result.installation_type = self.type_combo.currentText()
        if result.is_overhaul:
            result.eac = False
        return result


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SAM'S GAME LAUNCHER — 0.4.0")
        self.resize(620, 360)
        self.path = config_path()
        self.base_directory = launcher_base_directory()
        self.versions = load_versions(self.path, self.base_directory)
        self.service = LaunchService(self.path.parent)
        self.worker = None
        self.loading_collections = False
        self.recovery_error = ''
        self.launch_active = False

        try:
            self.service.recover()
        except LaunchError as exc:
            self.recovery_error = str(exc)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(16)

        title = QLabel("SAM'S GAME LAUNCHER")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet('font-size:24px;font-weight:bold;color:#d69a35')
        layout.addWidget(title)

        layout.addWidget(QLabel('Versión del juego'))
        self.version_combo = QComboBox()
        self.version_combo.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.version_combo.customContextMenuRequested.connect(
            self._show_route_menu
        )
        self.version_combo.currentIndexChanged.connect(self._version_changed)
        layout.addWidget(self.version_combo)

        self.collection_label = QLabel('Colección de mods')
        layout.addWidget(self.collection_label)
        self.collection_combo = QComboBox()
        self.collection_combo.currentIndexChanged.connect(self._collection_changed)
        layout.addWidget(self.collection_combo)

        folder_row = QHBoxLayout()
        self.appdata_button = QPushButton('Abrir AppData')
        self.appdata_button.clicked.connect(self._open_appdata)
        folder_row.addWidget(self.appdata_button)
        self.mods_button = QPushButton('Abrir Mods')
        self.mods_button.clicked.connect(self._open_game_or_mods)
        folder_row.addWidget(self.mods_button)
        layout.addLayout(folder_row)

        self.eac_checkbox = QCheckBox('Easy Anti-Cheat')
        self.eac_checkbox.toggled.connect(self._eac_changed)
        layout.addWidget(self.eac_checkbox)

        self.play_button = QPushButton('JUGAR')
        self.play_button.setMinimumHeight(56)
        self.play_button.clicked.connect(self.play)
        layout.addWidget(self.play_button)

        self._refresh_versions()

        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(1500)
        self.refresh_timer.timeout.connect(self._refresh_collections)
        self.refresh_timer.start()

        if self.recovery_error:
            QMessageBox.warning(self, 'Recuperación', self.recovery_error)

    def current_version(self):
        index = self.version_combo.currentIndex()
        if 0 <= index < len(self.versions):
            return self.versions[index]
        return None

    def current_collection(self):
        version = self.current_version()
        if version is None:
            return None
        index = self.collection_combo.currentIndex()
        if index < 0:
            return None
        directories = collection_directories(version.collections)
        if 0 <= index < len(directories):
            return directories[index]
        return None

    def _refresh_versions(self):
        selected_name = self.current_version().name if self.current_version() else ''
        self.version_combo.blockSignals(True)
        self.version_combo.clear()
        self.version_combo.addItems([version.name for version in self.versions])
        if not self.versions:
            self.version_combo.addItem('No hay versiones detectadas')
        if selected_name:
            index = next(
                (
                    index for index, version in enumerate(self.versions)
                    if version.name == selected_name
                ),
                0,
            )
        else:
            index = 0
        self.version_combo.setCurrentIndex(index if self.versions else 0)
        self.version_combo.blockSignals(False)
        self._version_changed()

    def _refresh_collections(self):
        version = self.current_version()
        if version is None:
            self.collection_combo.clear()
            self.collection_label.setText('Colección de mods')
            self.mods_button.setText('Abrir Mods')
            self.appdata_button.setEnabled(False)
            self.mods_button.setEnabled(False)
            self.play_button.setEnabled(False)
            return
        overhaul = version.is_overhaul
        if overhaul:
            version.eac = False
        directories = collection_directories(version.collections)
        names = [directory.name for directory in directories]
        previous = version.selected_collection
        current_name = (
            self.collection_combo.currentText()
            if not self.loading_collections else previous
        )
        if previous:
            current_name = previous
        self.loading_collections = True
        self.collection_combo.blockSignals(True)
        self.collection_combo.clear()
        if overhaul:
            self.collection_combo.addItem('No aplicable')
            self.collection_combo.setCurrentIndex(0)
        else:
            self.collection_combo.addItems(names)
        if names and not overhaul:
            index = next(
                (i for i, name in enumerate(names) if name == current_name),
                0,
            )
            self.collection_combo.setCurrentIndex(index)
            version.selected_collection = names[index]
        elif not overhaul:
            version.selected_collection = ''
        self.collection_combo.blockSignals(False)
        self.loading_collections = False
        self.collection_label.setText('Colección de mods')
        self.mods_button.setText('Abrir Juego' if overhaul else 'Abrir Mods')
        self.appdata_button.setEnabled(
            not self.launch_active
            and bool(version.data) and os.path.isdir(version.data)
        )
        if overhaul:
            self.collection_combo.setEnabled(False)
            self.mods_button.setEnabled(
                not self.launch_active
                and bool(version.game) and os.path.isdir(version.game)
            )
            self.play_button.setEnabled(
                not self.launch_active
                and bool(version.game) and bool(version.data)
            )
        else:
            self.collection_combo.setEnabled(not self.launch_active)
            self.mods_button.setEnabled(
                not self.launch_active
                and bool(self.current_collection()) and os.path.isdir(
                    str(self.current_collection())
                )
            )
            self.play_button.setEnabled(bool(names) and not self.launch_active)
        self.version_combo.setEnabled(not self.launch_active)
        self.eac_checkbox.setEnabled(not self.launch_active and not overhaul)
        self.eac_checkbox.blockSignals(True)
        self.eac_checkbox.setChecked(version.eac if not overhaul else False)
        self.eac_checkbox.blockSignals(False)

    def _version_changed(self, *_):
        version = self.current_version()
        if version is None:
            self.collection_combo.clear()
            self.collection_label.setText('Colección de mods')
            self.mods_button.setText('Abrir Mods')
            self.appdata_button.setEnabled(False)
            self.mods_button.setEnabled(False)
            self.play_button.setEnabled(False)
            return
        self._refresh_collections()
        self._persist()

    def _collection_changed(self, *_):
        if self.loading_collections:
            return
        version = self.current_version()
        if version is not None and version.is_overhaul:
            return
        collection = self.current_collection()
        if version is not None:
            version.selected_collection = (
                collection.name if collection is not None else ''
            )
            self._persist()
        self.mods_button.setEnabled(collection is not None)

    def _eac_changed(self, checked):
        version = self.current_version()
        if version is not None:
            if version.is_overhaul:
                self.eac_checkbox.blockSignals(True)
                self.eac_checkbox.setChecked(False)
                self.eac_checkbox.blockSignals(False)
                return
            version.eac = checked
            self._persist()

    def _persist(self):
        try:
            save_versions(
                self.path, self.versions,
                base_directory=self.base_directory,
            )
        except OSError as exc:
            QMessageBox.critical(
                self, 'No se pudo guardar', f'No se guardó la selección: {exc}'
            )

    def _open_appdata(self):
        version = self.current_version()
        if version is None or not os.path.isdir(version.data):
            QMessageBox.warning(
                self, 'AppData no disponible',
                'Configura una carpeta AppData existente mediante las rutas.',
            )
            return
        subprocess.Popen(['explorer.exe', version.data], shell=False)

    def _open_game_or_mods(self):
        version = self.current_version()
        if version is not None and version.is_overhaul:
            if not os.path.isdir(version.game):
                QMessageBox.warning(
                    self, 'Juego no disponible',
                    'Configura una carpeta Game existente mediante las rutas.',
                )
                return
            subprocess.Popen(['explorer.exe', version.game], shell=False)
            return
        self._open_mods()

    def _open_mods(self):
        collection = self.current_collection()
        if collection is None:
            QMessageBox.warning(
                self, 'Colección no disponible',
                'Selecciona una colección de mods existente.',
            )
            return
        subprocess.Popen(['explorer.exe', str(collection)], shell=False)

    def _show_route_menu(self, point):
        menu = QAction('Configurar rutas…', self)
        menu.triggered.connect(
            lambda: self._configure_routes(self.current_version())
        )
        from PySide6.QtWidgets import QMenu
        popup = QMenu(self)
        popup.addAction(menu)
        popup.exec(
            self.version_combo.mapToGlobal(point)
        )

    def _configure_routes(self, version):
        dialog = RouteDialog(self, version)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        result = dialog.result_version()
        if version is None:
            result.id = version.id if version else result.id
            self.versions.append(result)
        self._persist()
        self._refresh_versions()

    def play(self):
        version = self.current_version()
        if version is None:
            QMessageBox.warning(
                self, 'No se puede iniciar',
                'Selecciona una versión disponible.',
            )
            return
        try:
            self.service.recover()
        except LaunchError as exc:
            QMessageBox.warning(self, 'Recuperación pendiente', str(exc))
            return
        if version.is_overhaul:
            collection = None
            errors = validate_overhaul_game_version(version, self.versions)
        else:
            collection = self.current_collection()
            if collection is None:
                QMessageBox.warning(
                    self, 'No se puede iniciar',
                    'Selecciona una colección disponible.',
                )
                return
            errors = validate_game_version(version, collection)
            if version.eac:
                eac = os.path.join(version.game, '7DaysToDie_EAC.exe')
                if not os.path.isfile(eac):
                    errors.append('Easy Anti-Cheat está activado pero no existe 7DaysToDie_EAC.exe.')
        if errors:
            QMessageBox.warning(
                self, 'No se puede iniciar',
                '\n'.join(errors),
            )
            return
        if version.is_overhaul:
            installation = version
            collection_name = 'No aplicable'
            eac_status = 'desactivado y bloqueado'
        else:
            mods = '' if collection.name.casefold() == 'vanilla' else str(collection)
            installation = Installation(
                name=version.name,
                version=version.name,
                game=version.game,
                data=version.data,
                mods=mods,
                eac=version.eac,
            )
            collection_name = collection.name
            eac_status = 'activado' if version.eac else 'desactivado'
        answer = QMessageBox.question(
            self,
            'Confirmar lanzamiento',
            (
                f'Versión: {version.name}\n'
                f'AppData: {version.data}\n'
                f'Colección: {collection_name}\n'
                f'EAC: {eac_status}\n\n'
                '¿Iniciar el juego?'
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._set_running(True)
        self.worker = LaunchWorker(
            self.service, installation, self.versions,
            overhaul=version.is_overhaul,
        )
        self.worker.status_changed.connect(
            lambda message: QMessageBox.information(self, 'Lanzamiento', message)
            if message.startswith('Juego en ejecución')
            else None
        )
        self.worker.finished.connect(self._launch_finished)
        self.worker.start()

    def _set_running(self, running):
        self.launch_active = running
        enabled = not running
        self.version_combo.setEnabled(enabled)
        self.collection_combo.setEnabled(enabled)
        self.appdata_button.setEnabled(enabled)
        self.mods_button.setEnabled(enabled)
        self.eac_checkbox.setEnabled(enabled)
        self.play_button.setEnabled(enabled)

    def _launch_finished(self):
        worker = self.worker
        self.worker = None
        self._set_running(False)
        self._refresh_collections()
        if worker and worker.error:
            QMessageBox.critical(
                self, 'Lanzamiento bloqueado o fallido', str(worker.error)
            )
        elif worker:
            QMessageBox.information(
                self, 'Juego cerrado',
                'El juego ha terminado y la conexión temporal se ha retirado.',
            )
        if worker:
            worker.deleteLater()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self._refresh_collections()

    def closeEvent(self, event):
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.information(
                self, 'Juego en ejecución',
                'No cierres el lanzador mientras espera al juego.',
            )
            event.ignore()
            return
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(
        'QWidget{background:#181b20;color:#e8e8e8;font-size:14px}'
        'QComboBox,QLineEdit{background:#242932;border:1px solid #444b55;'
        'padding:8px}'
        'QPushButton{background:#9e7029;color:white;padding:10px;border-radius:5px}'
        'QPushButton:hover{background:#bd8733}'
        'QPushButton:disabled{background:#444b55;color:#aaa}'
    )
    window = Window()
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
