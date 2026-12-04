# How high can you hear?

A tiny terminal program that plays a pure tone so you can find the highest (and lowest) frequency you can hear. Tune the frequency by hand, or let it sweep upward automatically and press Enter when the tone disappears.

Works on macOS, Windows and Linux. English and Chinese interface.

[中文说明](#中文说明)

```
Hearing range test (headphones recommended; set system volume moderate, then raise with +)

  Frequency:    17200 Hz
  Volume:        -18 dB    ▶ playing    ⇡ sweeping 200 Hz/s
  Audio dropouts: 0 (staying at 0 means the program keeps up)
  10Hz [███████████████████████████████████████████████···] 22kHz
```

## Run

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then:

```
uv run hearing_frequency_test.py
```

uv reads the dependencies listed at the top of the script (numpy, sounddevice, and windows-curses on Windows) and installs them into an isolated environment on first run. Nothing is installed into your system Python.

The language follows your system locale. Force one with `--lang en` or `--lang zh`.

On Linux you may also need PortAudio: `sudo apt install libportaudio2` (Debian / Ubuntu).

## Keys

| Key | Action |
|---|---|
| ↑ / ↓ | frequency ±100 Hz (±10 Hz below 200 Hz) |
| ← / → | frequency ±10 Hz |
| PgUp / PgDn | frequency ±1000 Hz |
| g | type a frequency |
| + / - | volume ±3 dB |
| space | pause / resume |
| a | start / stop the automatic upward sweep |
| r | restart the sweep from 10 Hz |
| [ / ] | sweep slower / faster |
| Enter | record the current frequency (stops the sweep) |
| q | quit and print what you recorded |

## Tips

- Use headphones. Laptop speakers produce very little above about 15 kHz, so you would be measuring the speaker, not your ears.
- Start quiet. Raise the volume at 1000 Hz until it is comfortable, then sweep. Do not keep turning it up to "find" a tone you cannot hear: high frequencies can still damage your ears when you cannot hear them.
- The result is the limit of your ears **and** your headphones together. Many headphones roll off above 18–20 kHz.
- It is normal to need more volume as the frequency goes up, and for the upper limit to drop with age.
- This is a curiosity tool, not a medical hearing test.

## License

MIT

---

## 中文说明

一个在终端里运行的小程序：播放纯音，帮你测出自己能听到的最高（和最低）频率。可以手动调频率，也可以让它自动从低往高扫，听不见了按 Enter 记下来。

支持 macOS、Windows、Linux，界面有中文和英文。

### 运行

先安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)，然后：

```
uv run hearing_frequency_test.py
```

第一次运行时 uv 会按脚本开头写的依赖（numpy、sounddevice，Windows 上再加 windows-curses）自动装进一个独立环境，不会动系统里的 Python。

界面语言跟随系统，也可以用 `--lang zh` 或 `--lang en` 指定。

Linux 上可能还要装 PortAudio：`sudo apt install libportaudio2`（Debian / Ubuntu）。

### 按键

| 按键 | 作用 |
|---|---|
| ↑ / ↓ | 频率 ±100 Hz（200 Hz 以下 ±10 Hz） |
| ← / → | 频率 ±10 Hz |
| PgUp / PgDn | 频率 ±1000 Hz |
| g | 直接输入频率 |
| + / - | 音量 ±3 dB |
| 空格 | 暂停 / 继续 |
| a | 开始 / 停止自动往上扫频 |
| r | 从 10 Hz 重新开始扫频 |
| [ / ] | 扫频变慢 / 变快 |
| Enter | 记下当前频率（扫频时按会停下） |
| q | 退出，并打印记下的频率 |

### 提示

- 戴耳机测。笔记本自带扬声器在 15 kHz 以上几乎发不出声，测到的是扬声器的上限，不是耳朵的。
- 从小音量开始：先在 1000 Hz 调到舒服的音量，再开始扫频。听不见时别一直加音量去"找"——高频声音听不见也一样会伤耳朵。
- 测出来的是耳朵**加上**耳机一起的上限，很多耳机过了 18–20 kHz 就发不太出来。
- 频率越高越需要加大音量、年纪越大上限越低，都是正常的。
- 这是个好玩的小工具，不能代替医院的听力检查。
