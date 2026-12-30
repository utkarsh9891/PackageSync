# PackageSync

Keep your [Sublime Text](https://www.sublimetext.com) packages & settings the same on all your machines, or back them up and restore them anywhere.

+ __Sync online__ through any application which syncs a folder, such as Dropbox, Google Drive, OneDrive or Syncthing.
+ __Back up & restore__ with a single zip file, a folder, or just the list of your packages.

Works with Sublime Text 3 & 4 on Windows, macOS & Linux. [Package Control](https://packagecontrol.io) is needed to install the packages themselves.

## What is included

+ __Your settings:__ the files in your `Packages/User` folder, such as preferences, key bindings, snippets, build systems & the settings of your packages.
+ __The list of packages__ which you have installed with Package Control. It downloads them again on the other machine, so an internet connection is needed.

Packages which you have added by hand, without Package Control, are __not__ included.

> __Passwords & tokens:__ some packages store them in their settings. PackageSync copies those files as they are, without encryption. Keep your backups & sync folder private, or add such files to `ignore_files` before the first backup or sync.

## Installation

1. [Install Package Control](https://packagecontrol.io/installation), if you have not done so.
2. Open the command palette with <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>P</kbd> (<kbd>Cmd</kbd>+<kbd>Shift</kbd>+<kbd>P</kbd> on a Mac) & run `Package Control: Install Package`.
3. Select `PackageSync`.

## Usage

All commands are in the command palette, starting with `PackageSync:`, and in the menu `Tools -> PackageSync`. Messages are shown in the status bar & the console (`View -> Show Console`).

### Sync online

PackageSync only needs a folder on your disk, and leaves the rest to your syncing application. If that application can free up space by removing local copies, set the folder to be always available on the device.

1. __First machine:__ run `PackageSync: Sync Online - Define Online Sync Folder`. Choose one of the cloud folders which were found, or enter any other path. PackageSync needs a folder of its own.
2. __Other machines:__ wait until the folder has been downloaded completely. Then run the same command, choose the same folder & confirm that its settings are to be used.

From then on, changes are synced within seconds while Sublime Text is open, and whenever it starts.

These commands start with `PackageSync: Sync Online`:

| Command | What it does |
| --- | --- |
| `Define Online Sync Folder` | Choose the folder & turn online sync on. |
| `Enable Syncing`, `Disable Syncing` | Turn online sync on or off on this machine. No files are deleted. |
| `Push Settings to Online Sync Folder` | Only send the changes of this machine. |
| `Pull Settings from Online Sync Folder` | Only fetch the changes of the other machines. |

Good to know:

+ When a machine joins, its settings are replaced by the synced ones. The packages of both are combined.
+ __A package which you remove on one machine is uninstalled on the others too.__ Set `remove_orphaned` to `false` in the settings of Package Control to prevent this.
+ If a file has been changed on two machines, the newer one is used. Changes to the list of packages are merged.
+ The folder `PackageSync Backup`, next to your Packages folder, keeps a copy of files which are replaced when a machine joins, and of files which online sync deletes later on. Later changes to a file are not kept, so make a backup now & then.
+ If all files disappear from the sync folder, nothing is synced & your settings are left untouched. To start again with an empty folder, define the sync folder once more.
+ If the sync folder itself can not be found, online sync is turned off. Run `Enable Syncing` once the folder is back.

### Back up & restore

Run one of the `PackageSync: Backup/Restore - ...` commands & confirm the suggested path, or enter another one.

| Backup | Contains |
| --- | --- |
| Packages to zip (recommended) | settings & list of packages |
| Packages to folder | the same, as a folder |
| Installed packages list only | list of packages |

After restoring, Package Control downloads the missing packages. Please close all open `*.sublime-settings` files before you restore.

Your existing packages & settings are kept by default. Settings which are part of the backup are overwritten. See `preserve_packages` below.

## Settings

Open them with `Preferences: PackageSync Settings` in the command palette, or `Preferences -> Package Settings -> PackageSync` in the menu. All paths may contain `~` for your home folder & environment variables, so that the same settings work on every machine.

| Setting | Default | Description |
| --- | --- | --- |
| `prompt_for_location` | `true` | Ask where to back up to or restore from. If `false`, the paths below are used. |
| `zip_backup_path` | `""` | Path of the zip backup. If empty, `SublimePackagesBackup.zip` on your desktop. |
| `folder_backup_path` | `""` | Path of the folder backup. If empty, `SublimePackagesBackup` on your desktop. |
| `list_backup_path` | `""` | Path of the list of packages. If empty, `SublimePackagesList.txt` on your desktop. |
| `previous_backups_to_keep` | `3` | How many earlier backups to keep as `... (previous 1)` & so on. Use `0` to replace the backup instead. |
| `preserve_packages` | `true` | Keep existing packages & settings when restoring. If `false`, everything which is not part of the backup is __removed__. |
| `include_files` | see below | Patterns of the files to back up & sync, such as `*.sublime-*`. |
| `ignore_files` | see below | Patterns of the files to leave out. Takes precedence over `include_files`. |
| `ignore_dirs` | see below | Names of the folders to leave out. |
| `online_sync_enabled` | `false` | Turn online sync on or off. Define the sync folder first. |
| `online_sync_folder` | `""` | The folder used for online sync. |
| `online_sync_interval` | `5` | How often to check for changes, in seconds. |
| `sync_package_sync_settings` | `false` | Also sync the settings of PackageSync itself. They replace those on your other machines, including the sync folder. |
| `debug` | `false` | Show all activity in the console. |

The [default settings](https://github.com/utkarsh9891/PackageSync/blob/master/PackageSync.sublime-settings) list all patterns. They support [wildcards](https://docs.python.org/3/library/fnmatch.html). To sync other files from your User folder, such as snippets in a format of your own, add their extension to `include_files`. A list in your own settings replaces the default one, so copy the default patterns as well.

## Help & feedback

If something does not work, set `debug` to `true` & look at the console (`View -> Show Console`).

Please [open an issue](https://github.com/utkarsh9891/PackageSync/issues) for problems, questions & ideas. See the [changelog](https://github.com/utkarsh9891/PackageSync/blob/master/CHANGELOG.md) for what is new.

## Contributing

Contributors are welcome! PackageSync is a side project with limited time for maintenance, so any help is appreciated, be it a pull request, a well described issue or testing on your machine. See [CONTRIBUTING.md](https://github.com/utkarsh9891/PackageSync/blob/master/CONTRIBUTING.md) to get started.

## License

[MIT](https://github.com/utkarsh9891/PackageSync/blob/master/LICENSE.md)
