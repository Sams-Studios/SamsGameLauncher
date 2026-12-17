from dataclasses import dataclass, field, asdict
from pathlib import Path
import copy
import json
import os
import shutil
import tempfile
import uuid


def uid():
    return uuid.uuid4().hex

@dataclass
class Profile:
    name: str = 'Vanilla'
    mods: str = ''
    eac: bool = False
    id: str = field(default_factory=uid)
    appdata: str = ''
    launch_options: str = ''

@dataclass
class Installation:
    name: str
    version: str
    game: str = ''
    data: str = ''
    profiles: list[Profile] = field(default_factory=lambda: [Profile()])
    selected: str = ''
    id: str = field(default_factory=uid)
    mods: str = ''
    eac: bool = False

    def __post_init__(self):
        if not self.selected and self.profiles:
            self.selected = self.profiles[0].id

    def current(self):
        return next((p for p in self.profiles if p.id == self.selected), None)


def config_path():
    return Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'SamsStudios' / 'GameLauncher' / 'profiles.json'


def defaults():
    return []


def load(path):
    if not path.exists():
        return defaults()
    obj = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(obj, dict):
        raise ValueError('La configuración debe contener un objeto JSON.')
    if obj.get('schema') not in (1, 2, 3):
        raise ValueError('Versión de configuración desconocida')
    if not isinstance(obj.get('installations'), list):
        raise ValueError('La configuración no contiene una lista de instalaciones.')
    try:
        installations = []
        for item in obj['installations']:
            profiles = [Profile(**profile) for profile in item['profiles']]
            selected = item.get('selected', '')
            current = next((profile for profile in profiles if profile.id == selected), None)
            if current is None and profiles:
                current = profiles[0]
            installation_data = dict(item)
            installation_data['profiles'] = profiles
            installation_data.setdefault('mods', current.mods if current else '')
            if not installation_data.get('data') and current and current.appdata:
                installation_data['data'] = current.appdata
            installations.append(Installation(**installation_data))
        return installations
    except (KeyError, TypeError) as exc:
        raise ValueError('La configuración contiene registros incompletos o no válidos.') from exc


def save(path, installations):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix='profiles-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump({'schema': 3, 'installations': [asdict(i) for i in installations]}, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        if path.is_file():
            backup = path.with_suffix(path.suffix + '.bak')
            backup_fd, backup_temp = tempfile.mkstemp(dir=path.parent, prefix='profiles-backup-', suffix='.tmp')
            os.close(backup_fd)
            try:
                shutil.copy2(path, backup_temp)
                os.replace(backup_temp, backup)
            finally:
                if os.path.exists(backup_temp):
                    os.unlink(backup_temp)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def overlaps(a, b):
    a, b = Path(a).resolve(strict=False), Path(b).resolve(strict=False)
    return a == b or a in b.parents or b in a.parents


def effective_data_path(i, p):
    return p.appdata.strip() if p and p.appdata.strip() else i.data


def clone_profile(profile, name):
    duplicate = copy.deepcopy(profile)
    duplicate.id = uid()
    duplicate.name = name
    return duplicate


def find_game_executable(game):
    root = Path(game)
    executable = root / '7DaysToDie.exe'
    return executable if executable.is_file() else None


def validate(i, p, all_installations):
    errors = []
    if not i.game or not Path(i.game).is_absolute() or find_game_executable(i.game) is None:
        errors.append('Selecciona una instalación que contenga 7DaysToDie.exe.')
    if p is None:
        errors.append('Selecciona un perfil.')
    elif p.name.casefold() == 'vanilla':
        if p.mods:
            errors.append('Vanilla no debe tener una carpeta de mods asignada.')
    elif not p.mods or not Path(p.mods).is_absolute() or not Path(p.mods).is_dir():
        errors.append('Selecciona una carpeta de mods existente y absoluta.')
    data_path = effective_data_path(i, p)
    if not data_path or not Path(data_path).is_absolute() or not Path(data_path).is_dir():
        errors.append('Selecciona una carpeta AppData existente y absoluta.')
    paths = [(k, v) for k, v in [('Game', i.game), ('AppData', data_path), ('Mods', p.mods if p else '')] if v]
    for n,(a,x) in enumerate(paths):
        for b,y in paths[n+1:]:
            if overlaps(x,y):
                errors.append(f'{a} y {b} no deben solaparse en esta base conservadora.')
    for other in all_installations:
        if other.id == i.id:
            continue
        other_paths = [('Game', other.game)]
        for other_profile in other.profiles:
            other_paths.extend([
                ('AppData', effective_data_path(other, other_profile)),
                ('Mods', other_profile.mods),
            ])
        for kind, local_path in paths:
            for other_kind, other_path in other_paths:
                if other_path and overlaps(local_path, other_path):
                    errors.append(f'{kind} se solapa con {other_kind} de {other.name}.')
    for root in [i.game, data_path]:
        if root and os.path.lexists(Path(root)/'Mods'):
            errors.append(f'Revisar antes de activar: {Path(root)/"Mods"} ya existe.')
    return errors


