#!/usr/bin/env python3
"""
Elektronika 60 ASCII Terminal Tetris (Tetris.java'nin birebir Python portu)
Korobeiniki 8-bit BGM + coklu SFX ses motoru, harici kutuphane gerektirmez.
"""

from __future__ import annotations

import array
import atexit
import ctypes
import os
import queue
import random
import shutil
import signal
import subprocess
import sys
import threading
import time
from typing import List, Optional, Set, Tuple

IS_WINDOWS = os.name == "nt"

if IS_WINDOWS:
    from ctypes import wintypes
    import msvcrt
else:
    import select
    import termios
    import tty

WIDTH = 10
HEIGHT = 20
HIGH_SCORE_FILE = "tetris_highscore.txt"

# ANSI renk ve kontrol kodlari (Elektronika 60 yesil fosfor gorunumu)
ESC = "\x1b["
HOME = ESC + "H"
CLEAR = ESC + "2J" + HOME
HIDE_CURSOR = ESC + "?25l"
SHOW_CURSOR = ESC + "?25h"
ALT_SCREEN_ON = ESC + "?1049h"
ALT_SCREEN_OFF = ESC + "?1049l"
RESET = ESC + "0m"
ERASE_EOL = ESC + "K"
C_DIM = ESC + "40;32m"
C_BRIGHT = ESC + "40;1;92m"
C_FLASH = ESC + "40;1;97m"
C_BANNER = ESC + "7;40;1;92m"

SHAPE_NAMES = ["I", "O", "T", "S", "Z", "J", "L"]
SHAPE_COORDS: List[List[Tuple[int, int]]] = [
    [(0, -1), (0, 0), (0, 1), (0, 2)],   # I
    [(0, 0), (0, 1), (1, 0), (1, 1)],    # O
    [(0, -1), (0, 0), (0, 1), (1, 0)],   # T
    [(0, 0), (0, 1), (1, -1), (1, 0)],   # S
    [(0, -1), (0, 0), (1, 0), (1, 1)],   # Z
    [(0, -1), (0, 0), (0, 1), (1, 1)],   # J
    [(0, -1), (0, 0), (0, 1), (1, -1)],  # L
]

_render_lock = threading.Lock()
_cleaned_up = False
_running = True
_active_input: Optional["TerminalInput"] = None
_active_sound: Optional["SoundEngine"] = None


# -----------------------------------------------------------------------------
# SES CIKIS ARKA UCU (Windows: winmm.dll | Unix: aplay / paplay / sounddevice)
# -----------------------------------------------------------------------------
class _WinAudioOut:
    """Harici paket olmadan Windows winmm.dll uzerinden gercek zamanli PCM akisi."""

    WAVE_FORMAT_PCM = 1
    WAVE_MAPPER = 0xFFFFFFFF
    CALLBACK_EVENT = 0x00050000
    WHDR_DONE = 0x00000001
    NUM_BUFFERS = 4

    class WAVEFORMATEX(ctypes.Structure):
        _fields_ = [
            ("wFormatTag", ctypes.c_uint16),
            ("nChannels", ctypes.c_uint16),
            ("nSamplesPerSec", ctypes.c_uint32),
            ("nAvgBytesPerSec", ctypes.c_uint32),
            ("nBlockAlign", ctypes.c_uint16),
            ("wBitsPerSample", ctypes.c_uint16),
            ("cbSize", ctypes.c_uint16),
        ]

    class WAVEHDR(ctypes.Structure):
        _fields_ = [
            ("lpData", ctypes.c_void_p),
            ("dwBufferLength", ctypes.c_uint32),
            ("dwBytesRecorded", ctypes.c_uint32),
            ("dwUser", ctypes.c_size_t),
            ("dwFlags", ctypes.c_uint32),
            ("dwLoops", ctypes.c_uint32),
            ("lpNext", ctypes.c_void_p),
            ("reserved", ctypes.c_size_t),
        ]

    def __init__(self, sample_rate: int, chunk_samples: int) -> None:
        self._winmm = ctypes.WinDLL("winmm")
        self._kernel32 = ctypes.WinDLL("kernel32")

        self._kernel32.CreateEventW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_wchar_p,
        ]
        self._kernel32.CreateEventW.restype = ctypes.c_void_p
        self._kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self._kernel32.WaitForSingleObject.restype = ctypes.c_uint32
        self._kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        self._kernel32.CloseHandle.restype = ctypes.c_int

        self._winmm.waveOutOpen.argtypes = [
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_uint32,
            ctypes.POINTER(self.WAVEFORMATEX),
            ctypes.c_size_t,
            ctypes.c_size_t,
            ctypes.c_uint32,
        ]
        self._winmm.waveOutOpen.restype = ctypes.c_uint32
        self._winmm.waveOutPrepareHeader.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(self.WAVEHDR),
            ctypes.c_uint32,
        ]
        self._winmm.waveOutPrepareHeader.restype = ctypes.c_uint32
        self._winmm.waveOutUnprepareHeader.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(self.WAVEHDR),
            ctypes.c_uint32,
        ]
        self._winmm.waveOutUnprepareHeader.restype = ctypes.c_uint32
        self._winmm.waveOutWrite.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(self.WAVEHDR),
            ctypes.c_uint32,
        ]
        self._winmm.waveOutWrite.restype = ctypes.c_uint32
        self._winmm.waveOutReset.argtypes = [ctypes.c_void_p]
        self._winmm.waveOutReset.restype = ctypes.c_uint32
        self._winmm.waveOutClose.argtypes = [ctypes.c_void_p]
        self._winmm.waveOutClose.restype = ctypes.c_uint32

        self._event = self._kernel32.CreateEventW(None, 0, 0, None)
        if not self._event:
            raise OSError("CreateEventW failed")

        wfx = self.WAVEFORMATEX(
            wFormatTag=self.WAVE_FORMAT_PCM,
            nChannels=1,
            nSamplesPerSec=sample_rate,
            nAvgBytesPerSec=sample_rate * 2,
            nBlockAlign=2,
            wBitsPerSample=16,
            cbSize=0,
        )

        self._hwaveout = ctypes.c_void_p()
        res = self._winmm.waveOutOpen(
            ctypes.byref(self._hwaveout),
            self.WAVE_MAPPER,
            ctypes.byref(wfx),
            ctypes.c_size_t(self._event).value,
            0,
            self.CALLBACK_EVENT,
        )
        if res != 0:
            self._kernel32.CloseHandle(self._event)
            self._event = None
            raise OSError(f"waveOutOpen({res})")

        buf_bytes = chunk_samples * 2
        self._bufs = [ctypes.create_string_buffer(buf_bytes) for _ in range(self.NUM_BUFFERS)]
        self._hdrs = []
        self._in_use = [False] * self.NUM_BUFFERS
        hdr_size = ctypes.sizeof(self.WAVEHDR)

        for i in range(self.NUM_BUFFERS):
            hdr = self.WAVEHDR()
            hdr.lpData = ctypes.cast(self._bufs[i], ctypes.c_void_p).value
            hdr.dwBufferLength = buf_bytes
            err = self._winmm.waveOutPrepareHeader(self._hwaveout, ctypes.byref(hdr), hdr_size)
            if err != 0:
                self.close()
                raise OSError(f"waveOutPrepareHeader({err})")
            self._hdrs.append(hdr)

        self._closed = False

    def write(self, pcm_bytes: bytes, is_running) -> None:
        hdr_size = ctypes.sizeof(self.WAVEHDR)
        while is_running() and not self._closed:
            for i in range(self.NUM_BUFFERS):
                hdr = self._hdrs[i]
                if not self._in_use[i] or (hdr.dwFlags & self.WHDR_DONE):
                    ctypes.memmove(self._bufs[i], pcm_bytes, len(pcm_bytes))
                    hdr.dwBufferLength = len(pcm_bytes)
                    res = self._winmm.waveOutWrite(self._hwaveout, ctypes.byref(hdr), hdr_size)
                    if res != 0:
                        raise OSError(f"waveOutWrite({res})")
                    self._in_use[i] = True
                    return
            self._kernel32.WaitForSingleObject(self._event, 50)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._hwaveout:
            try:
                self._winmm.waveOutReset(self._hwaveout)
            except Exception:
                pass
            hdr_size = ctypes.sizeof(self.WAVEHDR)
            for hdr in self._hdrs:
                try:
                    self._winmm.waveOutUnprepareHeader(self._hwaveout, ctypes.byref(hdr), hdr_size)
                except Exception:
                    pass
            try:
                self._winmm.waveOutClose(self._hwaveout)
            except Exception:
                pass
            self._hwaveout = None
        if self._event:
            try:
                self._kernel32.CloseHandle(self._event)
            except Exception:
                pass
            self._event = None


