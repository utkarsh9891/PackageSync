"""
Tests PackageSync in a real, portable Sublime Text on Windows or Linux.

    python run.py <Sublime Text folder> <Package Control.sublime-package> [<PackageSync release>.zip]

With a zip file of an earlier release, that one is installed first & then updated
while Sublime Text is running.

The Sublime Text folder must be a throwaway copy: a Data folder is created in it.
"""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ST = os.path.abspath(sys.argv[1])
DATA = os.path.join(ST, "Data")
USER = os.path.join(DATA, "Packages", "User")
INSTALLED = os.path.join(DATA, "Installed Packages")
WORK = tempfile.mkdtemp(prefix="psync_")
CMD, REMOTE, BACKUP = [os.path.join(WORK, n) for n in ("cmd", "remote", "backup")]
FOLDER, ARCHIVE, LIST = [os.path.join(BACKUP, n) for n in ("folder", "b.zip", "l.txt")]
METADATA = ('{"name": "%s", "version": "%s", "sublime_text": "*", '
            '"platforms": ["*"], "url": "", "description": ""}')
# Formatted the way Sublime Text does it, including the trailing commas
PACKAGE_LIST = ('{\n\t"installed_packages":\n\t[\n\t\t"Package Control",\n'
                '\t\t"PackageSync",\n\t\t"%s",\n\t],\n}\n')
failures = []


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf8", newline="") as f:
        f.write(text)


def read(path):
    with open(path, encoding="utf8", errors="replace") as f:
        return f.read()


def user(name):
    return os.path.join(USER, name + ".sublime-settings")


def console():
    path = os.path.join(CMD, "console.log")
    return read(path) if os.path.exists(path) else ""


def run(code, timeout=20):
    path = os.path.join(CMD, "%d" % time.time_ns())
    write(path + ".new", code)
    os.rename(path + ".new", path + ".cmd")
    end = time.time() + timeout
    while time.time() < end:
        if os.path.exists(path + ".result"):
            result = read(path + ".result")
            if result.startswith("ERROR"):
                raise RuntimeError(result)
            return ast.literal_eval(result)
        time.sleep(0.05)
    raise RuntimeError("Sublime Text did not answer")


def window(command):
    run("sublime.active_window().run_command(%r)" % command)


def wait(condition, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.25)
    return False


def check(name, passed, detail=""):
    print("%s  %s%s" % ("ok  " if passed else "FAIL", name, "" if passed else "  <- %s" % (detail,)), flush=True)
    if not passed:
        failures.append(name)


def installed_packages():
    return run('result = sublime.load_settings("Package Control.sublime-settings").get("installed_packages")')


def configure(**settings):
    values = dict(prompt_for_location=False, debug=True, preserve_packages=True, online_sync_interval=1,
                  include_files=["*.sublime-settings"], ignore_files=[], folder_backup_path=FOLDER,
                  zip_backup_path=ARCHIVE, list_backup_path=LIST)
    values.update(settings)
    # A unique value, to know for sure that these settings are in use
    values["test_marker"] = time.time_ns() // 1000 % 10 ** 9
    active = ('result = sublime.load_settings("PackageSync.sublime-settings").get("test_marker") == %d'
              % values["test_marker"])

    write(user("PackageSync"), json.dumps(values))
    if not wait(lambda: run(active), 10):
        print("note  Sublime Text has not noticed the changed settings file, using its API instead", flush=True)
        run('s = sublime.load_settings("PackageSync.sublime-settings")\n'
            'for key, value in %r.items():\n    s.set(key, value)\n'
            'sublime.save_settings("PackageSync.sublime-settings")' % (values,))
        if not wait(lambda: run(active), 5):
            raise RuntimeError("The settings are not in use")
    time.sleep(1)


def install_packagesync(release=None):
    files = {"package-metadata.json": METADATA % ("PackageSync", "0.0.1")}
    if release:
        with zipfile.ZipFile(release) as z:
            for name in z.namelist():
                if not name.endswith("/"):
                    files[name.split("/", 1)[1]] = z.read(name)
    else:
        for root, dirs, names in os.walk(REPO):
            dirs[:] = [d for d in dirs if d not in (".git", ".github", "tests", "__pycache__")]
            for name in names:
                path = os.path.join(root, name)
                with open(path, "rb") as f:
                    files[os.path.relpath(path, REPO).replace(os.sep, "/")] = f.read()

    with zipfile.ZipFile(os.path.join(INSTALLED, "PackageSync.sublime-package"), "w") as z:
        for name, content in files.items():
            z.writestr(name, content)


