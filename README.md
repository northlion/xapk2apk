# xapk2apk

[中文说明](README.zh-CN.md)

`xapk2apk` converts an XAPK archive into one APK that can be installed directly.

An XAPK is usually a ZIP archive containing one of these layouts:

- one normal APK
- multiple split APKs such as `base.apk` and `config.*.apk`
- APKs plus OBB game data

When an XAPK contains split APKs, the tool uses
[APKEditor](https://github.com/REAndroid/APKEditor) to merge them into a
standalone APK. APKEditor handles the parts that simple ZIP extraction cannot:
resource table merging, manifest split metadata cleanup, native library handling,
and writing a new APK signature block.

OBB files are different. They are external app data and usually cannot be folded
into a normal APK unless the app code is modified to read them from inside the
APK. The converter warns when OBB files are present.

## Usage

Recommended usage:

```powershell
python .\xapk2apk.py .\app.xapk
```

Example progress output:

```text
[xapk2apk] Input XAPK: E:\apps\app.xapk
[xapk2apk] Found 5 APK file(s), 0 OBB file(s)
[xapk2apk] Split APK detected; output APK: E:\apps\app.apk
[xapk2apk] Using APKEditor: E:\apps\tools\APKEditor.jar
[xapk2apk] Merging split APKs
[xapk2apk] Merged APK written: E:\apps\app.apk
[xapk2apk] Using signer: E:\apps\tools\uber-apk-signer-1.3.0.jar
[xapk2apk] Re-signing merged APK
[xapk2apk] Signature verified by signer
[xapk2apk] Done
Merged standalone APK: E:\apps\app.apk
```

The tool decides what to do:

- if the XAPK contains one APK, it extracts it as `app.apk`
- if the XAPK contains split APKs, it finds or downloads APKEditor and merges them into `app.apk`
- after merging, it finds or downloads uber-apk-signer and re-signs the APK so Android can install it
- if OBB files are present, it prints a warning because OBB data usually cannot be embedded into a normal APK

Choose an output path:

```powershell
python .\xapk2apk.py .\app.xapk -o .\out\app.apk
```

By default, split APK conversion automatically looks for APKEditor and
uber-apk-signer in these
locations:

```text
.\APKEditor.jar
.\tools\APKEditor.jar
.\uber-apk-signer.jar
.\tools\uber-apk-signer.jar
```

It also checks the `APKEDITOR_JAR` and `UBER_APK_SIGNER_JAR` environment
variables. If a helper jar is not found, the tool downloads the latest release
from GitHub into `.\tools\`.

If a helper jar already exists locally, the tool uses it directly and does not
check GitHub for updates.

Advanced: use a specific APKEditor jar:

```powershell
python .\xapk2apk.py .\app.xapk --apkeditor .\tools\APKEditor.jar
```

Advanced: use a specific signer jar:

```powershell
python .\xapk2apk.py .\app.xapk --signer .\tools\uber-apk-signer.jar
```

Advanced: disable automatic download:

```powershell
python .\xapk2apk.py .\app.xapk --no-download
```

Overwrite existing output:

```powershell
python .\xapk2apk.py .\app.xapk -o .\out\app.apk -f
```

Print JSON:

```powershell
python .\xapk2apk.py .\app.xapk --json
```

Suppress progress messages:

```powershell
python .\xapk2apk.py .\app.xapk --quiet
```

## Optional Split Extraction

If you still want the old split-file behavior:

```powershell
python .\xapk2apk.py .\app.xapk --extract-splits
```

The output directory will contain:

```text
apks/
  base.apk
  config.arm64_v8a.apk
install.ps1
install.sh
```

Install on Windows with:

```powershell
.\install.ps1
```

Or directly:

```powershell
adb install-multiple .\apks\base.apk .\apks\config.arm64_v8a.apk
```

If OBB files are present and the XAPK manifest has a package name, split
extraction also writes `push-obb.ps1` and `push-obb.sh`.
