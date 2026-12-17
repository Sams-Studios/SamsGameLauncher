import ctypes
import os
from pathlib import Path
import struct
from ctypes import wintypes


_REPARSE_MOUNT_POINT = 0xA0000003
_FSCTL_SET_REPARSE_POINT = 0x000900A4
_GENERIC_WRITE = 0x40000000
_FILE_SHARE_ALL = 0x00000007
_OPEN_EXISTING = 3
_FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
_FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
_DRIVE_FIXED = 3
_ERROR_ALREADY_EXISTS = 183
_INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


def _kernel32():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    kernel.GetDriveTypeW.restype = wintypes.UINT
    kernel.GetVolumeInformationW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD,
    ]
    kernel.GetVolumeInformationW.restype = wintypes.BOOL
    kernel.CreateDirectoryW.argtypes = [wintypes.LPCWSTR, wintypes.LPVOID]
    kernel.CreateDirectoryW.restype = wintypes.BOOL
    kernel.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.GetFileInformationByHandle.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(_ByHandleFileInformation),
    ]
    kernel.GetFileInformationByHandle.restype = wintypes.BOOL
    kernel.DeviceIoControl.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
        wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
        wintypes.LPVOID,
    ]
    kernel.DeviceIoControl.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    kernel.RemoveDirectoryW.argtypes = [wintypes.LPCWSTR]
    kernel.RemoveDirectoryW.restype = wintypes.BOOL
    return kernel


class _FileTime(ctypes.Structure):
    _fields_ = [('low', wintypes.DWORD), ('high', wintypes.DWORD)]


class _ByHandleFileInformation(ctypes.Structure):
    _fields_ = [
        ('attributes', wintypes.DWORD),
        ('creation_time', _FileTime),
        ('last_access_time', _FileTime),
        ('last_write_time', _FileTime),
        ('volume_serial', wintypes.DWORD),
        ('file_size_high', wintypes.DWORD),
        ('file_size_low', wintypes.DWORD),
        ('links', wintypes.DWORD),
        ('file_index_high', wintypes.DWORD),
        ('file_index_low', wintypes.DWORD),
    ]


def _require_windows():
    if os.name != 'nt':
        raise OSError('Las junctions NTFS solo están disponibles en Windows.')


def _extended_path(path):
    value = os.path.abspath(os.fspath(path))
    if value.startswith('\\\\?\\'):
        return value
    return '\\\\?\\' + value


def _get_volume_root(path):
    value = Path(path).resolve(strict=True)
    if not value.drive or value.drive.startswith('\\\\'):
        raise OSError(f'La ruta debe estar en un disco local: {value}')
    return value, value.drive + '\\'


def validate_ntfs_directory(path, require_fixed=True):
    _require_windows()
    value, drive_root = _get_volume_root(path)
    if not value.is_dir():
        raise OSError(f'No es una carpeta accesible: {value}')
    kernel = _kernel32()
    if require_fixed and kernel.GetDriveTypeW(drive_root) != _DRIVE_FIXED:
        raise OSError(f'La ruta debe estar en un disco local fijo: {value}')
    filesystem = ctypes.create_unicode_buffer(32)
    if not kernel.GetVolumeInformationW(
        drive_root, None, 0, None, None, None, filesystem, len(filesystem)
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    if filesystem.value.casefold() != 'ntfs':
        raise OSError(f'La unidad debe usar NTFS; se detectó {filesystem.value}: {value}')
    return value


def junction_identity(path):
    _require_windows()
    value = _extended_path(path)
    kernel = _kernel32()
    handle = kernel.CreateFileW(
        value, 0, _FILE_SHARE_ALL, None, _OPEN_EXISTING,
        _FILE_FLAG_BACKUP_SEMANTICS | _FILE_FLAG_OPEN_REPARSE_POINT, None,
    )
    if handle == _INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        info = _ByHandleFileInformation()
        if not kernel.GetFileInformationByHandle(handle, ctypes.byref(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        index = (info.file_index_high << 32) | info.file_index_low
        return f'{info.volume_serial:08x}:{index:016x}'
    finally:
        kernel.CloseHandle(handle)


def points_to(link, target):
    _require_windows()
    link_path = Path(link)
    target_path = Path(target)
    if not link_path.is_junction() or not target_path.is_dir():
        return False
    try:
        return os.path.samefile(link_path, target_path)
    except OSError:
        return False


def create_junction(link, target):
    _require_windows()
    link_path = Path(os.path.abspath(os.fspath(link)))
    parent = validate_ntfs_directory(link_path.parent)
    target_path = validate_ntfs_directory(target)
    if os.path.lexists(link_path):
        raise FileExistsError(f'No se reemplaza una ruta existente: {link_path}')
    if os.path.normcase(str(link_path.resolve(strict=False))) == os.path.normcase(str(target_path)):
        raise OSError('El origen y el destino de la junction no pueden coincidir.')

    kernel = _kernel32()
    if not kernel.CreateDirectoryW(_extended_path(parent / link_path.name), None):
        error = ctypes.get_last_error()
        if error == _ERROR_ALREADY_EXISTS:
            raise FileExistsError(f'No se reemplaza una ruta existente: {link_path}')
        raise ctypes.WinError(error)

    created_directory = True
    try:
        substitute_name = '\\??\\' + str(target_path)
        print_name = str(target_path)
        substitute = substitute_name.encode('utf-16-le')
        printable = print_name.encode('utf-16-le')
        path_buffer = substitute + b'\0\0' + printable + b'\0\0'
        reparse_data = struct.pack(
            '<HHHH', 0, len(substitute), len(substitute) + 2, len(printable)
        ) + path_buffer
        buffer = struct.pack(
            '<IHH', _REPARSE_MOUNT_POINT, len(reparse_data), 0
        ) + reparse_data
        handle = kernel.CreateFileW(
            _extended_path(link_path), _GENERIC_WRITE, _FILE_SHARE_ALL, None,
            _OPEN_EXISTING,
            _FILE_FLAG_BACKUP_SEMANTICS | _FILE_FLAG_OPEN_REPARSE_POINT, None,
        )
        if handle == _INVALID_HANDLE_VALUE:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            returned = wintypes.DWORD()
            payload = ctypes.create_string_buffer(buffer)
            if not kernel.DeviceIoControl(
                handle, _FSCTL_SET_REPARSE_POINT, payload, len(buffer),
                None, 0, ctypes.byref(returned), None,
            ):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            kernel.CloseHandle(handle)
        created_directory = False
        if not points_to(link_path, target_path):
            raise OSError('No se pudo verificar el destino de la junction recién creada.')
        return junction_identity(link_path)
    except Exception:
        if created_directory:
            kernel.RemoveDirectoryW(_extended_path(link_path))
        elif points_to(link_path, target_path):
            kernel.RemoveDirectoryW(_extended_path(link_path))
        raise


def remove_junction(link, target, expected_identity):
    _require_windows()
    link_path = Path(link)
    target_path = Path(target)
    if not points_to(link_path, target_path):
        raise OSError(f'No se elimina la ruta: no es la junction esperada ({link_path}).')
    if junction_identity(link_path) != expected_identity:
        raise OSError(f'No se elimina la junction: su identidad ha cambiado ({link_path}).')
    kernel = _kernel32()
    if not kernel.RemoveDirectoryW(_extended_path(link_path)):
        raise ctypes.WinError(ctypes.get_last_error())
