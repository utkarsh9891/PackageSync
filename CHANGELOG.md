# Changelog

## 3.0.1 (2026-12-30)

- The message shown after installing PackageSync now explains how to get started.
- The documentation describes what is included, all commands for online sync and
  what happens if the sync folder is empty or missing.

## 3.0.0 (2026-12-30)

Sublime Text 2 is no longer supported. PackageSync has not worked there since
version 2.1.0. Nothing changes for Sublime Text 3 & 4: your settings, commands,
key bindings and backups keep working.

This release tidies up the code after many years. You may also notice:

- The settings open side by side with the defaults, also from the command palette
  with "Preferences: PackageSync Settings".
- When asked for a location, the path from your settings is suggested.
- No copies of your settings are left in the temporary folder anymore.
- Zip backups are smaller.
- The documentation is shorter and up to date.

PackageSync is a side project, and contributors are very welcome:
https://github.com/utkarsh9891/PackageSync/blob/master/CONTRIBUTING.md

## 2.2.0 (2026-12-30)

Please note these changes to how packages are synced online:

- Packages which you remove on one machine are now uninstalled on your other
  synced machines as well. New packages are installed there without a restart.
  To keep them, set "remove_orphaned" to false in Package Control's settings.
- When a machine joins a sync folder, the packages of both are combined, so that
  nothing is uninstalled. Settings which are replaced on that machine are kept in
  "PackageSync Backup/replaced", next to your Packages folder.
- Packages which were changed on two machines at the same time are merged.

New:

- Choose from the cloud folders on your machine when defining the sync folder.
- The last 3 previous backups are kept next to a new one. Change this with the
  setting "previous_backups_to_keep".
- Paths in the settings may contain ~ and environment variables.
- PackageSync now tells you whether a backup, restore or sync has worked.

Fixes for online sync:

- Files deleted while Sublime Text is closed no longer come back.
- Changes are synced right after defining the sync folder, without a restart.
- A single file which can not be synced no longer stops all others.

If a backup or restore fails right after updating to 2.1.2, please restart Sublime
Text once. From this version on, updates no longer need a restart.

## 2.1.2 (2026-12-30)

Fixes for restoring backups, mainly on Sublime Text 4:

- Restoring works again for settings files with trailing commas or comments,
  which is how Sublime Text itself writes them.
- Missing packages are installed again after a restore on Sublime Text 4.
- A damaged backup is now rejected before any of your settings are changed.
- "Restore Installed Packages List Only" now respects "preserve_packages". By
  default, it adds to your installed packages instead of replacing them.

Fixes for losing settings:

- Online sync no longer deletes your settings if the sync folder is empty or
  unavailable, e.g. because Dropbox has not finished downloading.
- Files deleted by online sync are kept in "PackageSync Backup/deleted", next
  to your Packages folder.
- Adding a file to "ignore_files" no longer deletes it when syncing.
- A failed restore no longer leaves you without any settings.
- A failed backup no longer deletes your previous backup.

## 2.1.1 (2018-03-24)

You now have support to sync your PackageSync settings across devices as well. Do use this with caution though!!!

## 2.1.0 (2018-03-15)

PackageSync now has reduced logging in the Sublime Text console. If you want to see all of PackageSync's logs, then set the `debug` option to `true` in PackageSync.sublime-settings.

## 2.0.0 (2015-07-28)

PackageSync now supports online syncing of packages as well.
This requires you being signed in into Google Drive, DropBox or the likes.

## 1.4.0 (2015-07-08)

PackageSync now allows user to determine if they want to preserve or overrite
the existing packages during restore operation. This is controlled via the
setting "preserve_packages"

## 1.3.2 (2015-07-07)

Bug Fixes:
- Package Control.sublime-settings was not being restored:
    Fix: The restore operation for this file would be performed in a delayed
	manner in order to allow installation of missing/new packages.


Feature to Come:
The next release would be published soon. It would allow users to restore from
existing backups without the worry of already present packages getting removed.
This was currently a limitation of PackageSync that had not yet crossed my mind.

## 1.3.1 (2015-07-06)

Bug Fixes:
- PackageSync was getting removed upon restoring to fresh machine:
    Fix: PackageSync would always be a part of the sync operation.

- Restore from folder always user default path of user desktop:
    Fix: Now default path is used if prompt is off & path provided
    in settings is false.

- User settings for PackageSync were getting removed upon restore:
    Fix: PackageSync now ensures that the user settings for itself
    are maintained across sync operations.

## 1.3.0 (2015-07-03)

File inclusion & exclusion list has been restructured.

By default, files of the following format are included:
- *.sublime-* (with the exclusion of *.sublime-package)
- *.tmLanguage
- *.tmTheme
- *.tmPreferences
- *.json
- *.png
- *.txt
- *.py
- *.md

By default, files of the following format are ignored:
- *.sublime-package (The packages are installed via Package Control
       when restoring the backup.)
- *.DS_Store
- Package Control.last-run
- Package Control.ca-list
- Package Control.ca-bundle
- Package Control.system-ca-bundle

This has been done in order to help users sync their custom packages as well
as to cater to the requirements of other packages.

## 1.1.0 (2015-06-22)

The package now supports user defined settings for location to
backup from or restore to.

Also, user now has the ability to provide a separate location 
for each backup/restore operation. For this, the setting "prompt_for_location"
needs to be turned on. Read the documentation for more details.

Also, the ability to ignore specific files/folders & a restriction to the
types of files that can be synced has also been added.
This setting is also user configurable.

## 1.0.3 (2015-06-19)

PackageSync now does not require restarting sublime text to
install packages.

Just run the command to restore from the backup & the missing/new packages
would be automatically installed in the same session.