def preview(i, p):
    options = p.launch_options.strip()
    if '-userdatafolder' in options.casefold():
        raise ValueError('No incluyas -UserDataFolder en las opciones: lo gestiona el lanzador.')
    return [str(Path(i.game) / '7DaysToDie.exe'),
            f'-UserDataFolder={effective_data_path(i, p)}']


def validate_installation(installation, installations=None):
    """Preflight the simple per-installation launcher without changing selected paths."""
    errors = []
    roots = []
    for label, raw in (
        ('Game', installation.game),
        ('AppData', installation.data),
        ('Mods', installation.mods),
    ):
        if not raw:
            errors.append(f'Selecciona una carpeta {label}.')
            continue
        path = Path(raw)
        if not path.is_absolute():
            errors.append(f'La carpeta {label} debe ser una ruta absoluta.')
            continue
        if not path.is_dir():
            errors.append(f'La carpeta {label} no existe o no es accesible.')
            continue
        roots.append((label, path.resolve(strict=True)))

    game = Path(installation.game) if installation.game else None
    data = Path(installation.data) if installation.data else None
    mods = Path(installation.mods) if installation.mods else None
    if game and game.is_dir() and not (game / '7DaysToDie.exe').is_file():
        errors.append('Game debe contener 7DaysToDie.exe.')
    if game and game.is_dir():
        game_mods = game / 'Mods'
        if os.path.lexists(game_mods):
            if game_mods.is_symlink() or getattr(game_mods, 'is_junction', lambda: False)():
                errors.append('Game\\Mods es un enlace ajeno; no se puede garantizar el aislamiento.')
            elif not game_mods.is_dir():
                errors.append('Game\\Mods existe y no es una carpeta.')
            else:
                try:
                    if next(game_mods.iterdir(), None) is not None:
                        errors.append(
                            'Game\\Mods contiene elementos y el juego podría cargarlos junto '
                            'a la carpeta seleccionada. Organízalos tú mismo y vuelve a validar.'
                        )
                except OSError as exc:
                    errors.append(f'No se puede inspeccionar Game\\Mods en solo lectura: {exc}')
    if data and data.is_dir() and os.path.lexists(data / 'Mods'):
        errors.append(
            'AppData\\Mods ya existe. No se reemplazará; resuelve esa ruta manualmente '
            'antes de lanzar.'
        )

    for index, (first_name, first) in enumerate(roots):
        for second_name, second in roots[index + 1:]:
            if overlaps(first, second):
                errors.append(f'Las carpetas {first_name} y {second_name} se solapan.')

    if installations:
        for other in installations:
            if other.id == installation.id:
                continue
            for label, raw in (
                ('Game', other.game), ('AppData', other.data), ('Mods', other.mods),
            ):
                if not raw or not Path(raw).is_dir():
                    continue
                other_path = Path(raw).resolve(strict=True)
                for local_name, local_path in roots:
                    if overlaps(local_path, other_path):
                        errors.append(
                            f'{local_name} se solapa con {label} de {other.name}.'
                        )

    for label, path in roots:
        try:
            from sams_launcher.junctions import validate_ntfs_directory
            validate_ntfs_directory(path)
        except (OSError, ValueError) as exc:
            errors.append(f'{label} requiere una carpeta NTFS local compatible: {exc}')
    return errors


def launch_arguments(installation):
    if getattr(installation, 'eac', False):
        executable = Path(installation.game) / '7DaysToDie_EAC.exe'
        if not executable.is_file():
            raise ValueError('No se encuentra 7DaysToDie_EAC.exe en la carpeta Game.')
    else:
        executable = find_game_executable(installation.game)
        if executable is None:
            raise ValueError('No se encuentra 7DaysToDie.exe en la carpeta Game.')
    if not installation.data:
        raise ValueError('Selecciona una carpeta AppData.')
    return [str(executable), f'-UserDataFolder={Path(installation.data).resolve()}']


@dataclass
class GameVersion:
    name: str
    id: str = field(default_factory=uid)
    game: str = ''
    data: str = ''
    collections: str = ''
    selected_collection: str = ''
    eac: bool = False
    installation_type: str = 'MODULAR'

    def __post_init__(self):
        self.installation_type = _normalize_installation_type(self.installation_type)
        if self.is_overhaul:
            self.eac = False

    @property
    def is_overhaul(self):
        return self.installation_type == 'OVERHAUL'


