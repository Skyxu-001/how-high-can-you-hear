# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "numpy",
#     "sounddevice",
#     "windows-curses; sys_platform == 'win32'",
# ]
# ///
"""Terminal hearing range test: play a sine tone, tune frequency / volume by hand,
or sweep automatically from low to high to find the highest frequency you can hear.

Run:  uv run hearing_frequency_test.py [--lang en|zh]
"""
import argparse
import curses
import locale
import math
import os
import sys
import threading

import numpy as np
import sounddevice as sd

SAMPLE_RATE_HZ = 48000
MIN_FREQUENCY_HZ = 10
MAX_FREQUENCY_HZ = 22000          # safe ceiling at 48 kHz sample rate (Nyquist limit is 24 kHz)
START_FREQUENCY_HZ = 1000
SWEEP_SPEED_HZ_PER_SECOND = 200   # adjustable with [ and ]
VOLUME_STEP_DB = 3
START_VOLUME_DB = -30.0           # start quiet to protect your ears
LOW_FREQUENCY_FINE_STEP_BELOW_HZ = 200   # below this, up/down move by 10 Hz instead of 100 Hz
IS_WINDOWS = sys.platform == "win32"

MESSAGES = {
    "en": {
        "title": "Hearing range test (headphones recommended; set system volume moderate, then raise with +)",
        "frequency": "  Frequency: {frequency:8.0f} Hz",
        "volume": "  Volume:    {volume:+6.0f} dB    {play_state}    {sweep_state}",
        "playing": "▶ playing",
        "paused": "⏸ paused",
        "sweeping": "⇡ sweeping {speed} Hz/s",
        "underflow": "  Audio dropouts: {count} (staying at 0 means the program keeps up)",
        "help": [
            "↑ / ↓      frequency ±100 Hz (±10 Hz below 200 Hz)   ← / →   ±10 Hz (fine)",
            "PgUp/PgDn  frequency ±1000 Hz        g       type a frequency",
            "+ / -      volume ±3 dB              space   pause / resume",
            "a          start / stop auto sweep (upward from the current frequency)",
            "r          restart auto sweep from {min_frequency} Hz",
            "[ / ]      sweep slower / faster",
            "Enter      record the frequency where the tone just disappears (stops the sweep)",
            "q          quit",
        ],
        "recorded": "  Recorded: {frequencies} Hz    Highest: {highest:.0f} Hz",
        "recorded_message": "Recorded {frequency:.0f} Hz. Fine-tune with ← → and press Enter again to confirm.",
        "max_volume": "Maximum volume (0 dB). Use the system volume for more, and keep it comfortable.",
        "ask_frequency": "Frequency in Hz, then Enter: ",
        "bad_number": "That is not a number.",
        "summary_all": "Recorded frequencies: {frequencies} Hz",
        "summary_highest": "Highest: {highest:.0f} Hz",
    },
    "zh": {
        "title": "听力频率测试（建议戴耳机；先把系统音量调到适中，再用 + 慢慢加）",
        "frequency": "  频率：{frequency:8.0f} Hz",
        "volume": "  音量：{volume:+6.0f} dB    {play_state}    {sweep_state}",
        "playing": "▶ 播放中",
        "paused": "⏸ 已暂停",
        "sweeping": "⇡ 自动扫频中 {speed} Hz/秒",
        "underflow": "  音频断流：{count} 次（一直是 0 说明程序送数据没卡）",
        "help": [
            "↑ / ↓      频率 ±100 Hz（200 Hz 以下 ±10 Hz）   ← / →   ±10 Hz（微调）",
            "PgUp/PgDn  频率 ±1000 Hz       g       直接输入频率",
            "+ / -      音量 ±3 dB          空格    暂停 / 继续播放",
            "a          开始 / 停止自动扫频（从当前频率往上升）",
            "r          从 {min_frequency} Hz 重新开始自动扫频",
            "[ / ]      扫频变慢 / 变快",
            "Enter      记下「刚好听不见」的频率（扫频时按，会自动停下）",
            "q          退出",
        ],
        "recorded": "  已记录：{frequencies} Hz    最高：{highest:.0f} Hz",
        "recorded_message": "记下了 {frequency:.0f} Hz。可以用 ← → 微调确认，再按 Enter 记一次。",
        "max_volume": "已到最大音量（0 dB）。再大请调系统音量，注意别太响。",
        "ask_frequency": "输入频率 Hz 后回车：",
        "bad_number": "没看懂这个数字。",
        "summary_all": "记录的频率：{frequencies} Hz",
        "summary_highest": "最高：{highest:.0f} Hz",
    },
}