class _UnixAudioOut:
    """Unix sistemlerde sounddevice, paplay veya aplay uzerinden PCM akisi."""

    def __init__(self, sample_rate: int, chunk_samples: int) -> None:
        self._sd_stream = None
        self._proc = None

        try:
            import sounddevice as sd  # type: ignore

            self._sd_stream = sd.RawOutputStream(
                samplerate=sample_rate,
                channels=1,
                dtype="int16",
                blocksize=chunk_samples,
            )
            self._sd_stream.start()
            return
        except Exception:
            self._sd_stream = None

        cmd = None
        if shutil.which("paplay"):
            cmd = [
                "paplay",
                "--raw",
                "--format=s16le",
                f"--rate={sample_rate}",
                "--channels=1",
                "--latency-msec=45",
            ]
        elif shutil.which("aplay"):
            cmd = ["aplay", "-q", "-f", "S16_LE", "-r", str(sample_rate), "-c", "1"]

        if cmd is None:
            raise RuntimeError("NoAudioBackend")

        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def write(self, pcm_bytes: bytes, is_running) -> None:
        if not is_running():
            return
        if self._sd_stream is not None:
            self._sd_stream.write(pcm_bytes)
        elif self._proc is not None and self._proc.stdin is not None:
            self._proc.stdin.write(pcm_bytes)
            self._proc.stdin.flush()

    def close(self) -> None:
        if self._sd_stream is not None:
            try:
                self._sd_stream.stop()
                self._sd_stream.close()
            except Exception:
                pass
            self._sd_stream = None
        if self._proc is not None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
                self._proc.terminate()
            except Exception:
                pass
            self._proc = None


# -----------------------------------------------------------------------------
# SES MOTORU (Korobeiniki BGM + Coklu 8-bit SFX mikseri)
# -----------------------------------------------------------------------------
class Note:
    __slots__ = ("freq", "beats")

    def __init__(self, freq: float, beats: float) -> None:
        self.freq = freq
        self.beats = beats


class ToneSegment:
    __slots__ = ("start_freq", "end_freq", "duration_sec", "volume", "wave")

    def __init__(
        self,
        start_freq: float,
        end_freq: float,
        duration_sec: float,
        volume: float,
        wave: int,  # 0: kare, 1: ucgen, 2: gurultu (noise)
    ) -> None:
        self.start_freq = start_freq
        self.end_freq = end_freq
        self.duration_sec = duration_sec
        self.volume = volume
        self.wave = wave


class NoteEndSegment(ToneSegment):
    def __init__(self, freq: float, dur: float, vol: float) -> None:
        super().__init__(freq, freq, dur, vol, 0)


class ActiveSfx:
    __slots__ = ("segments", "seg_index", "sample_in_seg", "phase")

    def __init__(self, segments: Tuple[ToneSegment, ...]) -> None:
        self.segments = segments
        self.seg_index = 0
        self.sample_in_seg = 0
        self.phase = 0.0

    def next_sample(self, sample_rate: int, rng: random.Random) -> float:
        if self.seg_index >= len(self.segments):
            return 0.0
        s = self.segments[self.seg_index]
        total_samples = max(1, int(s.duration_sec * sample_rate))
        progress = self.sample_in_seg / total_samples
        freq = s.start_freq + (s.end_freq - s.start_freq) * progress

        phase = self.phase
        if s.wave == 0:
            raw = 1.0 if phase < 0.5 else -1.0
        elif s.wave == 1:
            raw = (4.0 * phase - 1.0) if phase < 0.5 else (3.0 - 4.0 * phase)
        else:
            raw = rng.random() * 2.0 - 1.0

        phase += freq / sample_rate
        if phase >= 1.0:
            phase -= int(phase)
        self.phase = phase

        # Citirti onlemek icin kisa giris-cikis zarfi
        attack = min(1.0, self.sample_in_seg / max(1.0, sample_rate * 0.004))
        release = min(1.0, (total_samples - self.sample_in_seg) / max(1.0, sample_rate * 0.012))
        env = attack if attack < release else release

        self.sample_in_seg += 1
        if self.sample_in_seg >= total_samples:
            self.seg_index += 1
            self.sample_in_seg = 0
        return raw * env * s.volume

    def is_done(self) -> bool:
        return self.seg_index >= len(self.segments)


