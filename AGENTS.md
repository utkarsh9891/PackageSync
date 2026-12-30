# Notes for coding agents

PackageSync is a Sublime Text plugin which syncs & restores the User folder and the list of installed packages. A mistake can delete the settings or uninstall the packages of its users, on all of their machines. See [CONTRIBUTING.md](CONTRIBUTING.md) for the structure, the tests & how to release.

Run `python3 -m unittest discover tests` after every change.

## Rules

- Python 3.3 syntax only: no f-strings, `:=` or variable annotations. Sublime Text 3 can not even load the file otherwise.
- Never rename commands (`psync_*`) or settings. Users have them in their key bindings & settings.
- Do not create a tag or release unless asked to. Package Control ships every tag to all users.

## Never lose data

- Write files with `files.replace_file` or `files.replace_folder`. Never delete first & copy afterwards.
- Read & check everything before changing anything.
- An empty or missing sync folder does not mean that the user has deleted everything. The syncing application may still be downloading.
- Never treat an unreadable package list as an empty one. Package Control uninstalls every package which is not on the list.

## Pitfalls

- Settings files are not valid JSON. Read them with `files.read_settings_file`, as they contain comments & trailing commas.
- Package Control 4 may run in another plugin host (process) than PackageSync, so its modules are not always in `sys.modules`. Its commands always work.
- Never pass an empty list to the commands `install_packages` or `remove_packages`. The former then installs every package which exists.
- `satisfy_packages` ignores the setting `remove_orphaned` & can remove Package Control itself. Do not use it.
- Sublime Text 3 may not notice that a settings file has changed on disk, and overwrites it later with what it has in memory. Change the settings in memory as well.
- `sublime.run_command` ignores unknown commands without an error.
- After an update, Sublime Text only reloads `PackageSync.py`. It has to forget the helper modules itself, see the top of that file.
- Files outside of `Packages/User` but inside of `Packages` are loaded as plugins. Never put copies or temporary files there.