def update_packagesync():
    """Update in the same way as Package Control does."""
    ignore = ('s = sublime.load_settings("Preferences.sublime-settings")\n'
              's.set("ignored_packages", %r)\nsublime.save_settings("Preferences.sublime-settings")')
    ignored = run('result = sublime.load_settings("Preferences.sublime-settings").get("ignored_packages") or []')
    run(ignore % (ignored + ["PackageSync"],))
    time.sleep(2)
    install_packagesync()
    time.sleep(1)
    run(ignore % (ignored,))
    wait(lambda: run(LOADED), 20)
    time.sleep(2)
    # Everything has to be the new version, including the helper modules
    check("update takes effect without a restart", run(
        'm = sys.modules.get("PackageSync.PackageSync")\n'
        'result = bool(m) and hasattr(m, "backup") and hasattr(m.sync, "Sync")'),
        console()[-900:])


def set_up():
    for path in (USER, INSTALLED, CMD, REMOTE, BACKUP):
        os.makedirs(path)
    driver = os.path.join(DATA, "Packages", "PsyncDriver")
    os.makedirs(driver)
    shutil.copy(os.path.join(os.path.dirname(__file__), "driver.py"), driver)
    if os.path.exists(os.path.join(REPO, ".python-version")):
        # Has to run in the same plugin host as PackageSync
        shutil.copy(os.path.join(REPO, ".python-version"), driver)
    shutil.copy(sys.argv[2], os.path.join(INSTALLED, "Package Control.sublime-package"))
    if os.environ.get("PSYNC_CA_BUNDLE"):
        shutil.copy(os.environ["PSYNC_CA_BUNDLE"], os.path.join(USER, "Package Control.user-ca-bundle"))

    install_packagesync(sys.argv[3] if len(sys.argv) > 3 else None)
    with zipfile.ZipFile(os.path.join(INSTALLED, "Mine.sublime-package"), "w") as z:
        z.writestr("package-metadata.json", METADATA % ("Mine", "1.0.0"))

    write(user("Package Control"), json.dumps(
        {"installed_packages": ["Mine", "Package Control", "PackageSync"], "auto_upgrade": False}))
    write(user("Preferences"), '{"update_check": false, "hot_exit": false}')
    write(user("Extra"), '{"mine": 1}')
    write(user("PackageSync"), "{}")


LOADED = ('m = sys.modules.get("PackageSync.PackageSync")\n'
          'result = bool(m and hasattr(m, "sync_queue") and sublime.active_window())')


def start(loaded=LOADED):
    name = "sublime_text.exe" if os.name == "nt" else "sublime_text"
    process = subprocess.Popen(
        [os.path.join(ST, name), "--multiinstance", "-n"], env=dict(os.environ, PSYNC_TEST_DIR=CMD))
    seen = 0
    end = time.time() + 60
    while seen < 8 and time.time() < end:
        try:
            seen = seen + 1 if run(loaded, 5) else 0
        except RuntimeError:
            seen = 0
        time.sleep(0.4)
    if seen < 8:
        raise RuntimeError("PackageSync has not been loaded")
    # Confirm all dialogs, instead of waiting for a click
    run("sublime.ok_cancel_dialog = lambda *args, **kwargs: True\n"
        "sublime.test_dialogs = []\n"
        "sublime.error_message = sublime.test_dialogs.append")
    return process


def test_backups():
    configure()
    write(os.path.join(FOLDER, "stale.txt"), "old")
    write(ARCHIVE, "old")
    write(LIST, "old")
    for kind in ("folder", "zip", "list"):
        window("psync_local_backup_" + kind)
    time.sleep(1)
    names = sorted(os.listdir(FOLDER))
    check("folder backup replaces the old one", "Extra.sublime-settings" in names and "stale.txt" not in names, names)
    check("zip backup replaces the old one", zipfile.is_zipfile(ARCHIVE)
          and "Extra.sublime-settings" in zipfile.ZipFile(ARCHIVE).namelist())
    check("list backup replaces the old one", "Mine" in read(LIST), read(LIST))
    check("backups leave no temporary files", not [n for n in os.listdir(BACKUP) if "psync" in n], os.listdir(BACKUP))

    check("previous backups are kept",
          os.path.exists(os.path.join(BACKUP, "folder (previous 1)", "stale.txt"))
          and read(os.path.join(BACKUP, "b (previous 1).zip")) == "old"
          and read(os.path.join(BACKUP, "l (previous 1).txt")) == "old", os.listdir(BACKUP))

    os.remove(user("Extra"))
    window("psync_local_restore_zip")
    check("restoring its own zip works", wait(lambda: os.path.exists(user("Extra")), 10), console()[-600:])
    time.sleep(2)


