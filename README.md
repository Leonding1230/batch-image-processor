# 图片批量处理工具

一个 Windows 10/11 本地桌面小工具，用于批量统一图片尺寸，并导出为 WebP、PNG 或 JPG，适合网站上传前整理图片。

![功能海报](poster-xiaohongshu.png)

## 功能

- 批量选择图片，或选择整个文件夹。
- 可勾选包含子文件夹。
- 输出位置可选择。
- 默认输出尺寸为 `800 x 800`，可自定义宽高。
- 输出格式可选 `WebP`、`PNG`、`JPG`，默认 `WebP`。
- 居中裁切铺满，不留边，批量输出规格统一。
- WebP/PNG 保留透明通道；JPG 自动合成白底。
- 单张图片失败不会中断整批处理。
- 输出文件不会覆盖已有文件，会自动追加 `_2`、`_3`。

## 直接下载使用

进入 GitHub Releases，下载 Windows 压缩包，解压后运行：

```text
BatchImageProcessor.exe
```

## 从源码运行

```powershell
cd "E:\AI WORK\Software\batch-image-processor"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
```

## 测试

```powershell
python -m unittest discover -s tests
```

## 打包 Windows 程序

```powershell
.\build_windows.ps1
```

打包完成后运行：

```text
dist\BatchImageProcessor\BatchImageProcessor.exe
```

## License

MIT License
