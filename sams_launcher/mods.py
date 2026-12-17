from dataclasses import dataclass
from pathlib import Path
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class ModInfo:
    folder: str
    name: str
    version: str
    author: str
    description: str
    dependencies: tuple[str, ...]
    warning: str = ''


def _local_name(tag):
    return tag.rsplit('}', 1)[-1].casefold()


def _value(element, names):
    for node in element.iter():
        if _local_name(node.tag) in names:
            value = node.attrib.get('value') or node.attrib.get('name') or (node.text or '').strip()
            if value:
                return value.strip()
    return ''


def _dependencies(root):
    result = []
    for node in root.iter():
        if _local_name(node.tag) != 'dependency':
            continue
        value = node.attrib.get('name') or node.attrib.get('id') or node.attrib.get('value') or (node.text or '').strip()
        if value:
            result.append(value.strip())
    return tuple(dict.fromkeys(result))


def scan_mods(folder):
    """Read each immediate mod folder's ModInfo.xml without following directory links."""
    root = Path(folder)
    if not root.is_dir():
        return [], [f'La carpeta de mods no existe o no es accesible: {root}']

    mods = []
    warnings = []
    try:
        entries = sorted(root.iterdir(), key=lambda item: item.name.casefold())
    except OSError as exc:
        return [], [f'No se puede leer la carpeta de mods: {exc}']

    for entry in entries:
        try:
            if (entry.is_symlink()
                    or getattr(entry, 'is_junction', lambda: False)()
                    or not entry.is_dir()):
                continue
            info_path = entry / 'ModInfo.xml'
            if info_path.is_symlink() or not info_path.is_file():
                warnings.append(f'{entry.name}: no contiene ModInfo.xml.')
                continue
            if info_path.stat().st_size > 2 * 1024 * 1024:
                warnings.append(f'{entry.name}: ModInfo.xml supera el límite de lectura (2 MiB).')
                continue
            content = info_path.read_bytes()
            if len(content) > 2 * 1024 * 1024:
                warnings.append(f'{entry.name}: ModInfo.xml supera el límite de lectura (2 MiB).')
                continue
            upper_content = content.upper()
            if b'<!DOCTYPE' in upper_content or b'<!ENTITY' in upper_content:
                warnings.append(f'{entry.name}: ModInfo.xml contiene declaraciones DTD/ENTITY no admitidas.')
                continue
            xml_root = ET.fromstring(content)
            mods.append(ModInfo(
                folder=entry.name,
                name=_value(xml_root, {'displayname', 'name'}) or entry.name,
                version=_value(xml_root, {'modversion', 'version'}),
                author=_value(xml_root, {'author'}),
                description=_value(xml_root, {'description'}),
                dependencies=_dependencies(xml_root),
            ))
        except (OSError, ET.ParseError, ValueError) as exc:
            warnings.append(f'{entry.name}: no se pudo leer ModInfo.xml ({exc}).')

    seen = {}
    for index, mod in enumerate(mods):
        key = mod.name.casefold()
        if key in seen:
            previous = seen[key]
            mods[previous] = ModInfo(**{**mods[previous].__dict__, 'warning': 'Nombre duplicado.'})
            mods[index] = ModInfo(**{**mod.__dict__, 'warning': 'Nombre duplicado.'})
        else:
            seen[key] = index
    return mods, warnings
