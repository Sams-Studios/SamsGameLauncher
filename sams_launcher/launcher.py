import json
import msvcrt
import os
from pathlib import Path
import subprocess
import tempfile
import time
import uuid

import psutil

from sams_launcher.junctions import (
    create_junction, junction_identity, points_to, remove_junction,
)
from sams_launcher.model import (
    Installation, launch_arguments, save, validate_installation,
    validate_overhaul_game_version,
)


class LaunchError(RuntimeError):
    pass


class _FileLock:
    def __init__(self, path):
        self.path = Path(path)
        self.file = None

    def acquire(self):
        if os.name != 'nt':
            raise LaunchError('El bloqueo de lanzamiento solo está implementado en Windows.')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.is_symlink() or getattr(self.path, 'is_junction', lambda: False)():
            raise LaunchError('El archivo de bloqueo es un enlace ajeno; no se modifica.')
        self.file = self.path.open('a+b')
        self.file.seek(0, os.SEEK_END)
        if self.file.tell() == 0:
            self.file.write(b'\0')
            self.file.flush()
        self.file.seek(0)
        try:
            msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            self.file.close()
            self.file = None
            raise LaunchError('Ya hay otra sesión del lanzador activa.') from exc

    def release(self):
        if self.file is None:
            return
        try:
            self.file.seek(0)
            msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
        finally:
            self.file.close()
            self.file = None


def _process_executable(process):
    try:
        return process.exe()
    except psutil.NoSuchProcess:
        return None
    except psutil.AccessDenied as exc:
        name = process.info.get('name') or ''
        if name.casefold() == '7daystodie.exe':
            raise LaunchError(
                'No se puede comprobar la ruta de un proceso 7DaysToDie.exe; '
                'se bloquea el lanzamiento por seguridad.'
            ) from exc
        return None


def game_process_running(game_folder):
    root = os.path.normcase(os.path.realpath(game_folder))
    for process in psutil.process_iter(['name']):
        name = (process.info.get('name') or '').casefold()
        if name not in {'7daystodie.exe', '7daystodie_eac.exe'}:
            continue
        executable = _process_executable(process)
        if not executable:
            continue
        candidate = os.path.normcase(os.path.realpath(executable))
        try:
            if os.path.commonpath((root, candidate)) == root:
                return True
        except ValueError:
            continue
    return False