def _normalize_installation_type(value):
    return 'OVERHAUL' if str(value).strip().upper() == 'OVERHAUL' else 'MODULAR'


def _safe_directory(path):
    if not path:
        return False
    candidate = Path(path)
    return (
        candidate.is_dir()
        and not candidate.is_symlink()
        and not getattr(candidate, 'is_junction', lambda: False)()
    )


def launcher_base_directory():
    source = Path(__file__).resolve()
    candidates = [
        source.parent.parent.parent,
        source.parent.parent,
        Path.cwd(),
        Path.cwd().parent,
    ]
    seen = set()
    for candidate in candidates:
        try:
            key = str(candidate.resolve(strict=False)).casefold()
        except OSError:
            continue
        if key in seen:
            continue
        seen.add(key)
        if candidate.is_dir():
            matches = [
                child for child in candidate.iterdir()
                if child.is_dir()
                and child.name.casefold().startswith('7 days to die ')
            ]
            if matches:
                return candidate
    return candidates[2]


def discover_versions(base_directory=None):
    base = Path(base_directory) if base_directory else launcher_base_directory()
    if not base.is_dir():
        return []
    versions = []
    try:
        folders = sorted(
            (
                child for child in base.iterdir()
                if child.is_dir()
                and not child.is_symlink()
                and child.name.casefold().startswith('7 days to die ')
            ),
            key=lambda child: child.name.casefold(),
        )
    except OSError:
        return []
    for folder in folders:
        game = folder / 'Game'
        data = folder / 'AppData'
        collections = folder / 'Colecciones'
        versions.append(GameVersion(
            name=folder.name,
            id=uid(),
            game=str(game) if _safe_directory(game) else '',
            data=str(data) if _safe_directory(data) else '',
            collections=str(collections) if _safe_directory(collections) else '',
        ))
    return versions


def collection_directories(collections_root):
    if not collections_root:
        return []
    root = Path(collections_root)
    if not _safe_directory(root):
        return []
    try:
        return sorted(
            (
                child for child in root.iterdir()
                if child.is_dir()
                and not child.is_symlink()
                and not getattr(child, 'is_junction', lambda: False)()
            ),
            key=lambda child: child.name.casefold(),
        )
    except OSError:
        return []


def load_versions(path, base_directory=None):
    discovered = discover_versions(base_directory)
    if not path.exists():
        return discovered
    try:
        obj = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f'No se puede leer la configuración: {exc}') from exc
    if not isinstance(obj, dict) or obj.get('schema') not in (3, 4):
        raise ValueError('Versión de configuración desconocida.')
    if obj.get('schema') == 4:
        saved = obj.get('versions')
        if not isinstance(saved, list):
            raise ValueError('La configuración no contiene versiones válidas.')
        saved_by_name = {
            str(item.get('name', '')).casefold(): item
            for item in saved if isinstance(item, dict)
        }
        discovered_names = {version.name.casefold() for version in discovered}
        for version in discovered:
            item = saved_by_name.get(version.name.casefold())
            if not item:
                continue
            version.id = str(item.get('id') or version.id)
            for key in ('game', 'data', 'collections', 'selected_collection'):
                if item.get(key) is not None:
                    setattr(version, key, str(item[key]))
            version.installation_type = _normalize_installation_type(
                item.get('installation_type', 'MODULAR')
            )
            version.eac = bool(item.get('eac', False)) and not version.is_overhaul
        for item in saved:
            name = str(item.get('name', '')).strip()
            if not name or name.casefold() in discovered_names:
                continue
            discovered.append(GameVersion(
                name=name,
                id=str(item.get('id') or uid()),
                game=str(item.get('game') or ''),
                data=str(item.get('data') or ''),
                collections=str(item.get('collections') or ''),
                selected_collection=str(item.get('selected_collection') or ''),
                eac=bool(item.get('eac', False)),
                installation_type=item.get('installation_type', 'MODULAR'),
            ))
        return discovered

    # Migración conservadora de configuraciones 0.1/0.2.
    old = obj.get('installations')
    if not isinstance(old, list):
        return discovered
    old_by_name = {
        str(item.get('name', '')).casefold(): item
        for item in old if isinstance(item, dict)
    }
    for version in discovered:
        item = old_by_name.get(version.name.casefold())
        if not item:
            continue
        version.id = str(item.get('id') or version.id)
        if item.get('game'):
            version.game = str(item['game'])
        if item.get('data'):
            version.data = str(item['data'])
        version.eac = False
    return discovered


