# xapk2apk

[English](README.md)

`xapk2apk` 用于把 XAPK 文件转换成一个可以直接安装的 APK。

XAPK 通常本质上是一个 ZIP 压缩包，里面可能包含：

- 一个普通 APK
- 多个 split APK，例如 `base.apk`、`config.arm64_v8a.apk`
- APK 加 OBB 游戏数据包

如果 XAPK 里只有一个 APK，本工具会直接把它导出。如果 XAPK 里包含多个
split APK，本工具会调用 [APKEditor](https://github.com/REAndroid/APKEditor)
进行合并，生成一个独立 APK。这个合并过程不能靠简单解压完成，因为它涉及
资源表合并、manifest split 元数据清理、native library 处理以及重新签名。

OBB 文件属于外部应用数据，通常不能无损塞进普通 APK，除非修改应用代码让它
从 APK 内部读取这些资源。当 XAPK 中存在 OBB 文件时，工具会给出警告。

## 使用方法

推荐用法：

```powershell
python .\xapk2apk.py .\app.xapk
```

运行时会输出进度，例如：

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

工具会自动判断该怎么处理：

- 如果 XAPK 里只有一个 APK，就直接导出为 `app.apk`
- 如果 XAPK 里有多个 split APK，就自动查找或下载 APKEditor，并合并成 `app.apk`
- 合并完成后，自动查找或下载 uber-apk-signer，并重新签名，避免 Android 安装时报签名校验错误
- 如果 XAPK 里有 OBB 文件，会打印警告，因为 OBB 数据通常不能直接嵌入普通 APK

指定输出路径：

```powershell
python .\xapk2apk.py .\app.xapk -o .\out\app.apk
```

默认情况下，转换 split APK 时，工具会自动在下面位置查找 APKEditor 和
uber-apk-signer：

```text
.\APKEditor.jar
.\tools\APKEditor.jar
.\uber-apk-signer.jar
.\tools\uber-apk-signer.jar
```

也会读取 `APKEDITOR_JAR` 和 `UBER_APK_SIGNER_JAR` 环境变量。如果没有找到
依赖 jar，工具会自动从 GitHub 下载最新版本到 `.\tools\`。

如果本地已经存在依赖 jar，工具会直接使用本地文件，不会联网检查是否有新版本。

高级用法：指定 APKEditor 路径：

```powershell
python .\xapk2apk.py .\app.xapk --apkeditor .\tools\APKEditor.jar
```

高级用法：指定签名工具路径：

```powershell
python .\xapk2apk.py .\app.xapk --signer .\tools\uber-apk-signer.jar
```

高级用法：禁止自动下载：

```powershell
python .\xapk2apk.py .\app.xapk --no-download
```

覆盖已有输出文件：

```powershell
python .\xapk2apk.py .\app.xapk -o .\out\app.apk -f
```

输出 JSON 结果：

```powershell
python .\xapk2apk.py .\app.xapk --json
```

关闭进度输出：

```powershell
python .\xapk2apk.py .\app.xapk --quiet
```

## 你的样本

当前目录里的这个文件：

```text
TeenPatti Iowa Nail_1.0_APKPure.xapk
```

里面包含多个 split APK：

```text
org.nagkh.ylplssl.azwgfe.apk
config.arm64_v8a.apk
config.en.apk
config.fr.apk
config.xxxhdpi.apk
```

所以它需要通过 APKEditor 合并：

```powershell
python .\xapk2apk.py ".\TeenPatti Iowa Nail_1.0_APKPure.xapk"
```

## 可选：只拆分不合并

如果仍然想保留旧的 split APK 导出行为，可以使用：

```powershell
python .\xapk2apk.py .\app.xapk --extract-splits
```

输出目录结构类似：

```text
apks/
  base.apk
  config.arm64_v8a.apk
install.ps1
install.sh
```

Windows 下可以运行：

```powershell
.\install.ps1
```

也可以直接执行：

```powershell
adb install-multiple .\apks\base.apk .\apks\config.arm64_v8a.apk
```

如果 XAPK 中存在 OBB 文件，并且 manifest 中包含包名，拆分模式还会生成
`push-obb.ps1` 和 `push-obb.sh`。

## 常见问题

为什么不能自己把几个 APK 压到一起？

因为 split APK 不是普通文件拼接。每个 split 都可能包含自己的资源、manifest
片段、native library 和签名信息。要变成一个普通 APK，需要重新构建这些结构
并重新签名。

生成的 APK 一定能安装吗？

不保证。大多数标准 split APK 可以合并，但部分应用可能依赖动态资源、设备条件、
完整 OBB 数据或运行时校验。遇到失败时，先查看 APKEditor 的错误输出。