class SoundEngine:
    SAMPLE_RATE = 44100
    CHUNK_SAMPLES = 1024
    BASE_BPM = 150.0

    # Nota frekanslari (Hz)
    R = 0.0
    E2, GS2, A2, B2 = 82.41, 103.83, 110.00, 123.47
    C3, D3, E3, F3, GS3, A3, B3 = 130.81, 146.83, 164.81, 174.61, 207.65, 220.00, 246.94
    C4, D4, E4, GS4, A4, B4 = 261.63, 293.66, 329.63, 415.30, 440.00, 493.88
    C5, D5, E5, F5, G5, A5 = 523.25, 587.33, 659.25, 698.46, 783.99, 880.00
    GS5, B5, C6, E6 = 830.61, 987.77, 1046.50, 1318.51

    # Korobeiniki (Tetris Theme A) - 16 olcu = 64 vurus
    MELODY = [
        # Bar 1-4
        Note(E5, 1.0), Note(B4, 0.5), Note(C5, 0.5), Note(D5, 1.0), Note(C5, 0.5), Note(B4, 0.5),
        Note(A4, 1.0), Note(A4, 0.5), Note(C5, 0.5), Note(E5, 1.0), Note(D5, 0.5), Note(C5, 0.5),
        Note(B4, 1.5), Note(C5, 0.5), Note(D5, 1.0), Note(E5, 1.0),
        Note(C5, 1.0), Note(A4, 1.0), Note(A4, 1.0), Note(R, 1.0),
        # Bar 5-8
        Note(R, 0.5), Note(D5, 1.0), Note(F5, 0.5), Note(A5, 1.0), Note(G5, 0.5), Note(F5, 0.5),
        Note(E5, 1.5), Note(C5, 0.5), Note(E5, 1.0), Note(D5, 0.5), Note(C5, 0.5),
        Note(B4, 1.0), Note(B4, 0.5), Note(C5, 0.5), Note(D5, 1.0), Note(E5, 1.0),
        Note(C5, 1.0), Note(A4, 1.0), Note(A4, 1.0), Note(R, 1.0),
        # Bar 9-12 (Kopru)
        Note(E4, 2.0), Note(C4, 2.0),
        Note(D4, 2.0), Note(B3, 2.0),
        Note(C4, 2.0), Note(A3, 2.0),
        Note(GS3, 2.0), Note(B3, 1.0), Note(R, 1.0),
        # Bar 13-16
        Note(E4, 2.0), Note(C4, 2.0),
        Note(D4, 2.0), Note(B3, 2.0),
        Note(C4, 1.0), Note(E4, 1.0), Note(A4, 2.0),
        Note(GS4, 3.0), Note(R, 1.0),
    ]

    # Es zamanli bas esligi - 16 olcu = 64 vurus
    BASS = [
        # Bar 1 (E)
        Note(E2, 0.5), Note(E3, 0.5), Note(E2, 0.5), Note(E3, 0.5),
        Note(E2, 0.5), Note(E3, 0.5), Note(E2, 0.5), Note(E3, 0.5),
        # Bar 2 (Am)
        Note(A2, 0.5), Note(A3, 0.5), Note(A2, 0.5), Note(A3, 0.5),
        Note(A2, 0.5), Note(A3, 0.5), Note(A2, 0.5), Note(A3, 0.5),
        # Bar 3 (E7)
        Note(GS2, 0.5), Note(GS3, 0.5), Note(GS2, 0.5), Note(GS3, 0.5),
        Note(E2, 0.5), Note(E3, 0.5), Note(E2, 0.5), Note(E3, 0.5),
        # Bar 4 (Am)
        Note(A2, 0.5), Note(A3, 0.5), Note(A2, 0.5), Note(A3, 0.5),
        Note(A2, 0.5), Note(A3, 0.5), Note(B2, 0.5), Note(C3, 0.5),
        # Bar 5 (Dm)
        Note(D3, 0.5), Note(A2, 0.5), Note(D3, 0.5), Note(F3, 0.5),
        Note(D3, 0.5), Note(A2, 0.5), Note(D3, 0.5), Note(A2, 0.5),
        # Bar 6 (Am)
        Note(A2, 0.5), Note(E3, 0.5), Note(A2, 0.5), Note(E3, 0.5),
        Note(A2, 0.5), Note(E3, 0.5), Note(C3, 0.5), Note(B2, 0.5),
        # Bar 7 (E)
        Note(GS2, 0.5), Note(E3, 0.5), Note(GS2, 0.5), Note(E3, 0.5),
        Note(GS2, 0.5), Note(E3, 0.5), Note(E2, 0.5), Note(GS2, 0.5),
        # Bar 8 (Am)
        Note(A2, 0.5), Note(E3, 0.5), Note(A2, 0.5), Note(E3, 0.5),
        Note(A2, 0.5), Note(E3, 0.5), Note(A2, 0.5), Note(R, 0.5),
        # Bar 9 (Am)
        Note(A2, 0.5), Note(E3, 0.5), Note(A2, 0.5), Note(E3, 0.5),
        Note(A2, 0.5), Note(E3, 0.5), Note(A2, 0.5), Note(E3, 0.5),
        # Bar 10 (E)
        Note(GS2, 0.5), Note(E3, 0.5), Note(GS2, 0.5), Note(E3, 0.5),
        Note(GS2, 0.5), Note(E3, 0.5), Note(GS2, 0.5), Note(E3, 0.5),
        # Bar 11 (Am)
        Note(A2, 0.5), Note(E3, 0.5), Note(A2, 0.5), Note(E3, 0.5),
        Note(A2, 0.5), Note(E3, 0.5), Note(A2, 0.5), Note(E3, 0.5),
        # Bar 12 (E)
        Note(GS2, 0.5), Note(E3, 0.5), Note(GS2, 0.5), Note(E3, 0.5),
        Note(GS2, 0.5), Note(E3, 0.5), Note(GS2, 0.5), Note(B2, 0.5),
        # Bar 13 (Am)
        Note(A2, 0.5), Note(E3, 0.5), Note(A2, 0.5), Note(E3, 0.5),
        Note(A2, 0.5), Note(E3, 0.5), Note(A2, 0.5), Note(E3, 0.5),
        # Bar 14 (E)
        Note(GS2, 0.5), Note(E3, 0.5), Note(GS2, 0.5), Note(E3, 0.5),
        Note(GS2, 0.5), Note(E3, 0.5), Note(GS2, 0.5), Note(E3, 0.5),
        # Bar 15 (Am)
        Note(A2, 0.5), Note(E3, 0.5), Note(A2, 0.5), Note(E3, 0.5),
        Note(A2, 0.5), Note(E3, 0.5), Note(A2, 0.5), Note(E3, 0.5),
        # Bar 16 (E)
        Note(GS2, 0.5), Note(E3, 0.5), Note(GS2, 0.5), Note(E3, 0.5),
        Note(GS2, 0.5), Note(B2, 0.5), Note(E3, 0.5), Note(R, 0.5),
    ]

    @staticmethod
    def _build_starts(notes: List[Note]) -> List[float]:
        starts: List[float] = []
        total = 0.0
        for n in notes:
            starts.append(total)
            total += n.beats
        return starts

    MELODY_STARTS = _build_starts.__func__(MELODY)
    BASS_STARTS = _build_starts.__func__(BASS)
    TOTAL_BEATS = sum(n.beats for n in MELODY)

    def __init__(self) -> None:
        self._sfx_lock = threading.Lock()
        self._active_sfx: List[ActiveSfx] = []
        self._rng = random.Random()

        self._running = True
        self._music_muted = False
        self._sfx_muted = False
        self._paused = False
        self._game_over = False
        self._level = 1
        self._beat_pos = 0.0
        self._available = False
        self._error_msg: Optional[str] = None

        self._out = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        try:
            if IS_WINDOWS:
                self._out = _WinAudioOut(self.SAMPLE_RATE, self.CHUNK_SAMPLES)
            else:
                self._out = _UnixAudioOut(self.SAMPLE_RATE, self.CHUNK_SAMPLES)
            self._available = True
        except Exception as e:
            self._available = False
            self._error_msg = type(e).__name__
            return

        self._thread = threading.Thread(target=self._mix_loop, name="TetrisAudio", daemon=True)
        self._thread.start()

    def _mix_loop(self) -> None:
        sample_rate = self.SAMPLE_RATE
        inv_sr = 1.0 / sample_rate
        chunk_samples = self.CHUNK_SAMPLES
        melody = self.MELODY
        bass = self.BASS
        melody_starts = self.MELODY_STARTS
        bass_starts = self.BASS_STARTS
        melody_last = len(melody) - 1
        bass_last = len(bass) - 1
        total_beats = self.TOTAL_BEATS
        rng = self._rng

        lead_phase = 0.0
        bass_phase = 0.0
        m_idx = 0
        b_idx = 0

        buf = array.array("h", [0] * chunk_samples)

        while self._running:
            tempo_mult = 1.0 + min(0.38, (self._level - 1) * 0.045)
            beats_per_sample = ((self.BASE_BPM * tempo_mult) / 60.0) * inv_sr
            play_bgm = (not self._music_muted) and (not self._paused) and (not self._game_over)
            play_sfx = not self._sfx_muted
            bp = self._beat_pos

            # Nota indekslerini mevcut beat_pos ile hizala
            if bp < melody_starts[m_idx]:
                m_idx = 0
            if bp < bass_starts[b_idx]:
                b_idx = 0

            # SFX listesini chunk basinda kilit altinda kopyala/senkronize et
            with self._sfx_lock:
                sfx_list = list(self._active_sfx) if play_sfx and self._active_sfx else None

            for i in range(chunk_samples):
                mix = 0.0

                if play_bgm:
                    while m_idx < melody_last and bp >= melody_starts[m_idx + 1]:
                        m_idx += 1
                    m_note = melody[m_idx]
                    m_frac = (bp - melody_starts[m_idx]) / m_note.beats

                    if m_note.freq > 0.0 and m_frac < 0.88:
                        # 25% pulse-width kare dalga (Game Boy tonu)
                        sq = 0.95 if lead_phase < 0.25 else -0.95
                        a_env = m_frac / 0.04
                        if a_env > 1.0:
                            a_env = 1.0
                        r_env = (0.88 - m_frac) / 0.08
                        if r_env > 1.0:
                            r_env = 1.0
                        mix += sq * (a_env * r_env) * 0.12
                        lead_phase += m_note.freq * inv_sr
                        if lead_phase >= 1.0:
                            lead_phase -= int(lead_phase)

                    while b_idx < bass_last and bp >= bass_starts[b_idx + 1]:
                        b_idx += 1
                    b_note = bass[b_idx]
                    b_frac = (bp - bass_starts[b_idx]) / b_note.beats

                    if b_note.freq > 0.0 and b_frac < 0.86:
                        # Ucgen dalga + hafif 2. harmonik (kucuk hoparlorlerde de duyulsun)
                        tri1 = (4.0 * bass_phase - 1.0) if bass_phase < 0.5 else (3.0 - 4.0 * bass_phase)
                        p2 = (bass_phase * 2.0) % 1.0
                        tri2 = (4.0 * p2 - 1.0) if p2 < 0.5 else (3.0 - 4.0 * p2)
                        b_wave = tri1 * 0.72 + tri2 * 0.28
                        ba_env = b_frac / 0.05
                        if ba_env > 1.0:
                            ba_env = 1.0
                        br_env = (0.86 - b_frac) / 0.12
                        if br_env > 1.0:
                            br_env = 1.0
                        mix += b_wave * (ba_env * br_env) * 0.16
                        bass_phase += b_note.freq * inv_sr
                        if bass_phase >= 1.0:
                            bass_phase -= int(bass_phase)

                    bp += beats_per_sample
                    if bp >= total_beats:
                        bp -= total_beats
                        m_idx = 0
                        b_idx = 0

                if sfx_list:
                    for sfx in sfx_list:
                        if not sfx.is_done():
                            mix += sfx.next_sample(sample_rate, rng)

                if mix > 0.95:
                    mix = 0.95
                elif mix < -0.95:
                    mix = -0.95

                buf[i] = int(mix * 28000.0)

            self._beat_pos = bp

            if sfx_list:
                with self._sfx_lock:
                    self._active_sfx = [s for s in self._active_sfx if not s.is_done()]

            try:
                if self._out is not None:
                    self._out.write(buf.tobytes(), lambda: self._running)
            except Exception:
                break

    def _trigger(self, *segs: ToneSegment) -> None:
        if not self._available or self._sfx_muted:
            return
        with self._sfx_lock:
            if len(self._active_sfx) < 8:
                self._active_sfx.append(ActiveSfx(segs))

    def play_move(self) -> None:
        self._trigger(ToneSegment(210, 150, 0.022, 0.08, 0))

    def play_rotate(self) -> None:
        self._trigger(ToneSegment(520, 790, 0.050, 0.15, 0))

    def play_lock(self) -> None:
        # Blok yerlesme tok vurus sesi
        self._trigger(
            ToneSegment(220, 95, 0.075, 0.24, 1),
            ToneSegment(0, 0, 0.025, 0.10, 2),
        )

    def play_hard_drop(self) -> None:
        # Hizli dusus + sert yerlesme carpma sesi
        self._trigger(
            ToneSegment(420, 85, 0.085, 0.26, 1),
            ToneSegment(120, 55, 0.060, 0.22, 2),
        )

    def play_clear(self) -> None:
        self._trigger(
            ToneSegment(self.C5, self.C5, 0.055, 0.20, 0),
            ToneSegment(self.E5, self.E5, 0.055, 0.20, 0),
            ToneSegment(self.G5, self.G5, 0.055, 0.22, 0),
            ToneSegment(self.C6, self.C6, 0.110, 0.22, 0),
        )

    def play_tetris(self) -> None:
        self._trigger(
            ToneSegment(self.E5, self.E5, 0.065, 0.22, 0),
            ToneSegment(self.GS5, self.GS5, 0.065, 0.22, 0),
            ToneSegment(self.B5, self.B5, 0.065, 0.24, 0),
            ToneSegment(self.E6, self.E6, 0.095, 0.26, 0),
            ToneSegment(self.B5, self.B5, 0.065, 0.22, 0),
            NoteEndSegment(self.E6, 0.200, 0.26),
        )

    def play_level_up(self) -> None:
        self._trigger(
            ToneSegment(self.C5, self.C5, 0.060, 0.20, 0),
            ToneSegment(self.G5, self.G5, 0.060, 0.20, 0),
            ToneSegment(self.C6, self.C6, 0.060, 0.22, 0),
            ToneSegment(self.E6, self.E6, 0.140, 0.22, 0),
        )

    def play_pause(self) -> None:
        self._trigger(
            ToneSegment(460, 460, 0.045, 0.14, 0),
            ToneSegment(340, 340, 0.055, 0.14, 0),
        )

    def play_game_over(self) -> None:
        self._trigger(
            ToneSegment(self.E5, self.E5, 0.14, 0.20, 0),
            ToneSegment(self.D5, self.D5, 0.14, 0.20, 0),
            ToneSegment(self.C5, self.C5, 0.14, 0.20, 0),
            ToneSegment(self.B4, self.B4, 0.16, 0.20, 0),
            ToneSegment(self.A4, self.A4, 0.16, 0.20, 0),
            ToneSegment(self.GS4, self.GS4, 0.16, 0.20, 0),
            ToneSegment(self.A4, self.GS4, 0.34, 0.20, 1),
        )

    def reset_music(self) -> None:
        self._beat_pos = 0.0
        self._game_over = False
        self._paused = False
        self._level = 1
        with self._sfx_lock:
            self._active_sfx.clear()

    def toggle_music(self) -> None:
        self._music_muted = not self._music_muted

    def toggle_sfx(self) -> None:
        self._sfx_muted = not self._sfx_muted
        if not self._sfx_muted:
            self.play_rotate()

    def is_music_muted(self) -> bool:
        return self._music_muted

    def is_sfx_muted(self) -> bool:
        return self._sfx_muted

    def is_available(self) -> bool:
        return self._available

    def get_error_msg(self) -> Optional[str]:
        return self._error_msg

    def set_paused(self, p: bool) -> None:
        self._paused = p

    def set_game_over(self, g: bool) -> None:
        self._game_over = g

    def set_level(self, lvl: int) -> None:
        self._level = lvl

    def close(self) -> None:
        self._running = False
        if self._out is not None:
            try:
                self._out.close()
            except Exception:
                pass
            self._out = None


