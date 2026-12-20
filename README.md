# 净词 · 歌词修复工具（LyricFix）

> **简体中文** · [English](README.en.md)

<p align="center">
  <img src="assets/logo.png" alt="LyricFix Logo" width="220"/>
</p>

> v0.5.0 · Python 3.9+ · 内置运行环境 · CLI + GUI · 中英双语 · Windows x64 / x86 / ARM64 构建矩阵

专门修复网易云音乐下载歌词错乱、乱码、私有时间标签与源标记的问题，递归扫描并转换为通用播放器可识别的标准 LRC。默认只读预览；确认后再选择原地覆盖或输出到新目录，覆盖前自动备份。

[![License](https://img.shields.io/badge/license-MIT-2F81F7)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-3776AB)](https://www.python.org/)
[![Build](https://img.shields.io/badge/build-GitHub%20Actions-2088FF)](.github/workflows/ci.yml)

更新日志：[简体中文](CHANGELOG.md) · [English](CHANGELOG.en.md)

## 能力

- **递归扫描**：`.lrc` / `.yrc` / `.krc` / `.qrc` / `.txt`，扩展名可改
- **格式识别**：普通 LRC、YRC 逐字行、YRC JSON 制作信息、QRC 内嵌字级标签
- **清洗范围**：私有/来源元数据、推广行、常见乱码、不可见垃圾字符、异常时间标签
- **时间规范**：`[00:75.00]` 归一为 `[01:15.00]`，支持 2/3 位小数
- **安全写入**：预览优先；原地覆盖前自动备份；输出目录保留相对结构；覆盖输出也备份
- **可审计**：单文件错误隔离、日志页、JSON 报告、逐项统计
- **双语界面**：简体中文 / English 实时切换，统计文案同步切换
- **细致预览**：文件结果列表 + 修复前 / 修复后双栏 + 差异视图，点击文件即可联动
- **关于页**：版本、Python / 平台 / 架构、项目链接、更新日志、许可证入口
- **快捷操作**：`Ctrl+P` 预览、`Ctrl+Enter` 执行、`F1` 关于，关键按钮带悬浮提示
- **内置环境**：发布版为单文件 exe，自带 Python 与界面运行库，精简系统双击即用
- **现代界面**：CustomTkinter 自绘控件，深色 / 浅色主题，无系统白边
- **多架构发布**：便携版 + 安装版，覆盖 Windows x64 / x86 / ARM64

## 安装

```bash
pip install -e .
```

不安装也可直接运行：

```bash
PYTHONPATH=src python -m lyricfix --self-test
```

## 使用

### 预览（默认，不写文件）

```bash
lyricfix --input "H:\Users\Music\VipSongsDownload"
```

### 原地覆盖（自动备份）

```bash
lyricfix --input "H:\Users\Music\VipSongsDownload" --inplace
```

### 输出到新目录

```bash
lyricfix --input "H:\Users\Music\VipSongsDownload" --output-dir "H:\Users\Music\LrcFixed"
```

### 图形界面

```bash
lyricfix --gui
# 或
lyricfix-gui
```

GUI 提供路径选择、三种模式、清洗选项、实时进度、结果统计与改动预览。

## 常用选项

| 选项 | 说明 |
| --- | --- |
| `--precision 2\|3` | 时间戳小数位 |
| `--encoding utf-8\|utf-8-sig\|gb18030` | 输出编码 |
| `--line-ending lf\|crlf` | 输出换行 |
| `--drop-credits` | 删除作词/作曲等制作信息行 |
| `--keep-source-meta` | 保留 `[by:网易云音乐]` 等来源标记 |
| `--exclude DIR` | 排除目录，可重复 |
| `--overwrite-output` | 允许覆盖输出目录已有文件 |
| `--no-report` | 不写 JSON 报告 |

## 输出示例

输入：

```text
[by:网易云音乐]
[k:private]
[16140,3480](16140,480,0)久(16620,420,0)未
[00:75.00]异常时间
```

输出：

```text
[00:16.14]久未
[01:15.00]异常时间
```

## 目录

```text
src/lyricfix/   核心库、CLI、GUI、日志与报告
tests/          单元测试与 CLI 冒烟
scripts/        构建便携包脚本
examples/       样例歌词
.github/workflows/ci.yml
```

## 打包发布

PyInstaller 不是交叉编译器：x64 / x86 / ARM64 必须在对应架构的 Windows + Python + Tkinter 环境分别构建。

```bash
python -m pip install pyinstaller
python scripts/build_release.py --arch x64 --require-installer
```

产物：

- `dist/LyricFix-<版本>-portable-win-<架构>.zip`
- `dist/installer/LyricFix-<版本>-setup-win-<架构>.exe`

GitHub Actions 的 `build-release.yml` 已配置三架构矩阵：x64/x86 走 setup-python，ARM64 走 Miniforge + conda-forge；ARM64 依赖可用的 `windows-11-arm` runner。安装器由 Inno Setup 6.3+ 构建。

ARM64 两种产物：

- `portable-win-arm64-compatible.zip`：x64 载荷，Windows 11 ARM 通过 x64 模拟运行，已本地产出
- `portable-win-arm64.zip`：原生 ARM64 载荷，由 GitHub Actions 的 ARM64 runner 构建

Release v0.2.0 已提供 x64 / x86 / ARM64 原生便携包、ARM64 兼容版，以及三架构安装版。本地环境未安装 Inno Setup；安装版由 CI 构建并直接上传 Release。

## 自检

```bash
python -m unittest discover -s tests
python -m lyricfix --self-test
```

## 已知限制

- 疑似加密歌词正文会被识别并跳过，脚本不做密钥解密。
- 乱码修复只在高置信度时启用，无法保证修复所有混合编码文件。
- 发布版为单文件 exe，已内置 Python + tkinter + CustomTkinter，精简系统无需安装任何环境；源码运行仍需 Python 3.9+。
- 原生 ARM64 包依赖 ARM64 Windows runner；本机只验证 x64 / x86，原生 ARM64 由 CI 构建，未在本机伪装产出。
- 仓库已上传至 `JujuMLQwQ/LyricFix`；Release 资产与 CI 产物以 GitHub 页面为准。

## 开源协议

MIT License，全文见 [LICENSE](LICENSE)。

**设计与实现**：WorkBuddy · **规范参考**：启点 · 启动管理器（DeepSeek + WorkBuddy）

项目主页：[JujuMLQwQ](https://github.com/JujuMLQwQ) · jujuawa@qq.com · [B 站](https://space.bilibili.com/1756877573)