def test_settings_window():
    run('sublime.active_window().run_command("edit_settings", {"base_file": '
        '"${packages}/PackageSync/PackageSync.sublime-settings", "default": "{\\n\\t$0\\n}\\n"})')
    names = 'result = [[v.file_name() or v.name() for v in w.views()] for w in sublime.windows()]'
    check("settings open side by side", wait(lambda: any(
        len([n for n in views if n and "PackageSync.sublime-settings" in n]) == 2 for views in run(names)), 10), run(names))
    run('for w in sublime.windows():\n'
        '    if any("PackageSync.sublime-settings" in (v.file_name() or "") for v in w.views()):\n'
        '        w.run_command("close_window")')
    time.sleep(1)


def test_damaged_backup():
    shutil.rmtree(FOLDER)
    write(os.path.join(FOLDER, "Package Control.sublime-settings"), '{"installed_packages": ["Pack')
    write(os.path.join(FOLDER, "Extra.sublime-settings"), '{"mine": "from backup"}')
    configure(preserve_packages=False)
    window("psync_local_restore_folder")
    time.sleep(2)
    check("damaged backup changes nothing", "from backup" not in read(user("Extra"))
          and "Mine" in installed_packages(), os.listdir(USER))
    dialogs = run("result = sublime.test_dialogs")
    check("damaged backup is reported", len(dialogs) == 1 and "Error while restoring" in dialogs[0], dialogs)


def test_restore(kind, preserve, package):
    shutil.rmtree(FOLDER, True)
    write(os.path.join(FOLDER, "Package Control.sublime-settings"), PACKAGE_LIST % package)
    write(os.path.join(FOLDER, "Preferences.sublime-settings"),
          '{"update_check": false, "hot_exit": false, "restored": "%s"}' % package)
    if os.environ.get("PSYNC_CA_BUNDLE"):
        shutil.copy(os.environ["PSYNC_CA_BUNDLE"], os.path.join(FOLDER, "Package Control.user-ca-bundle"))
    with zipfile.ZipFile(ARCHIVE, "w") as z:
        for name in os.listdir(FOLDER):
            z.write(os.path.join(FOLDER, name), name)
    write(LIST, PACKAGE_LIST % package)
    write(user("Extra"), '{"mine": 1}')
    configure(preserve_packages=preserve)

    name = "%s restore, preserve_packages=%s: " % (kind, preserve)
    window("psync_local_restore_" + kind)
    target = os.path.join(INSTALLED, package + ".sublime-package")
    check(name + "missing package gets installed", wait(lambda: os.path.exists(target), 45), console()[-900:])
    time.sleep(3)
    packages = installed_packages()
    check(name + "package list", package in packages and ("Mine" in packages) == preserve, packages)
    if kind != "list":
        check(name + "settings restored", package in read(user("Preferences")), read(user("Preferences")))
        check(name + "other settings", os.path.exists(user("Extra")) == preserve)
    check(name + "PackageSync settings kept", "folder_backup_path" in read(user("PackageSync")))


def test_locked_file():
    shutil.rmtree(FOLDER)
    write(os.path.join(FOLDER, "Locked.sublime-settings"), '{"from": "backup"}')
    write(user("Locked"), '{"from": "user"}')
    write(user("Extra"), '{"mine": 1}')
    configure(preserve_packages=False)
    # Windows refuses to replace or delete a file which another program has open
    with open(user("Locked")):
        window("psync_local_restore_folder")
        time.sleep(2)
    content = read(user("Locked"))
    check("restore over an open file loses nothing", '"from"' in content and
          ("backup" in content or os.path.exists(user("Extra"))), (content, os.listdir(USER)))
    check("restore over an open file leaves no temporary files",
          not [n for n in os.listdir(USER) if "psync-" in n], os.listdir(USER))


def test_online_sync():
    write(user("Extra"), '{"mine": 1}')
    # Without this file, installing packages would add noise
    configure(online_sync_folder=REMOTE, online_sync_enabled=True, ignore_files=["Package Control*"])
    run("m = sys.modules['PackageSync.PackageSync']\nm.watcher.start(m.settings.get_psync_settings())")
    sync = 'sublime.run_command("psync_online_sync", {"mode": ["pull", "push"]})'
    run(sync)
    remote = os.path.join(REMOTE, "Extra.sublime-settings")
    check("sync pushes the settings", wait(lambda: os.path.exists(remote), 15), console()[-600:])
    time.sleep(4)

    before = sorted(n for n in os.listdir(USER) if n.endswith(".sublime-settings"))
    away = REMOTE + "-away"
    shutil.copytree(REMOTE, away)
    for name in os.listdir(REMOTE):
        os.remove(os.path.join(REMOTE, name))
    time.sleep(4)
    run(sync)
    time.sleep(2)
    after = sorted(n for n in os.listdir(USER) if n.endswith(".sublime-settings"))
    check("emptied sync folder deletes nothing", before == after, (before, after))

    for name in os.listdir(away):
        shutil.copy2(os.path.join(away, name), REMOTE)
    time.sleep(4)
    os.remove(remote)
    check("file deleted elsewhere is deleted here", wait(lambda: not os.path.exists(user("Extra")), 15))
    kept = os.path.join(DATA, "PackageSync Backup", "deleted", "Extra.sublime-settings")
    check("a copy of the deleted file is kept", os.path.exists(kept))