# -----------------------------------------------------------------------------
# TERMINAL GIRIS (Windows: VT100 + msvcrt | Unix: termios raw)
# -----------------------------------------------------------------------------
class TerminalInput:
    def __init__(self) -> None:
        self._queue: "queue.Queue[str]" = queue.Queue()
        self._active = True
        self._init_error: Optional[str] = None
        self._reader_thread: Optional[threading.Thread] = None
        self._old_termios = None
        self._stdin_fd: Optional[int] = None

    def start(self) -> bool:
        if IS_WINDOWS:
            return self._start_windows()
        return self._start_unix()

    def _enable_windows_vt(self) -> None:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
        kernel32.GetStdHandle.restype = wintypes.HANDLE
        kernel32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetConsoleMode.restype = wintypes.BOOL
        kernel32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.SetConsoleMode.restype = wintypes.BOOL

        STD_OUTPUT_HANDLE = -11 & 0xFFFFFFFF
        ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        h = kernel32.GetStdHandle(STD_OUTPUT_HANDLE)
        if h and h != wintypes.HANDLE(-1).value:
            mode = wintypes.DWORD()
            if kernel32.GetConsoleMode(h, ctypes.byref(mode)):
                kernel32.SetConsoleMode(h, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING)

    def _start_windows(self) -> bool:
        try:
            self._enable_windows_vt()
        except Exception:
            pass

        if not sys.stdin or not sys.stdin.isatty():
            self._init_error = "Standart giris etkilesimli bir konsol (TTY) degil."
            return False

        def reader() -> None:
            try:
                while self._active:
                    if msvcrt.kbhit():
                        ch = msvcrt.getwch()
                        if ch in ("\x00", "\xe0"):
                            code = msvcrt.getwch()
                            if code == "K":
                                self._queue.put("LEFT")
                            elif code == "M":
                                self._queue.put("RIGHT")
                            elif code == "H":
                                self._queue.put("UP")
                            elif code == "P":
                                self._queue.put("DOWN")
                        elif ch == "\x03":  # Ctrl+C
                            self._queue.put("QUIT")
                            break
                        else:
                            mapped = self._map_char(ch)
                            if mapped is not None:
                                self._queue.put(mapped)
                    else:
                        time.sleep(0.005)
            except Exception:
                pass

        self._reader_thread = threading.Thread(target=reader, name="TetrisKeyReader", daemon=True)
        self._reader_thread.start()
        return True

    def _start_unix(self) -> bool:
        try:
            self._stdin_fd = sys.stdin.fileno()
            self._old_termios = termios.tcgetattr(self._stdin_fd)
            tty.setraw(self._stdin_fd)
        except Exception as e:
            self._init_error = str(e)
            return False

        def reader() -> None:
            fd = self._stdin_fd
            if fd is None:
                return
            try:
                while self._active:
                    r, _, _ = select.select([fd], [], [], 0.05)
                    if not r:
                        continue
                    data = os.read(fd, 1)
                    if not data or data == b"\x03":
                        self._queue.put("QUIT")
                        break
                    ch = data[0]
                    if ch == 27:  # ESC
                        r2, _, _ = select.select([fd], [], [], 0.01)
                        if r2:
                            b2 = os.read(fd, 1)
                            if b2 == b"[":
                                r3, _, _ = select.select([fd], [], [], 0.01)
                                if r3:
                                    arrow = os.read(fd, 1)
                                    if arrow == b"A":
                                        self._queue.put("UP")
                                    elif arrow == b"B":
                                        self._queue.put("DOWN")
                                    elif arrow == b"C":
                                        self._queue.put("RIGHT")
                                    elif arrow == b"D":
                                        self._queue.put("LEFT")
                    else:
                        mapped = self._map_char(chr(ch))
                        if mapped is not None:
                            self._queue.put(mapped)
            except Exception:
                pass

        self._reader_thread = threading.Thread(target=reader, name="TetrisUnixKeys", daemon=True)
        self._reader_thread.start()
        return True

    @staticmethod
    def _map_char(ch: str) -> Optional[str]:
        if ch == " ":
            return "SPACE"
        u = ch.upper()
        mapping = {
            "A": "LEFT",
            "D": "RIGHT",
            "W": "UP",
            "S": "DOWN",
            "P": "PAUSE",
            "R": "RESTART",
            "Q": "QUIT",
            "M": "MUSIC",
            "F": "SFX",
            "G": "GHOST",
        }
        return mapping.get(u)

    def poll(self) -> Optional[str]:
        try:
            return self._queue.get_nowait()
        except queue.Empty:
            return None

    def get_init_error(self) -> Optional[str]:
        return self._init_error

    def close(self) -> None:
        self._active = False
        if not IS_WINDOWS and self._old_termios is not None and self._stdin_fd is not None:
            try:
                termios.tcsetattr(self._stdin_fd, termios.TCSADRAIN, self._old_termios)
            except Exception:
                pass
            self._old_termios = None


