# MMPlayer Lab · quick start

Compare two command-line video decoders using their own timing summaries. The host runs C++17 for validation and statistics, with Python 3.10+ for scheduling, ADB/HDC and offline reporting. No Python packages are required.

From the repository root, use CMake 3.16+ and a C++17 compiler.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
python -m lab demo
```

Open the reported HTML path. The demo is synthetic. To measure a real workload on the host, install FFmpeg with libx264 and run the following once to create a 300-frame fixture, then repeat the second command as needed.

```sh
python examples/ffmpeg_demo.py generate private/sample.mp4
python -m lab run examples/ffmpeg.json --platform local --pairs 6
```

The [example report](ffmpeg-cpu.png) compares one vs four CPU decoder threads on Windows x64. FFmpeg wall time includes demux and null output. These short runs test the harness. For sustained throughput use longer inputs and record clock, thermal and power conditions.

## Bring your own decoder

Each invocation must print one summary. Other log lines are allowed.

```text
Total frames: 300
Decoding time: 5.236 s
FPS: 57.295
```

Import pairs with `python -m lab compare A1.log B1.log A2.log B2.log --expected-frames 300`. For a phone, adapt [device.json](../examples/device.json) to your prebuilt standalone executables, trusted arguments and input. Paths are relative to the config. Select a device explicitly.

```sh
python -m lab devices android
python -m lab run examples/device.json --platform android --serial DEVICE_ID --pairs 4 --cooldown 15
```

Replace `android` with `harmony` for HDC. Transport tests use mocks. Physical devices remain unverified. A host timeout can leave a device process running. Inspect the device before retrying. Never run an untrusted plan.

One warm-up pair is excluded by default. Measured pairs alternate AB and BA. The headline uses the ratio of median FPS values. Equal frame counts cannot establish pixel correctness. The JSON manifest retains arguments and the raw logs may include private paths. Review before sharing.
