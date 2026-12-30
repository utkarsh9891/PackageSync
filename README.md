# PackageSync

Keep your [Sublime Text](https://www.sublimetext.com) packages and settings the same on all your machines, or back them up and restore them anywhere.

+ __Sync online__ through any application that syncs a folder, such as Dropbox, Google Drive, OneDrive or Syncthing.
+ __Back up and restore__ using a single zip file, a folder, or just the list of your packages.

PackageSync works with Sublime Text 3 and 4 on Windows, macOS and Linux. It relies on [Package Control](https://packagecontrol.io) to install the packages themselves.

## What is included

+ __Your settings:__ the files in your `Packages/User` folder, such as preferences, key bindings, snippets, build systems and package settings.
+ __Your list of packages:__ everything you have installed with Package Control. The packages are downloaded again on the other machine, so it needs an internet connection.

Packages you have added manually, without Package Control, are __not__ included.

> __Passwords and tokens:__ some packages store these in their settings. PackageSync copies the files as they are, without encryption. Keep your backups and sync folder private, or add such files to `ignore_files` before your first backup or sync.

## Installation

1. If you do not already have Package Control, [install it](https://packagecontrol.io/installation) first.
2. Open the command palette with <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>P</kbd> (<kbd>Cmd</kbd>+<kbd>Shift</kbd>+<kbd>P</kbd> on a Mac) and run `Package Control: Install Package`.
3. Select `PackageSync`.

## Usage

All commands are available in the command palette, where they start with `PackageSync:`, and in the menu under `Tools > PackageSync`. Messages appear in the status bar and in the console (`View > Show Console`).

### Sync online

PackageSync only needs a folder on your disk. Your syncing application takes care of the rest. If that application can remove local copies to free up space, set the folder to always be available on the device.

1. __On the first machine,__ run `PackageSync: Sync Online - Define Online Sync Folder`. Choose one of the cloud folders it finds, or enter any other path. PackageSync needs a folder of its own.
2. __On every other machine,__ wait until the folder has been downloaded completely. Then run the same command, choose the same folder and confirm that you want to use its settings.

From then on, changes are synced within seconds while Sublime Text is open, and each time it starts.

The following commands all start with `PackageSync: Sync Online`:

| Command | What it does |
| --- | --- |
| `Define Online Sync Folder` | Chooses the folder and turns online sync on. |
| `Enable Syncing`, `Disable Syncing` | Turns online sync on or off on this machine. No files are deleted. |
| `Push Settings to Online Sync Folder` | Sends changes from this machine, without fetching any. |
| `Pull Settings from Online Sync Folder` | Fetches changes from your other machines, without sending any. |

Good to know:

+ When a machine joins, its settings are replaced by the synced ones. The packages of both are combined.
+ __If you remove a package on one machine, it is uninstalled on the others too.__ To prevent this, set `remove_orphaned` to `false` in the Package Control settings.
+ If a file has changed on two machines, the newer version is used. Changes to the list of packages are merged.
+ PackageSync keeps a copy of any settings it replaces when a machine joins, and of any files that online sync deletes later. You can find them in the `PackageSync Backup` folder, next to your `Packages` folder. It does not keep older versions of files that are updated by a normal sync, so make a backup from time to time.
+ If all files disappear from the sync folder, nothing is synced and your settings are left untouched. To start again with an empty folder, define the sync folder again.
+ If the sync folder itself cannot be found, online sync is turned off. Run `Enable Syncing` once the folder is back.

### Back up and restore

Run one of the `PackageSync: Backup/Restore` commands, then confirm the suggested path or enter another one.

| Backup | Contains |
| --- | --- |
| Packages to zip (recommended) | Your settings and list of packages, in a single file |
| Packages to folder | The same, as a folder |
| Installed packages list only | Your list of packages |

Close all open `*.sublime-settings` files before you restore a backup. Package Control then downloads any missing packages.

By default, restoring keeps your existing packages and settings, and only overwrites the settings that are part of the backup. To change this, see `preserve_packages` below.

## Settings

Open the settings with `Preferences: PackageSync Settings` in the command palette, or from the menu under `Preferences > Package Settings > PackageSync`. Paths may contain environment variables and `~` for your home folder, so the same settings can work on every machine.

| Setting | Default | Description |
| --- | --- | --- |
| `prompt_for_location` | `true` | Ask where to back up to or restore from. If `false`, the paths below are used. |
| `zip_backup_path` | `""` | Path of the zip backup. If empty, `SublimePackagesBackup.zip` on your desktop. |
| `folder_backup_path` | `""` | Path of the folder backup. If empty, `SublimePackagesBackup` on your desktop. |
| `list_backup_path` | `""` | Path of the package list. If empty, `SublimePackagesList.txt` on your desktop. |
| `previous_backups_to_keep` | `3` | Number of earlier backups to keep, named `... (previous 1)` and so on. Use `0` to replace the existing backup instead. |
| `preserve_packages` | `true` | Keep existing packages and settings when restoring. If `false`, everything that is not part of the backup is __removed__. |
| `include_files` | see below | Patterns of files to back up and sync, such as `*.sublime-*`. |
| `ignore_files` | see below | Patterns of files to leave out. Takes precedence over `include_files`. |
| `ignore_dirs` | see below | Names of folders to leave out. |
| `online_sync_enabled` | `false` | Turn online sync on or off. Define the sync folder first. |
| `online_sync_folder` | `""` | The folder used for online sync. |
| `online_sync_interval` | `5` | How often to check for changes, in seconds. |
| `sync_package_sync_settings` | `false` | Also sync the settings of PackageSync itself. They replace those on your other machines, including the sync folder. |
| `debug` | `false` | Show all activity in the console. |

All default patterns are listed in the [default settings](https://github.com/utkarsh9891/PackageSync/blob/master/PackageSync.sublime-settings). Patterns for files support [wildcards](https://docs.python.org/3/library/fnmatch.html). To sync other types of files from your `User` folder, add their extension to `include_files`. A list in your own settings replaces the default one, so copy the default patterns as well.

## Help and feedback

If something does not work, set `debug` to `true` and check the console (`View > Show Console`) for details.

For problems, questions and ideas, please [open an issue](https://github.com/utkarsh9891/PackageSync/issues). To see what is new, read the [changelog](https://github.com/utkarsh9891/PackageSync/blob/master/CHANGELOG.md).

## Contributing

Contributions are welcome! PackageSync is a side project with limited time for maintenance, so any help is appreciated, whether it is a pull request, a well-described issue or testing on your machine. See [CONTRIBUTING.md](https://github.com/utkarsh9891/PackageSync/blob/master/CONTRIBUTING.md) to get started.

## License

PackageSync is released under the [MIT License](https://github.com/utkarsh9891/PackageSync/blob/master/LICENSE.md).