class LaunchService:
    def __init__(
        self, state_directory, popen=subprocess.Popen,
        process_detector=game_process_running, poll_interval=0.25,
    ):
        self.state_directory = Path(state_directory)
        self.journal_path = self.state_directory / 'active-launch.json'
        self.lock_path = self.state_directory / 'launcher.lock'
        self.popen = popen
        self.process_detector = process_detector
        self.poll_interval = poll_interval

    def save_configuration(self, config_path, installations):
        lock = _FileLock(self.lock_path)
        lock.acquire()
        try:
            if self.journal_path.exists():
                raise LaunchError(
                    'Hay una operación de lanzamiento pendiente; recupera su estado '
                    'antes de cambiar las rutas.'
                )
            for installation in installations:
                if installation.game and self.process_detector(installation.game):
                    raise LaunchError(
                        f'{installation.name} está ejecutándose; no se guardan cambios '
                        'de rutas hasta que se cierre.'
                    )
            save(Path(config_path), installations)
        finally:
            lock.release()

    def _write_journal(self, record):
        self.state_directory.mkdir(parents=True, exist_ok=True)
        if self.journal_path.is_symlink() or getattr(
            self.journal_path, 'is_junction', lambda: False
        )():
            raise LaunchError('El diario de lanzamiento es un enlace ajeno; no se modifica.')
        fd, temporary = tempfile.mkstemp(
            dir=self.state_directory, prefix='active-launch-', suffix='.tmp'
        )
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                json.dump(record, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.journal_path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def _read_journal(self):
        if self.journal_path.is_symlink() or getattr(
            self.journal_path, 'is_junction', lambda: False
        )():
            raise LaunchError('El diario de lanzamiento es un enlace ajeno; no se modifica.')
        try:
            record = json.loads(self.journal_path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError) as exc:
            raise LaunchError(
                f'El registro de recuperación no se puede leer y se conserva: {exc}'
            ) from exc
        required = {
            'schema', 'state', 'game', 'appdata', 'link', 'target',
            'junction_id',
        }
        if not isinstance(record, dict) or not required.issubset(record):
            raise LaunchError('El registro de recuperación no es válido; no se modifica.')
        if record['schema'] != 1 or record['state'] not in {
            'preparing', 'linked', 'running',
        }:
            raise LaunchError('El registro de recuperación tiene un formato desconocido.')
        if any(not isinstance(record[key], str) for key in ('game', 'appdata', 'link', 'target')):
            raise LaunchError('El registro de recuperación contiene rutas no válidas.')
        if record['junction_id'] is not None and not isinstance(record['junction_id'], str):
            raise LaunchError('El registro de recuperación contiene una identidad no válida.')
        return record

    @staticmethod
    def _checked_recovery_paths(record):
        data = Path(record['appdata'])
        target = Path(record['target'])
        link = Path(record['link'])
        if not data.is_absolute() or not target.is_absolute() or not link.is_absolute():
            raise LaunchError('El diario contiene rutas relativas; no se modifica ninguna ruta.')
        if not data.is_dir() or data.is_symlink() or getattr(
            data, 'is_junction', lambda: False
        )():
            raise LaunchError('La AppData del diario no es la carpeta original; no se modifica.')
        expected_link = data / 'Mods'
        if os.path.normcase(os.path.abspath(link)) != os.path.normcase(
            os.path.abspath(expected_link)
        ):
            raise LaunchError('El diario señala una ruta distinta de AppData\\Mods; no se modifica.')
        if not target.is_dir():
            raise LaunchError('La carpeta Mods destino no está disponible; no se modifica nada.')
        return expected_link, target.resolve(strict=True)

    def _remove_journal(self):
        if self.journal_path.is_symlink() or getattr(
            self.journal_path, 'is_junction', lambda: False
        )():
            raise LaunchError('El diario de lanzamiento ha cambiado a un enlace ajeno.')
        try:
            self.journal_path.unlink()
        except FileNotFoundError:
            pass

    def _recover_locked(self):
        if not self.journal_path.exists():
            return
        record = self._read_journal()
        if self.process_detector(record['game']):
            if record.get('mode') == 'overhaul':
                raise LaunchError(
                    'La instalación Overhaul registrada sigue ejecutándose; '
                    'no se modifica su estado.'
                )
            raise LaunchError(
                'La instalación registrada sigue ejecutándose; la junction temporal '
                'se conserva hasta que cierres el juego.'
            )
        if record.get('mode') == 'overhaul':
            self._remove_journal()
            return
        link = Path(record['link'])
        if record['target'] == '' and record['state'] == 'running':
            if os.path.lexists(link):
                raise LaunchError(
                    f'La ruta {link} apareció durante una ejecución Vanilla. '
                    'No se modifica; requiere revisión manual.'
                )
            self._remove_journal()
            return
        if record['state'] == 'preparing':
            if os.path.lexists(link):
                raise LaunchError(
                    f'Quedó una ruta sin identidad confirmada en {link}. No se toca; '
                    'revísala manualmente antes de volver a jugar.'
                )
            self._remove_journal()
            return
        if not os.path.lexists(link):
            self._remove_journal()
            return
        link, target = self._checked_recovery_paths(record)
        if not record['junction_id'] or not points_to(link, target):
            raise LaunchError(
                f'La ruta {link} ya no coincide con la junction registrada. '
                'No se modifica; requiere revisión manual.'
            )
        if junction_identity(link) != record['junction_id']:
            raise LaunchError(
                f'La identidad de {link} ha cambiado. No se modifica; requiere '
                'revisión manual.'
            )
        remove_junction(link, target, record['junction_id'])
        self._remove_journal()

    def recover(self):
        lock = _FileLock(self.lock_path)
        lock.acquire()
        try:
            self._recover_locked()
        finally:
            lock.release()

    def launch_and_wait(self, installation, installations, status=None):
        lock = _FileLock(self.lock_path)
        lock.acquire()
        record = None
        process = None
        link_created = False
        try:
            self._recover_locked()
            if installation.mods:
                errors = validate_installation(installation, installations)
                if errors:
                    raise LaunchError('\n'.join(errors))
            else:
                game = Path(installation.game) if installation.game else None
                data = Path(installation.data) if installation.data else None
                if game is None or not game.is_dir():
                    raise LaunchError('Selecciona una carpeta Game válida.')
                if not (game / '7DaysToDie_EAC.exe').is_file() and getattr(
                    installation, 'eac', False
                ):
                    raise LaunchError(
                        'Easy Anti-Cheat está activado pero no existe 7DaysToDie_EAC.exe.'
                    )
                if not (game / '7DaysToDie.exe').is_file() and not getattr(
                    installation, 'eac', False
                ):
                    raise LaunchError('Game debe contener 7DaysToDie.exe.')
                if data is None or not data.is_dir():
                    raise LaunchError('Selecciona una carpeta AppData válida.')
                game_mods = game / 'Mods'
                if os.path.lexists(game_mods):
                    if game_mods.is_symlink() or getattr(
                        game_mods, 'is_junction', lambda: False
                    )():
                        raise LaunchError(
                            'Game\\Mods es un enlace ajeno; no se puede garantizar el aislamiento.'
                        )
                    if game_mods.is_dir():
                        try:
                            if next(game_mods.iterdir(), None) is not None:
                                raise LaunchError(
                                    'Game\\Mods contiene elementos; organizalos personalmente.'
                                )
                        except OSError as exc:
                            raise LaunchError(
                                f'No se puede inspeccionar Game\\Mods: {exc}'
                            ) from exc
                if os.path.lexists(data / 'Mods'):
                    raise LaunchError(
                        'AppData\\Mods ya existe y no se reemplazará.'
                    )
            if self.process_detector(installation.game):
                raise LaunchError('El juego de esta instalación ya está ejecutándose.')

            game = Path(installation.game).resolve(strict=True)
            data = Path(installation.data).resolve(strict=True)
            mods = Path(installation.mods).resolve(strict=True)
            link = data / 'Mods'
            record = {
                'schema': 1,
                'operation_id': uuid.uuid4().hex,
                'state': 'preparing',
                'game': str(game),
                'appdata': str(data),
                'link': str(link),
                'target': str(mods),
                'junction_id': None,
            }
            self._write_journal(record)
            identity = None
            if installation.mods:
                identity = create_junction(link, mods)
                link_created = True
                record['junction_id'] = identity
                record['state'] = 'linked'
                self._write_journal(record)
            else:
                record['target'] = ''
                record['state'] = 'running'
                self._write_journal(record)

            if self.process_detector(game):
                raise LaunchError(
                    'Se detectó que el juego arrancó externamente durante la preparación.'
                )
            arguments = launch_arguments(installation)
            if status:
                status('Iniciando 7 Days to Die…')
            process = self.popen(
                arguments, cwd=str(game), shell=False, close_fds=True,
            )
            record['state'] = 'running'
            record['pid'] = process.pid
            self._write_journal(record)
            if status:
                status('Juego en ejecución; no cambies las carpetas seleccionadas.')
            exit_code = process.wait()
            while self.process_detector(game):
                if status:
                    status('Esperando a que terminen los procesos del juego…')
                time.sleep(self.poll_interval)
            if identity is not None:
                remove_junction(link, mods, identity)
                link_created = False
            self._remove_journal()
            return exit_code
        except Exception:
            process_running = False
            if process is not None:
                process_running = process.poll() is None
                if not process_running:
                    process_running = self.process_detector(installation.game)
            if not process_running and link_created and record:
                link = Path(record['link'])
                if points_to(link, record['target']):
                    remove_junction(link, record['target'], record['junction_id'])
                    self._remove_journal()
            elif not process_running and record and record['target'] == '':
                if not os.path.lexists(record['link']):
                    self._remove_journal()
            elif not process_running and record and record['state'] == 'preparing':
                if not os.path.lexists(record['link']):
                    self._remove_journal()
            raise
        finally:
            lock.release()

    def launch_overhaul_and_wait(self, version, versions, status=None):
        lock = _FileLock(self.lock_path)
        lock.acquire()
        record = None
        process = None
        try:
            self._recover_locked()
            errors = validate_overhaul_game_version(version, versions)
            if errors:
                raise LaunchError('\n'.join(errors))
            if self.process_detector(version.game):
                raise LaunchError('El juego de esta instalación ya está ejecutándose.')

            installation = Installation(
                name=version.name,
                version=version.name,
                game=version.game,
                data=version.data,
                mods='',
                eac=False,
            )
            game = Path(installation.game).resolve(strict=True)
            data = Path(installation.data).resolve(strict=True)
            record = {
                'schema': 1,
                'operation_id': uuid.uuid4().hex,
                'state': 'preparing',
                'mode': 'overhaul',
                'game': str(game),
                'appdata': str(data),
                'link': '',
                'target': '',
                'junction_id': None,
            }
            self._write_journal(record)
            record['state'] = 'running'
            self._write_journal(record)

            if self.process_detector(game):
                raise LaunchError(
                    'Se detectó que el juego arrancó externamente durante la preparación.'
                )
            arguments = launch_arguments(installation)
            if status:
                status('Iniciando Overhaul…')
            process = self.popen(
                arguments, cwd=str(game), shell=False, close_fds=True,
            )
            record['pid'] = process.pid
            self._write_journal(record)
            if status:
                status('Overhaul en ejecución; no cambies las carpetas seleccionadas.')
            exit_code = process.wait()
            while self.process_detector(game):
                if status:
                    status('Esperando a que terminen los procesos del juego…')
                time.sleep(self.poll_interval)
            self._remove_journal()
            return exit_code
        except Exception:
            process_running = False
            if process is not None:
                process_running = process.poll() is None
                if not process_running:
                    process_running = self.process_detector(version.game)
            if not process_running and record and record.get('mode') == 'overhaul':
                self._remove_journal()
            raise
        finally:
            lock.release()