# -----------------------------------------------------------------------------
# OYUN MANTIGI
# -----------------------------------------------------------------------------
class Piece:
    def __init__(self, shape_index: int) -> None:
        self.shape_index = shape_index
        self.blocks: List[Tuple[int, int]] = list(SHAPE_COORDS[shape_index])
        self.row = 0
        self.col = WIDTH // 2 - 1

    def rotated_blocks(self) -> List[Tuple[int, int]]:
        if SHAPE_NAMES[self.shape_index] == "O":
            return list(self.blocks)
        return [(b[1], -b[0]) for b in self.blocks]


class TetrisGame:
    def __init__(self, sound: SoundEngine) -> None:
        self._sound = sound
        self._rng = random.Random()
        self._bag: List[int] = []

        self.board: List[List[int]] = [[0] * WIDTH for _ in range(HEIGHT)]
        self.score = 0
        self.high_score = self._load_high_score()
        self.lines = 0
        self.level = 1
        self.game_over = False
        self.paused = False
        self.show_ghost = True

        self.current: Piece
        self.next: Piece

        # Satir silme animasyonu & yerlesme toleransi (lock delay)
        self.clearing_rows: Set[int] = set()
        self.clear_end_time = -1.0
        self.lock_start_time = -1.0
        self.lock_resets = 0

        self.reset()

    def reset(self) -> None:
        self.board = [[0] * WIDTH for _ in range(HEIGHT)]
        self.score = 0
        self.lines = 0
        self.level = 1
        self.game_over = False
        self.paused = False
        self.clearing_rows.clear()
        self.clear_end_time = -1.0
        self.lock_start_time = -1.0
        self.lock_resets = 0
        self._bag.clear()
        self._sound.reset_music()
        self.next = self._draw_from_bag()
        self.current = self._spawn_piece()

    def _draw_from_bag(self) -> Piece:
        if not self._bag:
            self._bag = list(range(len(SHAPE_NAMES)))
            self._rng.shuffle(self._bag)
        return Piece(self._bag.pop())

    def _spawn_piece(self) -> Piece:
        p = self.next
        self.next = self._draw_from_bag()
        self.lock_start_time = -1.0
        self.lock_resets = 0
        if not self.is_valid(p.row, p.col, p.blocks):
            self.game_over = True
            self._sound.set_game_over(True)
            self._sound.play_game_over()
            self.update_high_score()
        return p

    def is_valid(self, row: int, col: int, blocks: List[Tuple[int, int]]) -> bool:
        for br, bc in blocks:
            r = row + br
            c = col + bc
            if c < 0 or c >= WIDTH or r >= HEIGHT:
                return False
            if r >= 0 and self.board[r][c] != 0:
                return False
        return True

    def is_clearing(self) -> bool:
        return bool(self.clearing_rows)

    def move(self, dr: int, dc: int, play_sound: bool, now: float) -> bool:
        if self.is_valid(self.current.row + dr, self.current.col + dc, self.current.blocks):
            self.current.row += dr
            self.current.col += dc
            if play_sound:
                self._sound.play_move()
            if not self.is_valid(self.current.row + 1, self.current.col, self.current.blocks):
                if self.lock_start_time >= 0 and self.lock_resets < 5 and dr == 0:
                    self.lock_start_time = now
                    self.lock_resets += 1
            else:
                self.lock_start_time = -1.0
            return True
        return False

    def rotate(self, now: float) -> bool:
        rotated = self.current.rotated_blocks()
        for off in (0, -1, 1, -2, 2):
            if self.is_valid(self.current.row, self.current.col + off, rotated):
                self.current.blocks = rotated
                self.current.col += off
                self._sound.play_rotate()
                if not self.is_valid(self.current.row + 1, self.current.col, self.current.blocks):
                    if self.lock_start_time >= 0 and self.lock_resets < 5:
                        self.lock_start_time = now
                        self.lock_resets += 1
                else:
                    self.lock_start_time = -1.0
                return True
        return False

    def hard_drop(self, now: float) -> None:
        dropped = 0
        while self.is_valid(self.current.row + 1, self.current.col, self.current.blocks):
            self.current.row += 1
            dropped += 1
        self.score += dropped * 2
        self.update_high_score()
        self.lock_piece(True, now)

    def lock_piece(self, from_hard_drop: bool, now: float) -> None:
        for br, bc in self.current.blocks:
            r = self.current.row + br
            c = self.current.col + bc
            if r < 0:
                self.game_over = True
                self._sound.set_game_over(True)
                self._sound.play_game_over()
                self.update_high_score()
                return
            self.board[r][c] = 1
        self.lock_start_time = -1.0
        self.lock_resets = 0

        self.clearing_rows.clear()
        for r in range(HEIGHT):
            if all(self.board[r][c] != 0 for c in range(WIDTH)):
                self.clearing_rows.add(r)

        if not self.clearing_rows:
            if from_hard_drop:
                self._sound.play_hard_drop()
            else:
                self._sound.play_lock()
            self.current = self._spawn_piece()
        else:
            if len(self.clearing_rows) == 4:
                self._sound.play_tetris()
            else:
                self._sound.play_clear()
            self.clear_end_time = now + 0.16

    def finish_clear_if_ready(self, now: float) -> None:
        if self.is_clearing() and now >= self.clear_end_time:
            cleared = len(self.clearing_rows)
            remaining = [self.board[r] for r in range(HEIGHT) if r not in self.clearing_rows]
            while len(remaining) < HEIGHT:
                remaining.insert(0, [0] * WIDTH)
            self.board = remaining
            self.clearing_rows.clear()
            self.clear_end_time = -1.0

            pts = (0, 100, 300, 500, 800)
            self.score += pts[min(cleared, 4)] * self.level
            self.lines += cleared
            new_level = self.lines // 10 + 1
            if new_level > self.level:
                self.level = new_level
                self._sound.set_level(self.level)
                self._sound.play_level_up()
            self.update_high_score()
            self.current = self._spawn_piece()

    def ghost_row(self) -> int:
        gr = self.current.row
        while self.is_valid(gr + 1, self.current.col, self.current.blocks):
            gr += 1
        return gr

    def drop_interval(self) -> float:
        return max(0.08, 0.72 - (self.level - 1) * 0.06)

    def update_high_score(self) -> None:
        if self.score > self.high_score:
            self.high_score = self.score
            self._save_high_score(self.high_score)

    @staticmethod
    def _load_high_score() -> int:
        try:
            if os.path.exists(HIGH_SCORE_FILE):
                with open(HIGH_SCORE_FILE, "r", encoding="utf-8") as f:
                    return max(0, int(f.read().strip()))
        except Exception:
            pass
        return 0

    @staticmethod
    def _save_high_score(val: int) -> None:
        try:
            with open(HIGH_SCORE_FILE, "w", encoding="utf-8") as f:
                f.write(str(val))
        except Exception:
            pass


