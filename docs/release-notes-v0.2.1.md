# ClickForMe v0.2.1

A small update to v0.2.0. It fixes a possible crash on newer Macs, makes counts read naturally in every language, and widens the Button column.

## What's New

- **Possible crash on macOS 14 and later fixed.** The keyboard library ClickForMe uses read the keyboard layout off the main thread. macOS 14 and later do not allow that and could quit the app at startup or on the first key press. ClickForMe now reads the layout once, on the main thread, when it starts. **This fix has not yet been tried on a real Mac.** If you have one, see [For Mac testers](#for-mac-testers).
- **Counts read naturally.** Messages that count something now use the right word form: "1 monitor detected" instead of "1 monitors detected", and "1 action loaded from file". This covers the monitor count, the recording summary, and the messages after recording, loading a file, and importing or exporting presets. Russian and Polish get all three of their forms ("1 монитор", "3 монитора", "5 мониторов").
- **Wider Button column.** The Button column in the action list no longer cuts off button names in languages with longer words, such as Russian.

## Download and Install

The steps are the same as for v0.2.0; only the file names change:

- **Windows 10 and 11, 64-bit:** `ClickForMe-0.2.1-win64.zip`. See the [Windows steps](https://github.com/suspiriaa/ClickForMe/blob/main/docs/release-notes-v0.2.0.md#download-and-install-windows-10-and-11-64-bit).
- **macOS (Apple silicon, experimental):** `ClickForMe-0.2.1-macos-arm64.zip`. **Linux (x86_64, experimental):** `ClickForMe-0.2.1-linux-x86_64.tar.gz`. See the [macOS and Linux steps](https://github.com/suspiriaa/ClickForMe/blob/main/docs/release-notes-v0.2.0.md#macos-and-linux-experimental).

Your settings, presets and recordings from v0.2.0 carry over unchanged.

## For Mac Testers

If you try the macOS build, these two checks help a lot. Do them after you have opened the app once, as the install steps describe.

1. In Terminal, in the folder that holds the app, run `ClickForMe.app/Contents/MacOS/ClickForMe --self-test`, then `echo $?`. `0` means every check passed, including the keyboard fix.
2. Open the log, `~/Library/Application Support/ClickForMe/logs/clickforme.log`. It should say `pynput macOS keyboard workaround applied`. If it says `NOT applied`, or the self-test log says `Self-test failed: pynput-main-thread`, the fix is not active.

Please share the result either way, good or bad, in an [issue](https://github.com/suspiriaa/ClickForMe/issues), with the log attached. If the app quits, attach the crash report from Console.app.

If you run ClickForMe from source, install with `pip install -r requirements.txt`. It keeps the keyboard library (pynput) below version 1.9, because the fix only works with versions 1.7 and 1.8.

## Known Limitations

The [limitations of v0.2.0](https://github.com/suspiriaa/ClickForMe/blob/main/docs/release-notes-v0.2.0.md#known-limitations) still apply. The new word forms in German, Spanish, French, Italian, Portuguese, Russian and Polish are machine-made, like the rest of the newer text. [Corrections are welcome](https://github.com/suspiriaa/ClickForMe/blob/main/docs/localization.md#waiting-for-native-review).

## Reporting a Problem

Open an issue on [GitHub](https://github.com/suspiriaa/ClickForMe/issues) and attach the log file, `logs/clickforme.log` in ClickForMe's data folder:

- Windows: `%APPDATA%\ClickForMe`
- macOS: `~/Library/Application Support/ClickForMe`
- Linux: `~/.config/ClickForMe`

In portable mode, the `logs` folder is next to the app.

ClickForMe is free and open source. If it saves you time, you can support it on [Patreon](https://www.patreon.com/cw/Tonuce) or [Kreosus](https://kreosus.com/tonuce).

The full list of changes is in the [changelog](https://github.com/suspiriaa/ClickForMe/blob/main/CHANGELOG.md).
