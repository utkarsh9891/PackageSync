# PackageSync

Keep your [Sublime Text](https://www.sublimetext.com) packages & settings the same on all your machines, or back them up and restore them anywhere.

+ __Sync online__ through any application which syncs a folder, such as Dropbox, Google Drive, OneDrive or Syncthing.
+ __Back up & restore__ with a single zip file, a folder, or just the list of your packages.

Works with Sublime Text 3 & 4 on Windows, macOS & Linux. [Package Control](https://packagecontrol.io) is needed to install the packages themselves.

## Installation

1. [Install Package Control](https://packagecontrol.io/installation), if you have not done so.
2. Open the command palette with <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>P</kbd> (<kbd>Cmd</kbd>+<kbd>Shift</kbd>+<kbd>P</kbd> on a Mac) & run `Package Control: Install Package`.
3. Select `PackageSync`.

## Usage

All commands are in the command palette, starting with `PackageSync:`, and in the menu `Tools -> PackageSync`.

### Sync online

PackageSync only needs a folder on your disk, and leaves the rest to your syncing application. If that application can free up space by removing local copies, set the folder to be always available on the device.

1. __First machine:__ run `PackageSync: Sync Online - Define Online Sync Folder`. Choose one of the cloud folders which were found, or enter any other path. PackageSync needs a folder of its own.
2. __Other machines:__ wait until the folder has been downloaded completely. Then define the same folder & confirm that its settings are to be used.

Good to know:

+ When a machine joins, its settings are replaced by the synced ones. The packages of both are combined.
+ __A package which you remove on one machine is uninstalled on the others too.__ Set `remove_orphaned` to `false` in the settings of Package Control to prevent this.
+ If a file has been changed on two machines, the newer one is used. Changes to the list of packages are merged.
+ Files which online sync deletes or replaces when joining are kept in the folder `PackageSync Backup`, next to your Packages folder.
+ If the sync folder is empty or unavailable, nothing is synced & your settings are left untouched.

### Back up & restore

| Backup | Contains |
| --- | --- |
| Zip (recommended) | settings & list of packages |
| Folder | the same, as a folder |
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

The [default settings](PackageSync.sublime-settings) list all patterns. They support [wildcards](https://docs.python.org/3/library/fnmatch.html). To sync other files from your User folder, such as snippets in a format of your own, add their extension to `include_files`.

## Help & feedback

Please [open an issue](https://github.com/utkarsh9891/PackageSync/issues) for problems, questions & ideas. See the [changelog](CHANGELOG.md) for what is new.

## Contributing

Contributors are welcome! PackageSync is a side project with limited time for maintenance, so any help is appreciated, be it a pull request, a well described issue or testing on your machine. See [CONTRIBUTING.md](CONTRIBUTING.md) to get started.

## License

[MIT](LICENSE.md)