def sync_settings():
    return sorted(n for n in os.listdir(USER) if n.endswith(".sublime-settings"))


def test_define_sync_folder():
    global REMOTE
    configure(online_sync_enabled=False)
    REMOTE = os.path.join(WORK, "cloud", "PackageSync")
    run("m = sys.modules['PackageSync.PackageSync']\n"
        "m.PsyncOnlineSyncFolderCommand(sublime.active_window()).on_done(%r)"
        % os.path.join("$PSYNC_TEST_DIR", "..", "cloud", "PackageSync"))
    package_list = os.path.join(REMOTE, "Package Control.sublime-settings")
    check("new sync folder is created and filled", wait(lambda: os.path.exists(package_list), 20), console()[-900:])
    time.sleep(3)
    write(user("AddedLater"), "{}")
    check("changes are synced without a restart", wait(
        lambda: os.path.exists(os.path.join(REMOTE, "AddedLater.sublime-settings")), 15), console()[-900:])


def test_sync_packages():
    path = os.path.join(REMOTE, "Package Control.sublime-settings")
    time.sleep(3)
    settings = json.loads(run("result = sublime.encode_value(sublime.decode_value(open(%r, encoding='utf8').read()))" % path))
    settings["installed_packages"] = [n for n in settings["installed_packages"] if n != "Jinja2"] + ["Pretty JSON"]
    write(path, json.dumps(settings))
    installed, removed = [os.path.join(INSTALLED, n + ".sublime-package") for n in ("Pretty JSON", "Jinja2")]
    check("package added elsewhere gets installed", wait(lambda: os.path.exists(installed), 60), console()[-900:])
    if removable:
        check("package removed elsewhere gets uninstalled", wait(lambda: not os.path.exists(removed), 20), console()[-900:])
    time.sleep(4)
    packages = installed_packages()
    check("synced package list is used", "Pretty JSON" in packages and "Jinja2" not in packages, packages)
    check("own packages are never touched", {"Package Control", "PackageSync"} <= set(packages)
          and os.path.exists(os.path.join(INSTALLED, "PackageSync.sublime-package")), packages)


def test_deleted_while_closed(process):
    time.sleep(3)
    remote = os.path.join(REMOTE, "AddedLater.sublime-settings")
    check("file is synced before closing", os.path.exists(remote))
    process.terminate()
    process.wait(20)
    time.sleep(2)
    os.remove(user("AddedLater"))
    process = start()
    check("file deleted while closed is deleted elsewhere", wait(lambda: not os.path.exists(remote), 20), console()[-900:])
    time.sleep(4)
    check("file deleted while closed does not come back", not os.path.exists(user("AddedLater")), sync_settings())
    return process


def main():
    global removable
    set_up()
    if len(sys.argv) > 3:
        # The earlier release may be in a plugin host which can not be reached
        process = start("result = bool(sublime.active_window())")
        time.sleep(8)
        update_packagesync()
    else:
        process = start()
    # Package Control 3 has no command to remove packages. In another plugin host,
    # it removes them when Sublime Text is started the next time.
    with zipfile.ZipFile(sys.argv[2]) as z:
        version = json.loads(z.read("package-metadata.json").decode())["version"]
    removable = not version.startswith("3") or run(
        'result = "Package Control.package_control.package_cleanup" in sys.modules')
    print("Sublime Text %s, Python %s" % tuple(run("result = (sublime.version(), sys.version.split()[0])")), flush=True)
    try:
        test_settings_window()
        test_backups()
        test_damaged_backup()
        test_restore("zip", True, "INI")
        test_restore("list", True, "Case Conversion")
        test_locked_file()
        test_restore("folder", False, "Jinja2")
        test_online_sync()
        test_define_sync_folder()
        test_sync_packages()
        process = test_deleted_while_closed(process)
    finally:
        process.terminate()
    if failures:
        print("\nConsole:\n" + console()[-6000:])
        sys.exit("%d checks failed" % len(failures))


if __name__ == "__main__":
    main()
