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
        self.dialogs, self.messages, self.window_commands = [], [], []
        st.error_message = self.dialogs.append
        st.status_message = self.messages.append
        st.ok_cancel_dialog = lambda *args: True
        window = types.SimpleNamespace(
            run_command=lambda name, args=None: self.window_commands.append((name, args)))
        st.active_window = lambda: window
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
        self.logged = []
        self.plugin.settings.log = lambda *args, **kwargs: self.logged.append(args[0])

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
        self.plugin.PsyncLocalRestoreFolderCommand().perform(self.backup)

    def restore_list(self, path):
        self.plugin.PsyncLocalRestoreListCommand().perform(path)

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
                self.assertEqual(len(self.dialogs), 1)
                self.dialogs.clear()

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
        # Package Control 3 in another plugin host
        self.assertEqual(self.window_commands, [
            ("advanced_install_package", {"packages": ["New"]})])

    def test_package_control_4_in_the_same_plugin_host(self):
        sys.modules[PC + "package_cleanup"] = types.ModuleType("cleanup")
        sys.modules[PC + "commands.install_packages_command"] = types.ModuleType("cmd")
        self.plugin.backup.package_control.install_restored_packages()
        self.assertEqual(self.commands, self.install_args("Mine"))

    def test_never_asks_for_an_empty_list(self):
        # Package Control would install every available package
        self.write(self.installed, "Mine.sublime-package")
        self.plugin.backup.package_control.install_restored_packages()
        self.assertEqual(self.commands, [])

    def test_install_missing_setting_is_respected(self):
        self.settings["Package Control.sublime-settings"]["install_missing"] = False
        self.plugin.backup.package_control.install_restored_packages()
        self.assertEqual(self.commands, [])

    def test_package_control_3_uses_its_cleanup_task(self):
        started = []
        cleanup = types.ModuleType("cleanup")
        cleanup.PackageCleanup = lambda: types.SimpleNamespace(
            start=lambda: started.append(True))
        sys.modules[PC + "package_cleanup"] = cleanup
        self.plugin.backup.package_control.install_restored_packages()
        self.assertEqual((started, self.commands, self.window_commands), ([True], [], []))

    # Choosing a location

    def ask(self, command, path=None):
        """Run a command & return the paths which the user is asked for."""
        prompts = []
        command.window = types.SimpleNamespace(
            show_input_panel=lambda title, text, *args: prompts.append(text))
        command.on_done(path) if path else command.run()
        return prompts

    def test_answering_no_to_replace_asks_for_another_path(self):
        self.write(self.backup, "a.txt", "old")
        self.sublime.ok_cancel_dialog = lambda *args: False
        self.assertEqual(self.ask(
            self.plugin.PsyncLocalBackupFolderCommand(), self.backup), [self.backup])
        self.assertEqual(self.files(self.backup), ["a.txt"])

    def test_prompt_suggests_the_path_from_the_settings(self):
        own_settings = self.settings["PackageSync.sublime-settings"]
        own_settings.update(prompt_for_location=True)
        command = self.plugin.PsyncLocalBackupZipCommand()
        self.assertEqual(self.ask(command), [
            os.path.join(os.path.expanduser("~"), "Desktop", "SublimePackagesBackup.zip")])
        own_settings["zip_backup_path"] = os.path.join(self.base, "mine.zip")
        self.assertEqual(self.ask(command), [os.path.join(self.base, "mine.zip")])

    def test_path_from_the_settings_is_used_without_asking(self):
        path = os.path.join(self.base, "new folder", "list.txt")
        self.settings["PackageSync.sublime-settings"].update(
            prompt_for_location=False, list_backup_path=path)
        self.assertEqual(self.ask(self.plugin.PsyncLocalBackupListCommand()), [])
        self.assertIn('"Mine"', self.read(self.base, os.path.join("new folder", "list.txt")))

    def test_invalid_paths_are_refused(self):
        for command, path in ((self.plugin.PsyncLocalBackupZipCommand(), "relative.zip"),
                              (self.plugin.PsyncLocalRestoreZipCommand(), self.backup),
                              (self.plugin.PsyncLocalRestoreFolderCommand(), os.path.join(self.base, "none"))):
            self.assertEqual(self.ask(command, path), [path])
            self.assertEqual(len(self.dialogs), 1)
            self.dialogs.clear()

    def test_no_temporary_files_are_left(self):
        before = set(os.listdir(tempfile.gettempdir()))
        self.settings["PackageSync.sublime-settings"].update(include_files=["*"])
        self.write(self.user, "a.txt")
        archive = os.path.join(self.base, "b.zip")
        self.plugin.PsyncLocalBackupZipCommand().perform(archive)
        self.plugin.PsyncLocalRestoreZipCommand().perform(archive)
        self.write(self.base, "b.zip", "damaged")
        self.plugin.PsyncLocalRestoreZipCommand().perform(archive)
        self.assertEqual([n for n in set(os.listdir(tempfile.gettempdir())) - before
                          if n.startswith("packagesync_")], [])

    def test_commands_in_the_menus_exist(self):
        for name in ("PackageSync.sublime-commands", "Main.sublime-menu"):
            for command in re.findall(r'"command": "(psync_\w+)"', self.read(REPO, name)):
                class_name = "".join(part.capitalize() for part in command.split("_")) + "Command"
                self.assertTrue(hasattr(self.plugin, class_name), class_name)

    def test_update_replaces_the_helper_modules(self):
        old_backup = self.plugin.backup
        importlib.reload(self.plugin)
        self.assertIsNot(self.plugin.backup, old_backup)
        self.assertIs(self.plugin.backup.settings, self.plugin.settings)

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
        self.plugin.PsyncLocalBackupFolderCommand().perform(folder)
        self.plugin.PsyncLocalBackupZipCommand().perform(archive)
        self.plugin.PsyncLocalBackupListCommand().perform(packages)
        self.assertEqual(self.files(folder), ["kept.txt"])
        self.assertEqual(self.read(self.base, "old_backup.zip"), "old")
        self.assertEqual(self.read(self.base, "old_backup.txt"), "old")
        self.assertEqual([n for n in os.listdir(self.base) if "psync" in n], [])

    def test_incomplete_temp_backup_keeps_the_previous_backup(self):
        folder = os.path.join(self.base, "old_backup")
        os.makedirs(folder)
        self.write(folder, "kept.txt", "old")
        self.fail_copies_to(os.path.join(tempfile.gettempdir(), "packagesync_"), "copytree")
        self.plugin.PsyncLocalBackupFolderCommand().perform(folder)
        self.assertEqual(self.files(folder), ["kept.txt"])

    def test_backups_replace_the_previous_backup(self):
        self.settings["PackageSync.sublime-settings"].update(
            include_files=["*.sublime-settings"], ignore_files=["Secret*"], previous_backups_to_keep=0)
        for name in ("Mine.sublime-settings", "Secret.sublime-settings", "other.xyz"):
            self.write(self.user, name)
        folder = os.path.join(self.base, "old_backup")
        os.makedirs(folder)
        self.write(folder, "stale.txt")
        archive = self.write(self.base, "old_backup.zip", "old")
        packages = self.write(self.base, "old_backup.txt", "old")

        self.plugin.PsyncLocalBackupFolderCommand().perform(folder)
        self.plugin.PsyncLocalBackupZipCommand().perform(archive)
        self.plugin.PsyncLocalBackupListCommand().perform(packages)
        self.assertEqual(self.files(folder), ["Mine.sublime-settings"])
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(z.namelist(), ["Mine.sublime-settings"])
        self.assertEqual(
            self.plugin.backup.package_control.read_package_list(packages), self.package_list())
        self.assertEqual([n for n in os.listdir(self.base) if "previous" in n], [])
        self.assertEqual((len(self.messages), self.dialogs), (3, []))

    def test_previous_backups_are_kept(self):
        self.settings["PackageSync.sublime-settings"].update(
            include_files=["*"], previous_backups_to_keep=2)
        folder = os.path.join(self.base, "old_backup")
        archive = os.path.join(self.base, "old_backup.zip")
        for number in range(4):
            self.write(self.user, "a.txt", str(number))
            self.plugin.PsyncLocalBackupFolderCommand().perform(folder)
            self.plugin.PsyncLocalBackupZipCommand().perform(archive)
        self.assertEqual(sorted(n for n in os.listdir(self.base) if "old_backup" in n), [
            "old_backup", "old_backup (previous 1)", "old_backup (previous 1).zip",
            "old_backup (previous 2)", "old_backup (previous 2).zip", "old_backup.zip"])
        for name, content in (("", "3"), (" (previous 1)", "2"), (" (previous 2)", "1")):
            self.assertEqual(self.read(folder + name, "a.txt"), content)
            with zipfile.ZipFile(os.path.join(self.base, "old_backup%s.zip" % name)) as z:
                self.assertEqual(z.read("a.txt").decode(), content)

    def test_paths_are_expanded(self):
        os.environ["PSYNC_TEST"] = self.base
        self.addCleanup(os.environ.pop, "PSYNC_TEST")
        self.settings["PackageSync.sublime-settings"].update(
            zip_backup_path="~/b.zip", online_sync_folder="$PSYNC_TEST/x")
        settings = self.plugin.settings.get_psync_settings()
        self.assertEqual(settings["zip_backup_path"], os.path.expanduser("~/b.zip"))
        self.assertEqual(settings["online_sync_folder"], self.base + "/x")
        self.assertEqual(settings["folder_backup_path"], "")

    # Online sync

    def synced(self, *names):
        self.remote = os.path.join(self.base, "remote")
        os.makedirs(self.remote)
        self.settings["PackageSync.sublime-settings"].update(
            include_files=["*.sublime-settings"], ignore_files=[], ignore_dirs=[],
            online_sync_enabled=True, online_sync_folder=self.remote)
        for name in names:
            if not os.path.exists(os.path.join(self.user, name)):
                self.write(self.user, name, "original")
        self.sync()
        self.assertEqual(self.files(self.remote), sorted(names))

    def sync(self, **kwargs):
        self.plugin.sync.Sync(**kwargs).run()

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
        self.assertIn("a.sublime-settings", self.messages[-1])

    def test_locally_deleted_files_stay_deleted(self):
        self.synced("a.sublime-settings", "b.sublime-settings")
        for modes in ([["pull", "push"]], [["pull"], ["pull"], ["push"]]):
            os.remove(os.path.join(self.user, "a.sublime-settings"))
            for mode in modes:
                self.sync(mode=mode)
            self.sync()
            self.assertEqual(self.synced_user_files(), ["b.sublime-settings"])
            self.assertEqual(self.files(self.remote), ["b.sublime-settings"])
            self.write(self.user, "a.sublime-settings", "again")
            self.sync()
            self.assertEqual(self.files(self.remote), ["a.sublime-settings", "b.sublime-settings"])

    def change(self, folder, name, text):
        path = os.path.join(folder, name)
        previous = os.path.getmtime(path) if os.path.exists(path) else 0
        self.write(folder, name, text)
        later = max(previous, os.path.getmtime(path)) + 100
        os.utime(path, (later, later))

    def test_a_change_wins_over_a_deletion(self):
        self.synced("a.sublime-settings", "b.sublime-settings", "c.sublime-settings")
        os.remove(os.path.join(self.user, "a.sublime-settings"))
        self.change(self.remote, "a.sublime-settings", "changed remotely")
        os.remove(os.path.join(self.remote, "b.sublime-settings"))
        self.change(self.user, "b.sublime-settings", "changed locally")
        for _ in range(3):
            self.sync()
        for folder in (self.user, self.remote):
            self.assertEqual(self.read(folder, "a.sublime-settings"), "changed remotely")
            self.assertEqual(self.read(folder, "b.sublime-settings"), "changed locally")

    def test_one_failing_file_does_not_stop_the_others(self):
        self.synced("a.sublime-settings")
        for name in ("b", "c", "d"):
            self.write(self.remote, name + ".sublime-settings", "new")
        paused = []
        self.plugin.watcher.pause = lambda status=True, **kwargs: paused.append(status)
        original = self.plugin.backup.files.replace_file

        def replace_file(source, target, *args):
            if "c.sublime" in target:
                raise OSError("locked")
            original(source, target, *args)
        self.plugin.backup.files.replace_file = replace_file
        self.sync(mode=["pull"])
        self.assertEqual(self.synced_user_files(), [
            "a.sublime-settings", "b.sublime-settings", "d.sublime-settings"])
        self.assertEqual(paused, [True, False])
        self.assertIn("c.sublime-settings", self.messages[-1])
        self.plugin.backup.files.replace_file = original
        self.sync()
        self.assertIn("c.sublime-settings", self.synced_user_files())

    def test_all_ignored_folders_are_skipped(self):
        for name in ("Cache 1", "Cache 2", "Cache 3", "Other"):
            os.makedirs(os.path.join(self.user, name))
            self.write(os.path.join(self.user, name), "x.txt")
        found = self.plugin.backup.files.find_files(self.user, {
            "ignore_dirs": ["Cache 1", "Cache 2", "Cache 3"], "ignore_files": [], "include_files": ["*"]})
        self.assertEqual(list(found), [os.path.join("Other", "x.txt")])

    def test_watcher_reports_changes_and_survives_errors(self):
        self.synced("a.sublime-settings", "b.sublime-settings")
        watcher = self.plugin.watcher.Watcher(self.user, "changed", self.plugin.settings.get_psync_settings())
        self.commands.clear()
        self.write(self.user, "new.sublime-settings")
        self.change(self.user, "a.sublime-settings", "x")
        os.remove(os.path.join(self.user, "b.sublime-settings"))
        watcher.loop()
        self.assertEqual(sorted((c[1]["item"]["type"], c[1]["item"]["key"]) for c in self.commands), [
            ("c", "new.sublime-settings"), ("d", "b.sublime-settings"), ("m", "a.sublime-settings")])
        self.commands.clear()
        watcher.loop()
        self.assertEqual(self.commands, [])

    # Syncing packages

    def package_file(self, folder, *packages):
        self.change(folder, "Package Control.sublime-settings",
                    json.dumps({"installed_packages": list(packages)}))

    def packages_in(self, folder):
        return sorted(self.plugin.backup.package_control.read_package_list(
            os.path.join(folder, "Package Control.sublime-settings")))

    def synced_packages(self, *packages):
        self.package_file(self.user, *packages)
        self.settings["Package Control.sublime-settings"]["installed_packages"] = list(packages)
        for name in packages:
            self.write(self.installed, name + ".sublime-package")
        self.synced("Package Control.sublime-settings")
        self.commands.clear()

    def test_packages_are_installed_and_removed(self):
        self.synced_packages("Package Control", "PackageSync", "Old", "Kept")
        self.package_file(self.remote, "Package Control", "PackageSync", "Kept", "New")
        self.sync()
        self.assertEqual(self.commands, [
            ("remove_packages", {"packages": ["Old"]})] + self.install_args("New"))
        self.assertEqual(sorted(self.package_list()), ["Kept", "New", "Package Control", "PackageSync"])
        self.assertEqual(self.packages_in(self.user), self.packages_in(self.remote))

    def test_concurrent_package_changes_are_merged(self):
        for newer in ("user", "remote"):
            with self.subTest(newer=newer):
                shutil.rmtree(os.path.join(self.base, "remote"), True)
                shutil.rmtree(self.user)
                os.makedirs(self.user)
                self.synced_packages("Package Control", "PackageSync", "A", "B", "C")
                sides = [(self.user, ("A", "B", "Local")), (self.remote, ("B", "C", "Remote"))]
                for folder, packages in sides:
                    self.package_file(folder, "Package Control", "PackageSync", *packages)
                path = os.path.join(getattr(self, newer), "Package Control.sublime-settings")
                os.utime(path, (os.path.getmtime(path) + 100,) * 2)
                self.settings["Package Control.sublime-settings"]["installed_packages"] = [
                    "Package Control", "PackageSync", "A", "B", "Local"]
                self.write(self.installed, "Local.sublime-package")
                self.sync()
                expected = ["B", "Local", "Package Control", "PackageSync", "Remote"]
                self.assertEqual(self.packages_in(self.user), expected)
                self.assertEqual(self.packages_in(self.remote), expected)
                self.assertEqual(sorted(self.package_list()), expected)
                self.assertEqual(self.commands, [
                    ("remove_packages", {"packages": ["A"]})] + self.install_args("Remote"))

    def test_joining_combines_packages_and_keeps_replaced_settings(self):
        self.synced("a.sublime-settings")
        os.remove(os.path.join(self.user, "PackageSync.last-run"))
        self.change(self.remote, "a.sublime-settings", "theirs")
        self.package_file(self.remote, "Package Control", "PackageSync", "Theirs")
        self.package_file(self.user, "Package Control", "PackageSync", "Mine")
        self.sync(override=True)
        expected = ["Mine", "Package Control", "PackageSync", "Theirs"]
        self.assertEqual(self.packages_in(self.user), expected)
        self.assertEqual(self.packages_in(self.remote), expected)
        self.assertNotIn("remove_packages", [name for name, args in self.commands])
        self.assertEqual(self.read(self.user, "a.sublime-settings"), "theirs")
        self.assertEqual(self.read(os.path.join(
            self.base, "PackageSync Backup", "replaced"), "a.sublime-settings"), "original")

    def test_lost_or_damaged_package_list_removes_nothing(self):
        packages = ["A", "Package Control", "PackageSync"]
        for damage in ("delete", "", "{}", '{"installed_packages": ["A'):
            with self.subTest(damage=damage):
                shutil.rmtree(os.path.join(self.base, "remote"), True)
                shutil.rmtree(self.user)
                os.makedirs(self.user)
                self.synced_packages(*packages)
                self.write(self.remote, "other.sublime-settings")
                path = os.path.join(self.remote, "Package Control.sublime-settings")
                if damage == "delete":
                    os.remove(path)
                else:
                    self.change(self.remote, "Package Control.sublime-settings", damage)
                self.sync()
                self.sync()
                self.assertEqual(self.packages_in(self.user), packages)
                self.assertEqual(self.commands, [])
                if damage == "delete":
                    self.assertEqual(self.packages_in(self.remote), packages)

    def test_remove_orphaned_setting_is_respected(self):
        self.synced_packages("Package Control", "PackageSync", "Old")
        self.settings["Package Control.sublime-settings"]["remove_orphaned"] = False
        self.package_file(self.remote, "Package Control", "PackageSync")
        self.sync()
        self.assertEqual(self.commands, [])

    def test_packagesync_never_removes_itself(self):
        self.synced_packages("Package Control", "PackageSync", "A")
        self.package_file(self.remote, "A")
        self.sync()
        self.assertEqual(self.commands, [])
        self.assertEqual(self.packages_in(self.user), ["A", "Package Control", "PackageSync"])

    # Choosing a sync folder

    def choose_folder(self, path):
        prompts, watched = [], []
        self.plugin.watcher.start = watched.append
        self.sublime.load_settings = lambda name, load=self.sublime.load_settings: types.SimpleNamespace(
            get=load(name).get, set=load(name).set, erase=load(name).erase,
            clear_on_change=lambda key: None, add_on_change=lambda key, callback: None)
        command = self.plugin.PsyncOnlineSyncFolderCommand()
        command.window = types.SimpleNamespace(
            show_input_panel=lambda title, text, *args: prompts.append(text))
        command.on_done(path)
        return prompts, watched

    def test_choosing_a_new_folder(self):
        path = os.path.join(self.base, "Dropbox", "PackageSync")
        prompts, watched = self.choose_folder(path)
        self.assertTrue(os.path.isdir(path))
        self.assertEqual((prompts, len(watched)), ([], 1))
        self.assertEqual(self.commands, [
            ("psync_online_sync", {"mode": ["pull", "push"], "override": False})])

    def test_choosing_a_folder_with_synced_settings(self):
        self.write(self.backup, "a.sublime-settings")
        prompts, watched = self.choose_folder(self.backup)
        self.assertEqual(self.commands, [
            ("psync_online_sync", {"mode": ["pull", "push"], "override": True})])

    def test_unsuitable_folders_are_refused(self):
        self.write(self.backup, "holiday.png")
        for path, suggestion in ((self.backup, os.path.join(self.backup, "PackageSync")),
                                 (self.user, self.user), ("relative", "relative")):
            prompts, watched = self.choose_folder(path)
            self.assertEqual((prompts, watched, self.commands), ([suggestion], [], []))
            self.assertEqual(len(self.dialogs), 1)
            self.dialogs.clear()

    def test_cloud_folders_are_found(self):
        cloud = self.plugin.cloud
        moved = os.path.join(self.base, "Moved")
        for path in (moved, os.path.join(self.base, ".dropbox"), os.path.join(self.base, "Nextcloud"),
                     os.path.join(self.base, "Library", "CloudStorage", "OneDrive-Personal")):
            os.makedirs(path)
        self.write(os.path.join(self.base, ".dropbox"), "info.json",
                   json.dumps({"personal": {"path": moved}}))
        environ, expanduser = dict(os.environ), os.path.expanduser
        self.addCleanup(os.environ.update, environ)
        self.addCleanup(setattr, os.path, "expanduser", expanduser)
        for name in ("APPDATA", "LOCALAPPDATA", "OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
            os.environ.pop(name, None)
        os.path.expanduser = lambda path: self.base
        found = [item for item in cloud.find_cloud_folders() if item[1].startswith(self.base)]
        self.assertEqual([name for name, path in found], ["Dropbox", "OneDrive", "Nextcloud"])
        self.assertEqual(found[0][1], moved)

    def test_newly_ignored_files_are_not_deleted(self):
        self.synced("a.sublime-settings", "b.sublime-settings")
        self.settings["PackageSync.sublime-settings"]["ignore_files"] = ["a.*"]
        self.sync()
        both = ["a.sublime-settings", "b.sublime-settings"]
        self.assertEqual(self.synced_user_files(), both)
        self.assertEqual(self.files(self.remote), both)


class MessagesTest(unittest.TestCase):
    """Package Control silently shows nothing if messages.json is wrong."""

    def test_all_messages_are_listed(self):
        with open(os.path.join(REPO, "messages.json"), "r", encoding="utf8") as f:
            messages = json.load(f)
        for name, path in messages.items():
            self.assertTrue(name == "install" or re.match(r"\d+\.\d+\.\d+$", name), name)
            self.assertEqual(path, "messages/%s.txt" % name)
        files = ["messages/" + name for name in os.listdir(os.path.join(REPO, "messages"))]
        self.assertEqual(sorted(messages.values()), sorted(files))


if __name__ == "__main__":
    unittest.main()