def detect_language():
    """Pick zh for Chinese system locales, otherwise en."""
    candidates = [os.environ.get(name, "") for name in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE")]
    candidates.append(locale.getlocale()[0] or "")
    if IS_WINDOWS:
        try:
            import ctypes
            ui_language_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            candidates.append(locale.windows_locale.get(ui_language_id, ""))
        except Exception:
            pass
    for value in candidates:
        if value.lower().startswith("zh") or "chinese" in value.lower():
            return "zh"
    return "en"


class ToneState:
    def __init__(self):
        self.lock = threading.Lock()
        self.frequency_hz = float(START_FREQUENCY_HZ)
        self.volume_db = START_VOLUME_DB
        self.playing = True
        self.sweeping = False
        self.sweep_speed_hz_per_second = SWEEP_SPEED_HZ_PER_SECOND
        self.phase = 0.0
        self.current_gain = 0.0       # ramped per block to avoid clicks
        self.underflow_count = 0      # times the sound card ran out of data

    def target_gain(self):
        return 10 ** (self.volume_db / 20) if self.playing else 0.0


def make_audio_callback(state: ToneState):
    def audio_callback(outdata, frames, time_info, status):
        with state.lock:
            if status and status.output_underflow:
                state.underflow_count += 1
            if state.sweeping and state.playing:
                state.frequency_hz += state.sweep_speed_hz_per_second * frames / SAMPLE_RATE_HZ
                if state.frequency_hz >= MAX_FREQUENCY_HZ:
                    state.frequency_hz = MAX_FREQUENCY_HZ
                    state.sweeping = False
            frequency_hz = state.frequency_hz
            target_gain = state.target_gain()
            start_gain = state.current_gain
            phase = state.phase

            phase_step = 2 * math.pi * frequency_hz / SAMPLE_RATE_HZ
            phases = phase + phase_step * np.arange(frames)
            gains = np.linspace(start_gain, target_gain, frames)
            outdata[:, 0] = (gains * np.sin(phases)).astype(np.float32)

            state.phase = (phase + phase_step * frames) % (2 * math.pi)
            state.current_gain = target_gain
    return audio_callback


def draw_screen(screen, text, state: ToneState, recorded_frequencies, message):
    screen.erase()
    with state.lock:
        frequency_hz = state.frequency_hz
        volume_db = state.volume_db
        playing = state.playing
        sweeping = state.sweeping
        sweep_speed = state.sweep_speed_hz_per_second
        underflow_count = state.underflow_count

    lines = [
        text["title"],
        "",
        text["frequency"].format(frequency=frequency_hz),
        text["volume"].format(
            volume=volume_db,
            play_state=text["playing"] if playing else text["paused"],
            sweep_state=text["sweeping"].format(speed=sweep_speed) if sweeping else ""),
        text["underflow"].format(count=underflow_count),
    ]
    bar_width = 50
    filled = int(bar_width * math.log(frequency_hz / MIN_FREQUENCY_HZ)
                 / math.log(MAX_FREQUENCY_HZ / MIN_FREQUENCY_HZ))
    lines.append(f"  {MIN_FREQUENCY_HZ}Hz [" + "█" * filled + "·" * (bar_width - filled) + "] 22kHz")
    lines.append("")
    lines += ["  " + line.format(min_frequency=MIN_FREQUENCY_HZ) for line in text["help"]]
    lines.append("")
    if recorded_frequencies:
        lines.append(text["recorded"].format(
            frequencies=", ".join(f"{f:.0f}" for f in recorded_frequencies[-6:]),
            highest=max(recorded_frequencies)))
    if message:
        lines.append("  " + message)

    height, width = screen.getmaxyx()
    for row, line in enumerate(lines[:height - 1]):
        try:
            screen.addstr(row, 0, line[:width - 1])
        except curses.error:
            pass
    screen.refresh()


def ask_frequency(screen, text):
    height, _ = screen.getmaxyx()
    curses.echo()
    curses.curs_set(1)
    screen.timeout(-1)
    screen.move(height - 1, 0)
    screen.clrtoeol()
    screen.addstr(height - 1, 0, text["ask_frequency"])
    _, prompt_end_column = screen.getyx()
    try:
        typed = screen.getstr(height - 1, prompt_end_column, 10).decode(errors="ignore").strip()
    finally:
        curses.noecho()
        curses.curs_set(0)
        screen.timeout(100)
    return float(typed)


ESCAPE_SEQUENCE_KEYS = {
    "[A": curses.KEY_UP, "OA": curses.KEY_UP,
    "[B": curses.KEY_DOWN, "OB": curses.KEY_DOWN,
    "[C": curses.KEY_RIGHT, "OC": curses.KEY_RIGHT,
    "[D": curses.KEY_LEFT, "OD": curses.KEY_LEFT,
    "[5~": curses.KEY_PPAGE, "[6~": curses.KEY_NPAGE,
}


def read_key(screen):
    """Read one key. On macOS / Linux, arrow-key escape sequences are parsed here
    because some Python builds ship a curses that cannot find the terminfo database
    and would split them into single characters. Windows curses decodes them itself."""
    key = screen.getch()
    if IS_WINDOWS or key != 27:
        return key
    screen.timeout(30)
    sequence = ""
    while len(sequence) < 4:
        next_key = screen.getch()
        if next_key == -1:
            break
        sequence += chr(next_key)
        if sequence in ESCAPE_SEQUENCE_KEYS:
            break
    screen.timeout(100)
    return ESCAPE_SEQUENCE_KEYS.get(sequence, -1)


def run(screen, text):
    screen.keypad(IS_WINDOWS)
    curses.curs_set(0)
    screen.timeout(100)

    state = ToneState()
    recorded_frequencies = []
    message = ""

    def change_frequency(delta_hz):
        with state.lock:
            state.frequency_hz = min(MAX_FREQUENCY_HZ, max(MIN_FREQUENCY_HZ, state.frequency_hz + delta_hz))

    def coarse_step_hz(direction):
        with state.lock:
            frequency_hz = state.frequency_hz
        if direction > 0:
            return 10 if frequency_hz < LOW_FREQUENCY_FINE_STEP_BELOW_HZ else 100
        return 10 if frequency_hz <= LOW_FREQUENCY_FINE_STEP_BELOW_HZ else 100

    with sd.OutputStream(samplerate=SAMPLE_RATE_HZ, channels=1, dtype="float32",
                         latency="high", callback=make_audio_callback(state)):
        while True:
            draw_screen(screen, text, state, recorded_frequencies, message)
            key = read_key(screen)
            if key == -1:
                continue
            message = ""
            if key in (ord("q"), ord("Q")):
                break
            elif key == curses.KEY_UP:
                change_frequency(coarse_step_hz(+1))
            elif key == curses.KEY_DOWN:
                change_frequency(-coarse_step_hz(-1))
            elif key == curses.KEY_RIGHT:
                change_frequency(10)
            elif key == curses.KEY_LEFT:
                change_frequency(-10)
            elif key == curses.KEY_PPAGE:
                change_frequency(1000)
            elif key == curses.KEY_NPAGE:
                change_frequency(-1000)
            elif key in (ord("+"), ord("=")):
                with state.lock:
                    state.volume_db = min(0.0, state.volume_db + VOLUME_STEP_DB)
                    if state.volume_db == 0.0:
                        message = text["max_volume"]
            elif key in (ord("-"), ord("_")):
                with state.lock:
                    state.volume_db = max(-80.0, state.volume_db - VOLUME_STEP_DB)
            elif key == ord(" "):
                with state.lock:
                    state.playing = not state.playing
            elif key == ord("a"):
                with state.lock:
                    state.sweeping = not state.sweeping
                    state.playing = True
            elif key == ord("r"):
                with state.lock:
                    state.frequency_hz = MIN_FREQUENCY_HZ
                    state.sweeping = True
                    state.playing = True
            elif key == ord("["):
                with state.lock:
                    state.sweep_speed_hz_per_second = max(25, state.sweep_speed_hz_per_second // 2)
            elif key == ord("]"):
                with state.lock:
                    state.sweep_speed_hz_per_second = min(3200, state.sweep_speed_hz_per_second * 2)
            elif key in (10, 13, curses.KEY_ENTER, getattr(curses, "PADENTER", -2)):
                with state.lock:
                    state.sweeping = False
                    recorded_frequencies.append(state.frequency_hz)
                message = text["recorded_message"].format(frequency=recorded_frequencies[-1])
            elif key == ord("g"):
                try:
                    value = ask_frequency(screen, text)
                    with state.lock:
                        state.sweeping = False
                        state.frequency_hz = min(MAX_FREQUENCY_HZ, max(MIN_FREQUENCY_HZ, value))
                except ValueError:
                    message = text["bad_number"]
    return recorded_frequencies


def main():
    parser = argparse.ArgumentParser(description="Terminal hearing range test / 终端听力频率测试")
    parser.add_argument("--lang", choices=sorted(MESSAGES), help="interface language (default: from system locale)")
    arguments = parser.parse_args()

    locale.setlocale(locale.LC_ALL, "")   # lets curses draw non-ASCII text
    text = MESSAGES[arguments.lang or detect_language()]
    recorded_frequencies = curses.wrapper(run, text)
    if recorded_frequencies:
        print(text["summary_all"].format(frequencies=", ".join(f"{f:.0f}" for f in recorded_frequencies)))
        print(text["summary_highest"].format(highest=max(recorded_frequencies)))


if __name__ == "__main__":
    main()
