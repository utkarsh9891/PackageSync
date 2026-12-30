"""
Tests for backup, restore & sync, using a minimal fake of the Sublime Text API.

Run from the repository root: python3 -m unittest discover tests
"""
import importlib
import json
import os
import re
import shutil
import sys
import tempfile
import types
import unittest
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PC = "Package Control.package_control."

# Formatted the way Sublime Text writes its settings files
ST_FORMAT = """{
\t// a comment
\t"installed_packages":
\t[
\t\t"Package Control",
\t\t"PackageSync",
\t\t"New",
\t],
}
"""


class FakeSettings(object):
    """Like Sublime Text 3, does not notice files which change on disk."""

    def __init__(self, values):
        self.values = values

    def get(self, key, default=None):
        # Sublime Text returns copies
        return json.loads(json.dumps(self.values.get(key, default)))

    def set(self, key, value):
        self.values[key] = value

    def erase(self, key):
        self.values.pop(key, None)


def fake_decode_value(text):
    text = re.sub(r"//[^\n]*", "", text)
    return json.loads(re.sub(r",(\s*[\]}])", r"\1", text)) if text.strip() else None


class PackageSyncTest(unittest.TestCase):

    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.user = os.path.join(self.base, "Packages", "User")
        self.installed = os.path.join(self.base, "Installed Packages")
        self.backup = os.path.join(self.base, "backup")
        for path in (self.user, self.installed, self.backup):
            os.makedirs(path)

        self.settings = {
            "PackageSync.sublime-settings": {"preserve_packages": True},
            "Package Control.sublime-settings": {
                "installed_packages": ["Package Control", "PackageSync", "Mine"]},
        }
        self.commands = []

        st = types.ModuleType("sublime")
        st.DIALOG_CANCEL, st.DIALOG_YES, st.DIALOG_NO = 0, 1, 2
        st.version = lambda: "4200"
        st.packages_path = lambda: os.path.join(self.base, "Packages")
        st.installed_packages_path = lambda: self.installed
        st.load_settings = lambda name: FakeSettings(
            self.settings.setdefault(name, {}))
        st.save_settings = lambda name: None
        st.set_timeout = lambda callback, delay=0: callback()
        st.status_message = lambda message: None
        st.run_command = lambda name, args=None: self.commands.append(
            (name, args))
        st.decode_value = fake_decode_value
        plugin = types.ModuleType("sublime_plugin")
        plugin.WindowCommand = plugin.ApplicationCommand = object

        # Load the repository as a package, whatever its directory is called
        package = types.ModuleType("psync_under_test")
        package.__path__ = [REPO]
        before = dict(sys.modules)
        self.addCleanup(lambda: (sys.modules.clear(), sys.modules.update(before)))
        for name in [n for n in sys.modules if n.startswith("psync_under_test")]:
            del sys.modules[name]
        sys.modules.update(
            sublime=st, sublime_plugin=plugin, psync_under_test=package)
        self.sublime = st
        self.plugin = importlib.import_module("psync_under_test.PackageSync")
        self.tools, self.offline = self.plugin.tools, self.plugin.offline
        self.tools.init_paths()
        self.logged = []
        self.tools.log = lambda *args, **kwargs: self.logged.append(args[0])
        self.addCleanup(shutil.rmtree, self.tools.temp_restore_folder, True)
        self.addCleanup(shutil.rmtree, self.tools.temp_backup_folder, True)

    def write(self, folder, name, text="{}"):
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf8") as f:
            f.write(text)
        return path

    def read(self, folder, name):
        with open(os.path.join(folder, name), encoding="utf8") as f:
            return f.read()

    def files(self, folder):
        return sorted(os.path.relpath(os.path.join(root, name), folder)
                      for root, _, names in os.walk(folder) for name in names)

    def package_list(self):
        return self.settings["Package Control.sublime-settings"]["installed_packages"]

    def restore_folder(self):
        self.plugin.PsyncLocalRestoreFolderCommand().restore_folder(self.backup)

    def restore_list(self, path):
        self.plugin.PsyncLocalRestoreListCommand().restore_pkg_list(path)

    def install_args(self, *packages):
        return [("install_packages", {"packages": list(packages), "unattended": True})]

    # Issue 15

    def test_folder_restore_reads_sublime_formatted_settings(self):
        self.write(self.backup, "Package Control.sublime-settings", ST_FORMAT)
        self.write(self.backup, "Other.sublime-settings")
        self.restore_folder()
        self.assertEqual(
            self.package_list(), ["Package Control", "PackageSync", "Mine", "New"])
        self.assertIn("Other.sublime-settings", os.listdir(self.user))

    def test_restore_without_preserving_replaces_the_list(self):
        self.settings["PackageSync.sublime-settings"]["preserve_packages"] = False
        self.write(self.backup, "Package Control.sublime-settings", ST_FORMAT)
        self.restore_folder()
        self.assertEqual(
            self.package_list(), ["Package Control", "PackageSync", "New"])

    def test_unusable_backup_changes_nothing(self):
        for preserve in (True, False):
            for text in ('{"installed_packages": ["Pack', "{}", "", "[]"):
                self.settings["PackageSync.sublime-settings"]["preserve_packages"] = preserve
                self.write(self.user, "Mine.sublime-settings", "original")
                self.write(self.backup, "Mine.sublime-settings", "from backup")
                self.write(self.backup, "Package Control.sublime-settings", text)
                self.restore_folder()
                with open(os.path.join(self.user, "Mine.sublime-settings")) as f:
                    self.assertEqual(f.read(), "original")
                self.assertEqual(
                    self.package_list(), ["Package Control", "PackageSync", "Mine"])
                self.assertEqual(self.commands, [])

    def test_list_restore_honours_preserve_packages(self):
        path = self.write(self.backup, "list.txt", ST_FORMAT)
        self.restore_list(path)
        self.assertEqual(
            self.package_list(), ["Package Control", "PackageSync", "Mine", "New"])

        self.settings["PackageSync.sublime-settings"]["preserve_packages"] = False
        self.restore_list(path)
        self.assertEqual(
            self.package_list(), ["Package Control", "PackageSync", "New"])

    def test_restore_without_any_current_package_list(self):
        self.settings["Package Control.sublime-settings"] = {}
        self.restore_list(self.write(self.backup, "list.txt", ST_FORMAT))
        self.assertEqual(
            self.package_list(), ["Package Control", "PackageSync", "New"])

    def test_restored_preferences_are_used_right_away(self):
        for preserve in (True, False):
            self.settings["PackageSync.sublime-settings"]["preserve_packages"] = preserve
            self.settings["Preferences.sublime-settings"] = {"font_size": 10, "old": 1}
            self.write(self.user, "Preferences.sublime-settings", '{"font_size": 10, "old": 1}')
            self.write(self.backup, "Preferences.sublime-settings", '{"font_size": 14, "new": [1],}')
            self.restore_folder()
            self.assertEqual(
                self.settings["Preferences.sublime-settings"], {"font_size": 14, "new": [1]})

    def test_preferences_missing_in_the_backup(self):
        preferences = {"font_size": 10}
        for preserve, expected in ((True, preferences), (False, {})):
            self.settings["PackageSync.sublime-settings"]["preserve_packages"] = preserve
            self.settings["Preferences.sublime-settings"] = dict(preferences)
            self.write(self.user, "Preferences.sublime-settings", '{"font_size": 10}')
            self.write(self.backup, "Other.sublime-settings")
            self.restore_folder()
            self.assertEqual(self.settings["Preferences.sublime-settings"], expected)

    # Issue 16

    def test_package_control_4_installs_only_missing_packages(self):
        self.write(self.installed, "Mine.sublime-package")
        self.restore_list(self.write(self.backup, "list.txt", ST_FORMAT))
        self.assertEqual(self.commands, self.install_args("New"))

    def test_package_control_4_in_the_same_plugin_host(self):
        sys.modules[PC + "package_cleanup"] = types.ModuleType("cleanup")
        sys.modules[PC + "commands.install_packages_command"] = types.ModuleType("cmd")
        self.tools.install_new_packages()
        self.assertEqual(self.commands, self.install_args("Mine"))

    def test_never_asks_for_an_empty_list(self):
        # Package Control would install every available package
        self.write(self.installed, "Mine.sublime-package")
        self.tools.install_new_packages()
        self.assertEqual(self.commands, [])

    def test_install_missing_setting_is_respected(self):
        self.settings["Package Control.sublime-settings"]["install_missing"] = False
        self.tools.install_new_packages()
        self.assertEqual(self.commands, [])

    def test_package_control_3_uses_its_cleanup_task(self):
        started = []
        cleanup = types.ModuleType("cleanup")
        cleanup.PackageCleanup = lambda: types.SimpleNamespace(
            start=lambda: started.append(True))
        sys.modules[PC + "package_cleanup"] = cleanup
        self.tools.install_new_packages()
        self.assertEqual((started, self.commands), ([True], []))

    def test_answering_no_to_replace_asks_for_another_path(self):
        prompts = []
        self.sublime.yes_no_cancel_dialog = lambda *args: self.sublime.DIALOG_NO
        self.offline.prompt_parameters = {
            "mode": "backup", "initial_text": "",
            "operation_to_perform": self.fail,
            "window_context": types.SimpleNamespace(
                show_input_panel=lambda *args: prompts.append(args[1]))}
        self.offline.backup_with_prompt_on_done(self.backup)
        self.assertEqual(prompts, [self.backup])

    # Failures must not lose existing data

    def fail_copies_to(self, folder, name="copy2"):
        original = getattr(shutil, name)
        self.addCleanup(setattr, shutil, name, original)

        def copy(src, dst, *args, **kwargs):
            if str(dst).startswith(folder):
                raise OSError("disk full")
            return original(src, dst, *args, **kwargs)
        setattr(shutil, name, copy)

    def test_failed_restore_keeps_user_settings(self):
        self.settings["PackageSync.sublime-settings"]["preserve_packages"] = False
        self.write(self.user, "Mine.sublime-settings", "original")
        self.write(self.backup, "Mine.sublime-settings", "from backup")
        self.fail_copies_to(self.user)
        self.restore_folder()
        self.assertEqual(os.listdir(self.user), ["Mine.sublime-settings"])
        self.assertEqual(self.read(self.user, "Mine.sublime-settings"), "original")

    def test_restore_without_preserving_deletes_everything_else(self):
        self.settings["PackageSync.sublime-settings"]["preserve_packages"] = False
        os.makedirs(os.path.join(self.user, "Old"))
        self.write(os.path.join(self.user, "Old"), "old.txt")
        self.write(self.user, "Old.sublime-settings")
        os.makedirs(os.path.join(self.backup, "New"))
        self.write(os.path.join(self.backup, "New"), "new.txt")
        self.write(self.backup, "Other.sublime-settings")
        self.restore_folder()
        self.assertEqual(self.files(self.user), [
            os.path.join("New", "new.txt"), "Other.sublime-settings"])
        self.assertFalse(os.path.exists(os.path.join(self.user, "Old")))

    def test_restored_file_with_other_case_is_not_deleted(self):
        self.settings["PackageSync.sublime-settings"]["preserve_packages"] = False
        self.write(self.user, "Foo.sublime-settings", "original")
        self.write(self.backup, "foo.sublime-settings", "from backup")
        self.restore_folder()
        self.assertEqual(self.read(self.user, "foo.sublime-settings"), "from backup")

    def test_failed_backups_keep_the_previous_backup(self):
        self.settings["PackageSync.sublime-settings"]["include_files"] = ["*"]
        self.write(self.user, "Mine.sublime-settings", "new")
        folder = os.path.join(self.base, "old_backup")
        os.makedirs(folder)
        self.write(folder, "kept.txt", "old")
        archive = self.write(self.base, "old_backup.zip", "old")
        packages = self.write(self.base, "old_backup.txt", "old")

        self.fail_copies_to(self.base)
        self.fail_copies_to(self.base, "copytree")
        self.plugin.PsyncLocalBackupFolderCommand().backup_folder(folder)
        self.plugin.PsyncLocalBackupZipCommand().backup_zip(archive)
        self.plugin.PsyncLocalBackupListCommand().backup_pkg_list(packages)
        self.assertEqual(self.files(folder), ["kept.txt"])
        self.assertEqual(self.read(self.base, "old_backup.zip"), "old")
        self.assertEqual(self.read(self.base, "old_backup.txt"), "old")
        self.assertEqual([n for n in os.listdir(self.base) if "psync" in n], [])

    def test_incomplete_temp_backup_keeps_the_previous_backup(self):
        folder = os.path.join(self.base, "old_backup")
        os.makedirs(folder)
        self.write(folder, "kept.txt", "old")
        self.fail_copies_to(self.tools.temp_backup_folder, "copytree")
        self.plugin.PsyncLocalBackupFolderCommand().backup_folder(folder)
        self.assertEqual(self.files(folder), ["kept.txt"])

    def test_backups_replace_the_previous_backup(self):
        self.settings["PackageSync.sublime-settings"].update(
            include_files=["*.sublime-settings"], ignore_files=["Secret*"])
        for name in ("Mine.sublime-settings", "Secret.sublime-settings", "other.xyz"):
            self.write(self.user, name)
        folder = os.path.join(self.base, "old_backup")
        os.makedirs(folder)
        self.write(folder, "stale.txt")
        archive = self.write(self.base, "old_backup.zip", "old")
        packages = self.write(self.base, "old_backup.txt", "old")

        self.plugin.PsyncLocalBackupFolderCommand().backup_folder(folder)
        self.plugin.PsyncLocalBackupZipCommand().backup_zip(archive)
        self.plugin.PsyncLocalBackupListCommand().backup_pkg_list(packages)
        self.assertEqual(self.files(folder), ["Mine.sublime-settings"])
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(z.namelist(), ["Mine.sublime-settings"])
        self.assertEqual(
            self.tools.get_installed_packages_list(packages), self.package_list())

    # Online sync

    def synced(self, *names):
        self.remote = os.path.join(self.base, "remote")
        os.makedirs(self.remote)
        self.settings["PackageSync.sublime-settings"].update(
            include_files=["*.sublime-settings"], ignore_files=[], ignore_dirs=[],
            online_sync_enabled=True, online_sync_folder=self.remote)
        for name in names:
            self.write(self.user, name, "original")
        self.sync()
        self.assertEqual(self.files(self.remote), sorted(names))

    def sync(self, **kwargs):
        self.plugin.online.Sync(**kwargs).run()

    def synced_user_files(self):
        return [n for n in self.files(self.user) if n != "PackageSync.last-run"]

    def deleted_copy(self, name):
        return os.path.join(self.base, "PackageSync Backup", "deleted", name)

    def test_empty_or_missing_sync_folder_deletes_nothing(self):
        self.synced("a.sublime-settings", "b.sublime-settings")
        for name in self.files(self.remote):
            os.remove(os.path.join(self.remote, name))
        item = {"type": "d", "key": "a.sublime-settings", "path": "", "dir": "", "version": 1}
        self.sync()
        self.sync(mode=["pull"], item=item)
        os.rmdir(self.remote)
        self.sync()
        self.sync(mode=["pull"], item=item)
        self.assertEqual(
            self.synced_user_files(), ["a.sublime-settings", "b.sublime-settings"])

    def test_sync_continues_once_the_folder_is_back(self):
        self.synced("a.sublime-settings", "b.sublime-settings")
        os.rename(self.remote, self.remote + "-away")
        os.makedirs(self.remote)
        self.sync()
        os.rmdir(self.remote)
        os.rename(self.remote + "-away", self.remote)
        os.remove(os.path.join(self.remote, "a.sublime-settings"))
        self.sync()
        self.assertEqual(self.synced_user_files(), ["b.sublime-settings"])

    def test_deleted_files_are_kept_as_a_copy(self):
        self.synced("a.sublime-settings", "b.sublime-settings")
        os.remove(os.path.join(self.remote, "a.sublime-settings"))
        self.sync()
        self.assertEqual(self.synced_user_files(), ["b.sublime-settings"])
        self.assertTrue(os.path.isfile(self.deleted_copy("a.sublime-settings")))

    def test_file_is_not_deleted_if_no_copy_can_be_kept(self):
        self.synced("a.sublime-settings", "b.sublime-settings")
        os.remove(os.path.join(self.remote, "a.sublime-settings"))
        self.fail_copies_to(os.path.join(self.base, "PackageSync Backup"))
        self.sync(mode=["pull"])
        self.assertIn("a.sublime-settings", self.synced_user_files())

    def test_newly_ignored_files_are_not_deleted(self):
        self.synced("a.sublime-settings", "b.sublime-settings")
        self.settings["PackageSync.sublime-settings"]["ignore_files"] = ["a.*"]
        self.sync()
        both = ["a.sublime-settings", "b.sublime-settings"]
        self.assertEqual(self.synced_user_files(), both)
        self.assertEqual(self.files(self.remote), both)


if __name__ == "__main__":
    unittest.main()