# -----------------------------------------------------------------------------
# CIZIM (Elektronika 60 ASCII arayuzu)
# -----------------------------------------------------------------------------
def pad_right(s: str, length: int) -> str:
    if len(s) >= length:
        return s[:length]
    return s + " " * (length - len(s))


def build_preview_row(next_piece: Piece, row: int) -> str:
    out = []
    for c in range(-1, 3):
        hit = any(br == row and bc == c for br, bc in next_piece.blocks)
        out.append("[]" if hit else "  ")
    return "".join(out)


def draw_game(game: TetrisGame, sound: SoundEngine, now: float) -> None:
    parts: List[str] = [HOME, C_BRIGHT, "\n"]

    active = [[False] * WIDTH for _ in range(HEIGHT)]
    ghost = [[False] * WIDTH for _ in range(HEIGHT)]

    if not game.game_over and not game.is_clearing():
        for br, bc in game.current.blocks:
            r = game.current.row + br
            c = game.current.col + bc
            if 0 <= r < HEIGHT and 0 <= c < WIDTH:
                active[r][c] = True
        if game.show_ghost:
            gr = game.ghost_row()
            for br, bc in game.current.blocks:
                r = gr + br
                c = game.current.col + bc
                if 0 <= r < HEIGHT and 0 <= c < WIDTH and not active[r][c]:
                    ghost[r][c] = True

    flash_phase = int(now * 22.0) % 2 == 0
    music_text = "YOK" if not sound.is_available() else ("KAPALI" if sound.is_music_muted() else "ACIK")
    sfx_text = "YOK" if not sound.is_available() else ("KAPALI" if sound.is_sfx_muted() else "ACIK")

    left = [""] * HEIGHT
    left[0] = "ELEKTRONIKA 60"
    left[1] = "-------------------"
    left[3] = f"SKOR  : {game.score}"
    left[4] = f"REKOR : {game.high_score}"
    left[5] = f"SATIR : {game.lines}"
    left[6] = f"SEVIYE: {game.level}"
    left[8] = "SIRADAKI:"
    left[9] = "  " + build_preview_row(game.next, 0)
    left[10] = "  " + build_preview_row(game.next, 1)
    left[12] = f"MUZIK : {music_text}"
    left[13] = f"EFEKT : {sfx_text}"
    left[14] = "GOLGE : " + ("ACIK" if game.show_ghost else "KAPALI")
    if not sound.is_available() and sound.get_error_msg() is not None:
        left[16] = f"SES HATA:{sound.get_error_msg()}"

    right = [""] * HEIGHT
    right[0] = "KONTROLLER"
    right[1] = "-----------------------"
    right[3] = "<- / A  : Sol"
    right[4] = "-> / D  : Sag"
    right[5] = " ^ / W  : Dondur"
    right[6] = " v / S  : Hizlan"
    right[7] = "SPACE   : Hizli Birak"
    right[8] = "G       : Golge Ac/Kapa"
    right[9] = "M       : Muzik Ac/Kapa"
    right[10] = "F       : Efekt Ac/Kapa"
    right[11] = "P       : Duraklat"
    right[12] = "R       : Yeniden Basla"
    right[13] = "Q       : Cikis"

    for r in range(HEIGHT):
        parts.append("  ")
        parts.append(C_BRIGHT)
        parts.append(pad_right(left[r], 19))
        parts.append("  <!")

        if game.paused and not game.game_over and r in (8, 9, 10):
            msg = (
                "                    "
                if r == 8
                else ("    DURAKLATILDI    " if r == 9 else "    P: Devam Et     ")
            )
            parts.append(C_BANNER)
            parts.append(msg)
            parts.append(C_BRIGHT)
        elif game.game_over and r in (8, 9, 10):
            msg = (
                "     OYUN BITTI     "
                if r == 8
                else ("  R: Tekrar  Q: Cik " if r == 9 else "                    ")
            )
            parts.append(C_BANNER)
            parts.append(msg)
            parts.append(C_BRIGHT)
        elif r in game.clearing_rows:
            cell = "##" if flash_phase else "=="
            parts.append(C_FLASH)
            parts.append(cell * WIDTH)
            parts.append(C_BRIGHT)
        else:
            row_board = game.board[r]
            row_active = active[r]
            row_ghost = ghost[r]
            for c in range(WIDTH):
                if row_board[c] != 0 or row_active[c]:
                    parts.append(C_BRIGHT)
                    parts.append("[]")
                elif row_ghost[c]:
                    parts.append(C_DIM)
                    parts.append("::")
                else:
                    parts.append(C_DIM)
                    parts.append(" .")
            parts.append(C_BRIGHT)

        parts.append("!>  ")
        parts.append(right[r])
        parts.append(ERASE_EOL)
        parts.append("\n")

    parts.append("  ")
    parts.append(pad_right("", 19))
    parts.append("  <!====================!>")
    parts.append(ERASE_EOL)
    parts.append("\n")
    parts.append("  ")
    parts.append(pad_right("", 19))
    parts.append("    \\/\\/\\/\\/\\/\\/\\/\\/\\/\\/  ")
    parts.append(ERASE_EOL)
    parts.append(RESET)

    with _render_lock:
        if _cleaned_up:
            return
        sys.stdout.write("".join(parts))
        sys.stdout.flush()