def save_versions(path, versions, base_directory=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        'schema': 4,
        'base_directory': str(Path(base_directory).resolve()) if base_directory else '',
        'versions': [asdict(version) for version in versions],
    }
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix='versions-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        if path.is_file():
            backup = path.with_suffix(path.suffix + '.bak')
            backup_fd, backup_temp = tempfile.mkstemp(
                dir=path.parent, prefix='versions-backup-', suffix='.tmp'
            )
            os.close(backup_fd)
            try:
                shutil.copy2(path, backup_temp)
                os.replace(backup_temp, backup)
            finally:
                if os.path.exists(backup_temp):
                    os.unlink(backup_temp)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def validate_game_version(version, selected_collection):
    errors = []
    if not version.game or not Path(version.game).is_absolute():
        errors.append('Selecciona una carpeta Game válida.')
    elif not Path(version.game).is_dir():
        errors.append('La carpeta Game seleccionada no existe.')
    elif not (Path(version.game) / '7DaysToDie.exe').is_file():
        errors.append('Game debe contener 7DaysToDie.exe.')

    if not version.data or not Path(version.data).is_absolute():
        errors.append('Selecciona una carpeta AppData válida.')
    elif not Path(version.data).is_dir():
        errors.append('La carpeta AppData seleccionada no existe.')

    if not selected_collection:
        errors.append('Selecciona una colección de mods.')
    elif not selected_collection.is_absolute():
        errors.append('La colección seleccionada debe ser una ruta absoluta.')
    elif not _safe_directory(selected_collection):
        errors.append('La colección seleccionada ya no es una carpeta segura.')

    if version.game and version.data:
        if overlaps(version.game, version.data):
            errors.append('Game y AppData no deben solaparse.')
    if version.game and selected_collection:
        if overlaps(version.game, selected_collection):
            errors.append('Game y la colección no deben solaparse.')
    if version.data and selected_collection:
        if overlaps(version.data, selected_collection):
            errors.append('AppData y la colección no deben solaparse.')

    if version.game and Path(version.game).is_dir():
        game_mods = Path(version.game) / 'Mods'
        if os.path.lexists(game_mods):
            if game_mods.is_symlink() or getattr(game_mods, 'is_junction', lambda: False)():
                errors.append('Game\\Mods es un enlace ajeno; no se puede garantizar el aislamiento.')
            elif game_mods.is_dir():
                try:
                    if next(game_mods.iterdir(), None) is not None:
                        errors.append(
                            'Game\\Mods contiene elementos. Organízalos personalmente '
                            'porque podrían cargarse junto con la colección seleccionada.'
                        )
                except OSError as exc:
                    errors.append(f'No se puede inspeccionar Game\\Mods: {exc}')
            else:
                errors.append('Game\\Mods no es una carpeta.')

    if version.data and Path(version.data).is_dir():
        appdata_mods = Path(version.data) / 'Mods'
        if os.path.lexists(appdata_mods):
            errors.append(
                'AppData\\Mods ya existe. No se reemplazará; resuelve esa ruta manualmente '
                'antes de lanzar.'
            )

    if selected_collection and selected_collection.name.casefold() == 'vanilla':
        try:
            if next(selected_collection.iterdir(), None) is not None:
                errors.append(
                    'La colección Vanilla no está vacía. Vacíala personalmente o selecciona '
                    'otra colección.'
                )
        except OSError as exc:
            errors.append(f'No se puede comprobar la colección Vanilla: {exc}')

    for label, raw in (
        ('Game', version.game), ('AppData', version.data),
        ('Colecciones', str(selected_collection) if selected_collection else ''),
    ):
        if not raw:
            continue
        try:
            from sams_launcher.junctions import validate_ntfs_directory
            validate_ntfs_directory(Path(raw))
        except (OSError, ValueError) as exc:
            errors.append(f'{label} requiere una carpeta NTFS local compatible: {exc}')
    return errors


def validate_overhaul_game_version(version, all_versions=()):
    errors = []
    game = Path(version.game) if version.game else None
    data = Path(version.data) if version.data else None

    if game is None or not game.is_absolute():
        errors.append('Selecciona una carpeta Game válida.')
    elif not game.is_dir():
        errors.append('La carpeta Game seleccionada no existe.')
    elif not (game / '7DaysToDie.exe').is_file():
        errors.append('Game debe contener 7DaysToDie.exe.')

    if data is None or not data.is_absolute():
        errors.append('Selecciona una carpeta AppData válida.')
    elif not data.is_dir():
        errors.append('La carpeta AppData seleccionada no existe.')

    if game and game.is_dir() and data and data.is_dir():
        if overlaps(game, data):
            errors.append('Game y AppData no deben solaparse.')

    if data and data.is_dir():
        for other in all_versions:
            if other.id == version.id:
                continue
            for label, raw in (('Game', other.game), ('AppData', other.data)):
                if raw and Path(raw).is_absolute() and overlaps(data, raw):
                    errors.append(
                        f'AppData del Overhaul se solapa con {label} de {other.name}.'
                    )

    return errors
