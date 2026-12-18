# MMPlayer Lab

**视频解码器 A/B 性能测试工具** · C++17 / Python 3.10+ · Android ADB / HarmonyOS HDC

Compare two video decoder builds on the same input, validate their reported timings and export a standalone HTML report. [English quick start](docs/quickstart.md)

同一段码流，换一个版本的解码器，吞吐量能提高多少？MMPlayer Lab 交替运行两个版本，读取各自的内部计时，核对帧数和 FPS，再把每轮结果、波动范围与中位数放进同一份报告。

[实测数据 CSV](docs/ffmpeg-cpu.csv) · [测试记录 JSON](docs/results.json) · [离线报告 HTML](docs/ffmpeg-cpu.html) · [设备接入指南](docs/device.md)

## 实验 01 · 同一段 H.264，1 线程和 4 线程

在 Windows x64 上用 FFmpeg 生成 1280×720、30 FPS、300 帧的测试视频。使用同一个软件解码器，改变线程数，排除 1 对预热后交替执行 6 对测试。每次都输出了 300 帧。

| 线程 | FPS 中位数 | 最低 FPS | 最高 FPS |
| --- | ---: | ---: | ---: |
| 1 | 502.934 | 427.960 | 509.338 |
| 4 | 1212.166 | 1107.011 | 1345.291 |

这次运行的中位数比值约为 **2.41×**。计时取自 FFmpeg `-benchmark` 的 `rtime`，包含解封装和空输出等开销。单轮仅 0.22–0.70 秒，适合验证流程。持续性能需要更长的码流和受控的设备环境。该结果只代表这次桌面端线程配置对比，不能外推到手机或算法优化收益。

![FFmpeg 本机实测，六对解码吞吐量与时长](docs/ffmpeg-cpu.png)

## 快速运行

从仓库根目录执行。需要 CMake 3.16+、支持 C++17 的编译器、Python 3.10+。基础流程只用 Python 标准库。在 Linux 上可将 `python` 换成 `python3`。

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
python -m lab demo
```

打开终端最后一行给出的 `report.html`。此命令用合成日志演示报告，不需要手机或 FFmpeg。

### 复现桌面实验

另需支持 `libx264`、`testsrc2` 和 `-fps_mode` 的 FFmpeg，加入 PATH。示例使用的版本为 `2025-07-10-git-82aeee3c19`。首次生成视频后，可直接重复第二条命令。

```sh
python examples/ffmpeg_demo.py generate private/sample.mp4
python -m lab run examples/ffmpeg.json --platform local --pairs 6
```

### 导入已有日志

每次测试单独保存一份 UTF-8 日志，可包含其他信息。每个字段须独占一行，且只出现一次。

```text
Total frames: 300
Decoding time: 5.236 s
FPS: 57.295
```

```sh
python -m lab compare A1.log B1.log A2.log B2.log --expected-frames 300
```

按 A、B 顺序传入每一对文件。原始执行顺序未知时报告会明确标注。工具也提供独立的 C++ 命令 `mmbench parse FILE` 与 `mmbench compare A1 B1 [A2 B2 ...]`，输出 JSON。

### 接入 Android 或鸿蒙

先在 Ubuntu 编译好适合目标系统的 ARM64 解码程序，再参考 [设备接入指南](docs/device.md) 设置路径和参数。主机可以在共享目录读取产物。

```sh
python -m lab devices android
python -m lab devices harmony
```

设备适配器已完成模拟测试，尚待真机验证。当前每次任务支持一条输入码流和两个可执行程序。交叉编译、自动控温、绑核、逐像素校验和画质评价留给后续版本。

## 如何读结果

- **计时边界** 直接使用解码程序输出的秒数和 FPS。USB 传输时间不会加进这两个字段。比较前须确认两个程序的计时范围相同。
- **数据校验** 按打印小数位估计四舍五入误差，检查时间乘以 FPS 的区间能否覆盖帧数。缺失、重复、非法值或帧数不一致会中止对比。指定预期帧数可发现两个版本都漏帧的情况。帧数一致仍需另做像素校验。
- **统计方法** 每组按 AB、BA 轮换，分别计算 A、B 的 FPS 中位数和极值。首页变化率为 `(median(B) / median(A) - 1) × 100%`。逐行变化率只使用该对的两个样本。
- **输出** 默认每次在 `results/` 下新建目录，保存 `report.html`、`rounds.csv`、`results.json` 和各轮日志。实测记录包含输入和启动程序的 SHA-256。通过 Python 包装 FFmpeg 时，启动程序指 Python 解释器，另需记录实际 FFmpeg 版本。

## 代码与验证

| 入口 | 职责 |
| --- | --- |
| [C++ 分析器](src/benchmark.cpp) | 日志校验、统计和结果对比 |
| [设备适配器](lab/device.py) | ADB / HDC 设备选择、传输、远端退出码 |
| [测试调度](lab/runner.py) | 文件部署、预热、冷却、轮次与清理 |
| [离线报告](lab/report.py) | 内联 SVG、统计摘要、逐轮明细和打印布局 |

```sh
ctest --test-dir build -C Release --output-on-failure
python -m unittest discover -s tests -v
```

欢迎提交可复现的最小日志、设备兼容性反馈或测试用例。请使用合成或获准公开的数据，移除设备标识、私人路径和未公开的参数。
