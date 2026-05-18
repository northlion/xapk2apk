# xapk2apk

[English](README.md)

`xapk2apk` 用于把 XAPK 文件转换成一个可以直接安装的 APK。

它支持两类常见 XAPK：

- 压缩包里只有一个 APK：直接导出
- 压缩包里有多个 split APK：使用 APKEditor 合并成单体 APK，再使用 uber-apk-signer 重新签名

OBB 文件属于外部应用数据，通常不能无损塞进普通 APK，除非修改应用代码让它
从 APK 内部读取这些资源。当 XAPK 中存在 OBB 文件时，工具会给出警告。

## 环境要求

- Python 3.10+
- Java 17+
- 第一次转换 split APK 时需要联网，除非本地已经准备好依赖 jar

依赖 jar 只会在缺失时自动下载：

- [APKEditor](https://github.com/REAndroid/APKEditor)
- [uber-apk-signer](https://github.com/patrickfav/uber-apk-signer)

下载后的依赖 jar 会保存为固定名称：

```text
tools/APKEditor.jar
tools/uber-apk-signer.jar
```

如果这些依赖 jar 已经存在，`xapk2apk` 会直接使用本地文件，不会联网检查是否有新版本。

## 使用方法

推荐用法：

```powershell
python .\xapk2apk.py .\app.xapk
```

默认输出为输入文件旁边的 `app.apk`。

指定输出路径：

```powershell
python .\xapk2apk.py .\app.xapk -o .\out\app.apk
```

运行时会输出进度，例如：

```text
[xapk2apk] Input XAPK: E:\apps\app.xapk
[xapk2apk] Found 5 APK file(s), 0 OBB file(s)
[xapk2apk] Split APK detected; output APK: E:\apps\app.apk
[xapk2apk] Using APKEditor: E:\apps\tools\APKEditor.jar (download skipped)
[xapk2apk] Merging split APKs
[xapk2apk] Merged APK written: E:\apps\app.apk
[xapk2apk] Using signer: E:\apps\tools\uber-apk-signer.jar (download skipped)
[xapk2apk] Re-signing merged APK
[xapk2apk] Signature verified by signer
[xapk2apk] Done
Merged standalone APK: E:\apps\app.apk
```

## 依赖工具位置

默认情况下，转换 split APK 时，工具会优先在下面位置查找依赖 jar：

```text
.\tools\APKEditor.jar
.\tools\uber-apk-signer.jar
```

也支持下面这些可选位置和环境变量：

```text
.\APKEditor.jar
.\uber-apk-signer.jar
APKEDITOR_JAR
UBER_APK_SIGNER_JAR
```

指定依赖 jar：

```powershell
python .\xapk2apk.py .\app.xapk --apkeditor .\tools\APKEditor.jar --signer .\tools\uber-apk-signer.jar
```

禁止自动下载：

```powershell
python .\xapk2apk.py .\app.xapk --no-download
```

## 其他模式

覆盖指定输出文件：

```powershell
python .\xapk2apk.py .\app.xapk -o .\out\app.apk -f
```

输出 JSON：

```powershell
python .\xapk2apk.py .\app.xapk --json
```

关闭进度输出：

```powershell
python .\xapk2apk.py .\app.xapk --quiet
```

只拆分 split APK，不合并：

```powershell
python .\xapk2apk.py .\app.xapk --extract-splits
```

## 开发

运行测试：

```powershell
python -m unittest discover -s tests -v
```

安装成本地命令：

```powershell
python -m pip install -e .
xapk2apk .\app.xapk
```

## 注意事项

- 合并后的 APK 默认会使用 debug 证书重新签名，因此不能作为原应用的官方升级包。
- 部分应用可能依赖 OBB 数据、运行时完整性校验、设备条件或动态分发行为，这些不一定能被转换成单体 APK。
- 请只转换你有权检查、修改或重新分发的应用。

## 许可证

本项目使用 [MIT License](LICENSE)。