# -----------------------------------------------------------------------------
# ANA PROGRAM
# -----------------------------------------------------------------------------
def cleanup() -> None:
    global _cleaned_up, _running
    with _render_lock:
        if _cleaned_up:
            return
        _cleaned_up = True
        _running = False
        if _active_sound is not None:
            _active_sound.close()
        if _active_input is not None:
            _active_input.close()
        try:
            sys.stdout.write(RESET + CLEAR + SHOW_CURSOR + ALT_SCREEN_OFF)
            sys.stdout.flush()
        except Exception:
            pass


def main() -> None:
    global _active_input, _active_sound, _running

    print("Terminal ve ses motoru hazirlaniyor...")

    term_input = TerminalInput()
    _active_input = term_input
    if not term_input.start():
        print("Hata: Terminal tus okuyucu baslatilamadi.")
        if term_input.get_init_error() is not None:
            print(f"Detay: {term_input.get_init_error()}")
        print(
            "Lutfen programi dogrudan gercek bir terminalde (CMD / PowerShell / Windows Terminal) calistirin."
        )
        return

    sound = SoundEngine()
    _active_sound = sound
    sound.start()

    atexit.register(cleanup)

    def _sig_handler(_signum, _frame) -> None:
        cleanup()
        sys.exit(0)

    for sig_name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _sig_handler)
            except Exception:
                pass

    game = TetrisGame(sound)

    sys.stdout.write(ALT_SCREEN_ON + HIDE_CURSOR + CLEAR)
    sys.stdout.flush()

    last_drop = time.perf_counter()

    try:
        _running = True
        while _running:
            now = time.perf_counter()

            max_per_frame = 6
            while max_per_frame > 0:
                max_per_frame -= 1
                key = term_input.poll()
                if key is None:
                    break

                if key == "QUIT":
                    _running = False
                    break
                elif key == "MUSIC":
                    sound.toggle_music()
                elif key == "SFX":
                    sound.toggle_sfx()
                elif key == "GHOST":
                    game.show_ghost = not game.show_ghost
                elif key == "RESTART":
                    game.reset()
                    last_drop = now
                elif key == "PAUSE" and not game.game_over:
                    game.paused = not game.paused
                    sound.set_paused(game.paused)
                    sound.play_pause()
                    last_drop = now
                elif not game.game_over and not game.paused and not game.is_clearing():
                    if key == "LEFT":
                        game.move(0, -1, True, now)
                    elif key == "RIGHT":
                        game.move(0, 1, True, now)
                    elif key == "UP":
                        game.rotate(now)
                    elif key == "DOWN":
                        if game.move(1, 0, False, now):
                            game.score += 1
                            game.update_high_score()
                            last_drop = now
                    elif key == "SPACE":
                        game.hard_drop(now)
                        last_drop = now

            if not _running:
                break

            if not game.game_over and not game.paused:
                if game.is_clearing():
                    game.finish_clear_if_ready(now)
                    last_drop = now
                else:
                    grounded = not game.is_valid(
                        game.current.row + 1, game.current.col, game.current.blocks
                    )
                    if grounded:
                        if game.lock_start_time < 0:
                            game.lock_start_time = now
                        elif now - game.lock_start_time >= 0.30:
                            game.lock_piece(False, now)
                            last_drop = now
                    else:
                        game.lock_start_time = -1.0
                        if now - last_drop >= game.drop_interval():
                            game.move(1, 0, False, now)
                            last_drop = now

            draw_game(game, sound, now)
            time.sleep(0.016)
    except KeyboardInterrupt:
        pass
    finally:
        cleanup()


if __name__ == "__main__":
    main()
