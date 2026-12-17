import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from sams_launcher.junctions import (
    create_junction, junction_identity, points_to, remove_junction,
)
from sams_launcher.launcher import LaunchError, LaunchService, _FileLock
from sams_launcher.model import GameVersion, Installation


class _FinishedProcess:
    pid = 1234

    def wait(self):
        return 0

    def poll(self):
        return 0


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(
            prefix='launch-fake-', dir='tests'
        )
        self.root = Path(self.temporary.name)
        self.game = self.root / "Juego ñ's"
        self.data = self.root / "Datos partida"
        self.mods = self.root / "Mods externos"
        for folder in (self.game, self.data, self.mods):
            folder.mkdir()
        (self.game / '7DaysToDie.exe').write_bytes(b'fake executable; never run')
        (self.mods / 'keep.txt').write_text('original', encoding='utf-8')
        self.installation = Installation(
            'Ficticia', 'fixture', str(self.game), str(self.data),
            mods=str(self.mods),
        )
        self.state = self.root / 'launcher-state'

    def tearDown(self):
        self.temporary.cleanup()

    def _service(self, popen=None, process_detector=lambda _: False):
        return LaunchService(
            self.state, popen=popen or subprocess.Popen,
            process_detector=process_detector, poll_interval=0.001,
        )

    def test_launch_uses_userdata_arg_and_external_mod_junction(self):
        calls = []

        def fake_popen(arguments, **kwargs):
            calls.append((arguments, kwargs))
            link = self.data / 'Mods'
            self.assertTrue(points_to(link, self.mods))
            return _FinishedProcess()

        code = self._service(popen=fake_popen).launch_and_wait(
            self.installation, [self.installation],
        )
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1)
        arguments, kwargs = calls[0]
        self.assertEqual(arguments[0], str(self.game / '7DaysToDie.exe'))
        self.assertEqual(arguments[1], f'-UserDataFolder={self.data}')
        self.assertEqual(kwargs['cwd'], str(self.game))
        self.assertFalse(kwargs['shell'])
        self.assertFalse((self.data / 'Mods').exists())
        self.assertFalse(self.state.joinpath('active-launch.json').exists())
        self.assertEqual((self.mods / 'keep.txt').read_text(encoding='utf-8'), 'original')

    def test_vanilla_launches_without_creating_appdata_mods(self):
        vanilla = Installation(
            'Vanilla', 'fixture', str(self.game), str(self.data),
            mods='', eac=False,
        )
        calls = []

        def fake_popen(arguments, **kwargs):
            calls.append((arguments, kwargs))
            self.assertFalse((self.data / 'Mods').exists())
            return _FinishedProcess()

        code = self._service(popen=fake_popen).launch_and_wait(
            vanilla, [vanilla],
        )
        self.assertEqual(code, 0)
        self.assertEqual(calls[0][0][0], str(self.game / '7DaysToDie.exe'))
        self.assertFalse((self.data / 'Mods').exists())

    def test_overhaul_launch_preserves_game_mods_and_creates_no_links(self):
        game_mods = self.game / 'Mods'
        game_mods.mkdir()
        game_sentinel = game_mods / 'overhaul-mod.txt'
        game_sentinel.write_text('leave untouched', encoding='utf-8')
        appdata_mods = self.data / 'Mods'
        appdata_mods.mkdir()
        appdata_sentinel = appdata_mods / 'existing-data.txt'
        appdata_sentinel.write_text('also untouched', encoding='utf-8')
        version = GameVersion(
            'Undead Legacy', game=str(self.game.resolve()),
            data=str(self.data.resolve()),
            installation_type='OVERHAUL', eac=True,
        )
        calls = []

        def fake_popen(arguments, **kwargs):
            calls.append((arguments, kwargs))
            return _FinishedProcess()

        code = self._service(popen=fake_popen).launch_overhaul_and_wait(
            version, [version],
        )

        self.assertEqual(code, 0)
        arguments, kwargs = calls[0]
        self.assertEqual(arguments[0], str(self.game.resolve() / '7DaysToDie.exe'))
        self.assertEqual(arguments[1], f'-UserDataFolder={self.data.resolve()}')
        self.assertEqual(kwargs['cwd'], str(self.game.resolve()))
        self.assertFalse(kwargs['shell'])
        self.assertEqual(game_sentinel.read_text(encoding='utf-8'), 'leave untouched')
        self.assertEqual(appdata_sentinel.read_text(encoding='utf-8'), 'also untouched')
        self.assertFalse(appdata_mods.is_symlink())
        self.assertFalse(appdata_mods.is_junction())
        self.assertFalse(self.state.joinpath('active-launch.json').exists())

    def test_eac_launch_uses_eac_executable(self):
        (self.game / '7DaysToDie_EAC.exe').write_bytes(b'fake; never run')
        eac = Installation(
            'EAC', 'fixture', str(self.game), str(self.data),
            mods='', eac=True,
        )
        calls = []

        def fake_popen(arguments, **kwargs):
            calls.append(arguments)
            return _FinishedProcess()

        code = self._service(popen=fake_popen).launch_and_wait(eac, [eac])
        self.assertEqual(code, 0)
        self.assertEqual(calls[0][0], str(self.game / '7DaysToDie_EAC.exe'))

    def test_preexisting_appdata_mods_is_never_replaced(self):
        existing = self.data / 'Mods'
        existing.mkdir()
        sentinel = existing / 'keep.txt'
        sentinel.write_text('user data', encoding='utf-8')
        called = []
        with self.assertRaises(LaunchError):
            self._service(popen=lambda *args, **kwargs: called.append(args)).launch_and_wait(
                self.installation, [self.installation],
            )
        self.assertEqual(called, [])
        self.assertEqual(sentinel.read_text(encoding='utf-8'), 'user data')

    def test_nonempty_game_mods_blocks_without_touching_either_collection(self):
        game_mods = self.game / 'Mods'
        game_mods.mkdir()
        sentinel = game_mods / 'keep.txt'
        sentinel.write_text('game collection', encoding='utf-8')
        with self.assertRaisesRegex(LaunchError, 'Game\\\\Mods contiene'):
            self._service(popen=lambda *args, **kwargs: self.fail('must not launch')).launch_and_wait(
                self.installation, [self.installation],
            )
        self.assertEqual(sentinel.read_text(encoding='utf-8'), 'game collection')
        self.assertEqual((self.mods / 'keep.txt').read_text(encoding='utf-8'), 'original')
        self.assertFalse((self.data / 'Mods').exists())

    def test_launch_failure_rolls_back_only_the_owned_junction(self):
        def fail_to_start(*args, **kwargs):
            raise OSError('simulated process creation failure')

        with self.assertRaisesRegex(OSError, 'simulated'):
            self._service(popen=fail_to_start).launch_and_wait(
                self.installation, [self.installation],
            )
        self.assertFalse((self.data / 'Mods').exists())
        self.assertFalse(self.state.joinpath('active-launch.json').exists())
        self.assertEqual((self.mods / 'keep.txt').read_text(encoding='utf-8'), 'original')

    def test_recovery_removes_only_matching_owned_junction(self):
        link = self.data / 'Mods'
        identity = create_junction(link, self.mods)
        self.state.mkdir()
        record = {
            'schema': 1, 'state': 'running', 'game': str(self.game),
            'appdata': str(self.data), 'link': str(link), 'target': str(self.mods),
            'junction_id': identity,
        }
        (self.state / 'active-launch.json').write_text(
            json.dumps(record), encoding='utf-8',
        )
        self._service().recover()
        self.assertFalse(link.exists())
        self.assertFalse((self.state / 'active-launch.json').exists())
        self.assertEqual((self.mods / 'keep.txt').read_text(encoding='utf-8'), 'original')

    def test_preparing_junction_without_recorded_identity_is_left_for_manual_recovery(self):
        link = self.data / 'Mods'
        identity = create_junction(link, self.mods)
        self.state.mkdir()
        record = {
            'schema': 1, 'state': 'preparing', 'game': str(self.game),
            'appdata': str(self.data), 'link': str(link), 'target': str(self.mods),
            'junction_id': None,
        }
        (self.state / 'active-launch.json').write_text(
            json.dumps(record), encoding='utf-8',
        )
        try:
            with self.assertRaisesRegex(LaunchError, 'identidad confirmada'):
                self._service().recover()
            self.assertTrue(points_to(link, self.mods))
        finally:
            remove_junction(link, self.mods, identity)

    def test_cross_process_lock_blocks_second_launcher(self):
        lock_path = self.state / 'launcher.lock'
        lock = _FileLock(lock_path)
        lock.acquire()
        try:
            code = (
                'import sys\n'
                'from sams_launcher.launcher import _FileLock, LaunchError\n'
                'lock = _FileLock(sys.argv[1])\n'
                'try:\n'
                '    lock.acquire()\n'
                'except LaunchError:\n'
                '    print("BUSY")\n'
                '    raise SystemExit(0)\n'
                'lock.release()\n'
                'raise SystemExit(1)\n'
            )
            result = subprocess.run(
                [sys.executable, '-c', code, str(lock_path)],
                cwd=Path.cwd(), capture_output=True, text=True, shell=False,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('BUSY', result.stdout)
        finally:
            lock.release()


if __name__ == '__main__':
    unittest.main()
