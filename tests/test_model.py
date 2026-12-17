import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import json
from sams_launcher.model import (
    Installation, Profile, clone_profile, effective_data_path, load,
    preview, save, validate, collection_directories, discover_versions,
    GameVersion, validate_game_version, validate_overhaul_game_version,
    load_versions, save_versions,
)
from sams_launcher.mods import scan_mods

class ModelTests(unittest.TestCase):
    def test_discovery_finds_only_real_collection_subfolders(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            version = root / '7 Days To Die V3.4'
            game = version / 'Game'
            data = version / 'AppData'
            collections = version / 'Colecciones'
            for path in (game, data, collections):
                path.mkdir(parents=True)
            for name in ("Distrito Zero", "Sam's Studios", 'Vanilla'):
                (collections / name).mkdir()
            (collections / 'archivo.txt').write_text('no es colección')
            versions = discover_versions(root)
            self.assertEqual(len(versions), 1)
            names = [item.name for item in collection_directories(versions[0].collections)]
            self.assertEqual(names, ["Distrito Zero", "Sam's Studios", 'Vanilla'])

    def test_existing_config_defaults_to_modular_and_overhaul_type_persists(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            version_folder = root / '7 Days To Die V3.4'
            game, data, collections = (
                version_folder / 'Game',
                version_folder / 'AppData',
                version_folder / 'Colecciones',
            )
            for path in (game, data, collections):
                path.mkdir(parents=True)
            config = root / 'config.json'
            config.write_text(json.dumps({
                'schema': 4,
                'versions': [{
                    'name': version_folder.name,
                    'id': 'existing-version',
                    'game': str(game),
                    'data': str(data),
                    'collections': str(collections),
                    'selected_collection': '',
                    'eac': True,
                }],
            }), encoding='utf-8')

            restored = load_versions(config, root)[0]
            self.assertEqual(restored.installation_type, 'MODULAR')
            self.assertTrue(restored.eac)

            restored.installation_type = 'OVERHAUL'
            restored.eac = True
            save_versions(config, [restored], root)
            reloaded = load_versions(config, root)[0]
            self.assertTrue(reloaded.is_overhaul)
            self.assertFalse(reloaded.eac)

    def test_overhaul_requires_appdata_independent_from_other_installations(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            game = root / 'Game'
            data = root / 'AppData'
            for path in (game, data):
                path.mkdir()
            (game / '7DaysToDie.exe').touch()
            overhaul = GameVersion(
                'Overhaul', game=str(game), data=str(data),
                installation_type='OVERHAUL',
            )
            modular = GameVersion(
                'Modular', game=str(root / 'OtherGame'), data=str(data),
            )
            self.assertTrue(any(
                'AppData del Overhaul se solapa' in error
                for error in validate_overhaul_game_version(overhaul, [overhaul, modular])
            ))

    def test_vanilla_must_be_empty(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            game = root / 'Game'; data = root / 'AppData'; vanilla = root / 'Vanilla'
            for path in (game, data, vanilla):
                path.mkdir()
            (game / '7DaysToDie.exe').touch()
            version = GameVersion('V3.4', game=str(game), data=str(data), collections=str(root))
            self.assertEqual(validate_game_version(version, vanilla), [])
            (vanilla / 'mod').mkdir()
            self.assertTrue(any('Vanilla no está vacía' in message
                               for message in validate_game_version(version, vanilla)))

    def test_roundtrip(self):
        with TemporaryDirectory() as d:
            path = Path(d) / 'profiles.json'
            items = [Installation('A', '3.4'), Installation('B', '3.5')]
            items[0].mods = 'J:/Mods/Realist'
            save(path, items)
            restored = load(path)
            self.assertEqual(restored[0].mods, 'J:/Mods/Realist')
            self.assertEqual(restored[1].name, 'B')
    def test_isolation_and_existing_mods(self):
        with TemporaryDirectory() as d:
            root=Path(d); game=root/'game'; data=root/'data'; mods=root/'mods'
            for path in (game,data,mods):path.mkdir()
            (game/'7DaysToDie.exe').touch()
            p=Profile('Realist',str(mods)); i=Installation('A','3.4',str(game),str(data),[p]); self.assertEqual(validate(i,p,[i]),[])
            j=Installation('B','3.5',str(root/'game2'),str(data)); self.assertTrue(any('solapa' in x for x in validate(i,p,[i,j])))
            (game/'Mods').mkdir(); self.assertTrue(any('ya existe' in x for x in validate(i,p,[i])))
    def test_cross_installation_mod_path_overlap_is_blocked(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            game_a, data_a, mods = root / 'game-a', root / 'data-a', root / 'mods'
            game_b, data_b = root / 'game-b', root / 'data-b'
            for path in (game_a, data_a, mods, game_b, data_b):
                path.mkdir()
            (game_a / '7DaysToDie.exe').touch()
            (game_b / '7DaysToDie.exe').touch()
            profile_a = Profile('Realist', str(mods))
            profile_b = Profile('Other', str(mods))
            installation_a = Installation('A', '3.4', str(game_a), str(data_a), [profile_a])
            installation_b = Installation('B', '3.5', str(game_b), str(data_b), [profile_b])
            self.assertTrue(any(
                'Mods se solapa con Mods de B' in message
                for message in validate(installation_a, profile_a, [installation_a, installation_b])
            ))
    def test_vanilla(self):
        i=Installation('A','3.4'); p=i.current(); p.mods='not empty'; self.assertTrue(any('Vanilla' in x for x in validate(i,p,[i])))
    def test_preview_args(self):
        i=Installation('A','3.4','C:/Game','C:/My Data'); self.assertEqual(preview(i,i.current())[1],'-UserDataFolder=C:/My Data')
        i.current().launch_options='-userDataFolder=elsewhere'
        with self.assertRaisesRegex(ValueError, '(?i)no incluyas -UserDataFolder'):
            preview(i, i.current())
    def test_profile_appdata_and_clone_are_independent(self):
        original = Profile('Realist', 'D:/Mods', True, appdata='E:/Data', launch_options='-logfile')
        duplicate = clone_profile(original, 'Realist test')
        duplicate.mods = 'F:/Other Mods'
        self.assertNotEqual(original.id, duplicate.id)
        self.assertEqual(original.mods, 'D:/Mods')
        installation = Installation('A', '3.4', data='C:/Shared', profiles=[original])
        self.assertEqual(effective_data_path(installation, original), 'E:/Data')

    def test_schema_one_migrates_and_keeps_legacy_profiles(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'profiles.json'
            path.write_text(
                '{"schema":1,"installations":[{"name":"A","version":"3.4",'
                '"profiles":[{"name":"Vanilla","mods":"","eac":false,"id":"p"}],'
                '"selected":"p","id":"i"}]}',
                encoding='utf-8',
            )
            installation = load(path)[0]
            self.assertEqual(installation.current().appdata, '')
            self.assertEqual(installation.mods, '')
            save(path, [installation])
            self.assertTrue(path.with_suffix('.json.bak').is_file())
            self.assertEqual(load(path)[0].current().id, 'p')
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['schema'], 3)

    def test_mod_inventory_reads_metadata_and_reports_duplicates(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for folder, author in (('one', 'Sam'), ('two', 'Other')):
                mod = root / folder
                mod.mkdir()
                (mod / 'ModInfo.xml').write_text(
                    '<xml><Name value="Shared"/><ModVersion value="1.2"/>'
                    f'<Author value="{author}"/><Dependencies><Dependency name="Core"/>'
                    '</Dependencies></xml>',
                    encoding='utf-8',
                )
            mods, warnings = scan_mods(root)
            self.assertEqual(len(mods), 2)
            self.assertEqual(mods[0].dependencies, ('Core',))
            self.assertEqual(mods[0].warning, 'Nombre duplicado.')
            self.assertEqual(warnings, [])

    def test_mod_inventory_rejects_dtd_without_following_symlinks(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            mod = root / 'unsafe'
            mod.mkdir()
            (mod / 'ModInfo.xml').write_text(
                '<!DOCTYPE xml [<!ENTITY x "x">]><xml><Name>&x;</Name></xml>',
                encoding='utf-8',
            )
            mods, warnings = scan_mods(root)
            self.assertEqual(mods, [])
            self.assertTrue(any('DTD/ENTITY' in warning for warning in warnings))
