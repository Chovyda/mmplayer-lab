# 从 Ubuntu 编译产物到手机报告

## 1. 选择接入方式

已有自动化脚本时，最快的方式是让脚本把每轮输出保存为 UTF-8 文本，然后在本机运行以下命令。

```sh
python -m lab compare A1.log B1.log A2.log B2.log --title "VP9 1080p" --expected-frames 300
```

若想统一部署和控制轮次，可执行下面的真机流程。主机可以是装有 Python、C++ 分析器和设备工具的 Windows 或 Ubuntu。手机端只需能运行你提供的解码程序。

## 2. 准备配置

用目标系统对应的工具链编译。Android 与鸿蒙即使同为 ARM64，也要分别准备匹配目标 ABI 和系统依赖的程序。第一版只部署两个程序和一个输入文件，额外动态库需预先在设备上可用。

在本机创建 `private/`，把 [device.json](../examples/device.json) 复制成 `private/plan.local.json`。默认输入和程序分别对应 `private/sample.bin`、`private/decoder-a` 和 `private/decoder-b`。也可以把这三处路径改成 Ubuntu 共享目录下的绝对路径，例如 `D:/shared/build/decoder-a`。相对路径以配置文件所在目录为准。

- `a.args` 和 `b.args` 分别写成参数数组。按各自 CLI 调整选项，保留 `{input}` 占位符。可以指定同一个程序的不同参数。
- `expected_frames` 填入已知正确的输出帧数。省略时，首个有效结果作为后续的帧数基准。
- `timing_scope` 描述计时是否包含文件读取、解封装或输出。先确认两个版本一致。
- 只执行可信的配置和二进制文件。正式测速前先检查逐帧输出质量、程序版本、线程与绑核策略。

## 3. 选择一台设备

在设备上允许调试连接，并确保 [ADB](https://developer.android.com/tools/adb?hl=zh-cn) 或 [HDC](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/hdc/) 在 PATH 中。替换下面的 `DEVICE_ID`，只执行所需平台的命令。

```sh
python -m lab devices android
python -m lab run private/plan.local.json --platform android --serial DEVICE_ID --warmup 1 --pairs 6 --cooldown 15 --timeout 180
```

```sh
python -m lab devices harmony
python -m lab run private/plan.local.json --platform harmony --serial DEVICE_ID --warmup 1 --pairs 6 --cooldown 15 --timeout 180
```

工具会创建独立的 `/data/local/tmp/mmbench-<随机标识>` 目录，传输一次输入和两个程序，赋予执行权限。每次运行读取标准输出与标准错误，检查远端退出码和三行统计。完成后尝试移除本次上传的三个文件和空目录。无法写入或执行时请检查开发者权限、目标架构和动态库，或使用已有日志导入。

## 4. 控制误差

默认排除 1 对预热，正式测 4 对，可设置 1–50 对。每一对使用同一输入，按 AB、BA 交替执行。`--cooldown` 指定两次调用间的最短间隔（秒），默认 0，包含预热阶段。固定等待无法证明设备已冷却。手动保持电源、屏幕和散热条件一致，必要时延长间隔。`--screen on` 或 `--screen off` 仅记录操作者声明，不会改变设备。热状态显示 Unknown。

单条主机命令超过 `--timeout` 时中止实验，默认 120 秒。断连或超时后远端进程可能继续运行，应先检查残留进程和本次临时目录。出现缺字段、进程失败、帧数不符等情况，不会为不完整的批次生成正常报告。已保存的测量日志可用于排查，结果目录不会覆盖。

检查输出中的命令参数、码流名称、设备标识和路径再决定是否分享。请将生产环境配置、二进制、结果留在本地。
