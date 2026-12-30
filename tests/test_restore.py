"""
Tests for the restore operations, using a minimal fake of the Sublime Text API.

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
    def __init__(self, values):
        self.values = values

    def get(self, key, default=None):
        # Sublime Text returns copies
        return json.loads(json.dumps(self.values.get(key, default)))

    def set(self, key, value):
        self.values[key] = value


def fake_decode_value(text):
    text = re.sub(r"//[^\n]*", "", text)
    return json.loads(re.sub(r",(\s*[\]}])", r"\1", text)) if text.strip() else None


class RestoreTest(unittest.TestCase):

    def setUp(self):
        self.base = tempfile.mkdtemp()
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

    def write(self, folder, name, text="{}"):
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf8") as f:
            f.write(text)
        return path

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


if __name__ == "__main__":
    unittest.main()
