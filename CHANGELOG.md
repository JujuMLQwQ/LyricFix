# 更新日志

> **简体中文** · [English](CHANGELOG.en.md)

净词 · 歌词修复工具（LyricFix）版本变更记录。专门修复网易云音乐下载歌词错乱、乱码、私有时间标签与源标记的问题，把结果整理成通用 LRC。

---

## v0.2.0

- GUI 增加简体中文 / English 实时切换，统计文案同步双语。
- GUI 新增独立日志页，支持实时日志、刷新与打开日志文件。
- 新增 PyInstaller 图形界面打包配置与 Inno Setup 安装器脚本。
- 新增 `build_release.py`，构建当前架构的便携版 zip 与安装版 exe。
- 新增 GitHub Actions 三架构发布矩阵：Windows x64 / x86 / ARM64。
- 版本升至 0.2.0；README 补充构建矩阵与已知限制。
- 新增 ARM64 兼容版便携包（x64 载荷，Win11 ARM 模拟运行）与原生 ARM64 构建脚本。
- CI 的 ARM64 job 改为 Miniforge + conda-forge，避免依赖非 ARM64 的 PyInstaller wheel。
- 新增英文 README `README.en.md`，中英 README 顶部互链。
- 新增主题 Logo：音乐符号、歌词行、修复星芒与波形；输出 `assets/logo.png` 与 `assets/app.ico`，并接入 PyInstaller、Inno Setup 与 GUI。
- GUI 增加顶部品牌区与关于页，窗口图标改为主题 Logo。
- GUI 增加修复前 / 修复后双栏预览与差异视图，预览结果保留原文与修复后文本。
- 结果页新增文件列表，显示状态 / 格式 / 说明，点击预览项联动前/后/diff 内容。
- 关于页补充运行环境、项目链接、更新日志与许可证入口。
- 增加 `Ctrl+P` 预览、`Ctrl+Enter` 执行、`F1` 关于快捷键，关键按钮增加悬浮提示。
- 状态栏按就绪 / 处理 / 完成 / 失败显示不同颜色。
- GitHub 更新日志双语化，新增 `CHANGELOG.en.md`；软件内新增“更新日志”页，随界面语言切换。
- 全渠道说明统一明确核心用途：修复网易云下载歌词错乱、乱码、私有时间标签与源标记，转换为通用 LRC。

## v0.1.0

- 从单文件脚本重构为可安装包：核心库、CLI、GUI、日志与报告分层。
- 支持递归扫描、只读预览、原地覆盖、输出到新目录三种模式。
- 覆盖前自动备份；输出目录冲突默认跳过，可用 `--overwrite-output` 显式覆盖。
- 支持普通 LRC、YRC 逐字行、YRC JSON、QRC 内嵌字级标签转换为标准 LRC。
- 清理私有/来源元数据、推广行、不可见字符、常见乱码与异常时间标签。
- 新增逐文件统计、JSON 报告、日志与 GUI 进度显示。
- 修复时间标签后残留 `[key:value]` 私有标记未清理的问题。
- 新增 `unittest` 回归与 CLI 冒烟测试；GitHub Actions CI 初版。
