import javax.sound.sampled.AudioFormat;
import javax.sound.sampled.AudioSystem;
import javax.sound.sampled.DataLine;
import javax.sound.sampled.SourceDataLine;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Random;
import java.util.Set;
import java.util.concurrent.ConcurrentLinkedQueue;

public class Tetris {
    private static final int WIDTH = 10;
    private static final int HEIGHT = 20;
    private static final String HIGH_SCORE_FILE = "tetris_highscore.txt";

    // ANSI renk ve kontrol kodlari (Elektronika 60 yesil fosfor gorunumu)
    private static final String ESC = "\u001B[";
    private static final String HOME = ESC + "H";
    private static final String CLEAR = ESC + "2J" + HOME;
    private static final String HIDE_CURSOR = ESC + "?25l";
    private static final String SHOW_CURSOR = ESC + "?25h";
    private static final String ALT_SCREEN_ON = ESC + "?1049h";
    private static final String ALT_SCREEN_OFF = ESC + "?1049l";
    private static final String RESET = ESC + "0m";
    private static final String ERASE_EOL = ESC + "K";
    private static final String C_DIM = ESC + "40;32m";
    private static final String C_BRIGHT = ESC + "40;1;92m";
    private static final String C_FLASH = ESC + "40;1;97m";
    private static final String C_BANNER = ESC + "7;40;1;92m";

    private static final String[] SHAPE_NAMES = { "I", "O", "T", "S", "Z", "J", "L" };
    private static final int[][][] SHAPE_COORDS = {
            { { 0, -1 }, { 0, 0 }, { 0, 1 }, { 0, 2 } }, // I
            { { 0, 0 }, { 0, 1 }, { 1, 0 }, { 1, 1 } }, // O
            { { 0, -1 }, { 0, 0 }, { 0, 1 }, { 1, 0 } }, // T
            { { 0, 0 }, { 0, 1 }, { 1, -1 }, { 1, 0 } }, // S
            { { 0, -1 }, { 0, 0 }, { 1, 0 }, { 1, 1 } }, // Z
            { { 0, -1 }, { 0, 0 }, { 0, 1 }, { 1, 1 } }, // J
            { { 0, -1 }, { 0, 0 }, { 0, 1 }, { 1, -1 } } // L
    };

    private static final Object RENDER_LOCK = new Object();
    private static volatile boolean cleanedUp = false;
    private static volatile boolean running = true;
    private static TerminalInput activeInput;
    private static SoundEngine activeSound;

    // -------------------------------------------------------------------------
    // SES MOTORU (Korobeiniki BGM + Coklu 8-bit SFX mikseri)
    // -------------------------------------------------------------------------
    static class Note {
        final double freq;
        final double beats;

        Note(double freq, double beats) {
            this.freq = freq;
            this.beats = beats;
        }
    }

    static class ToneSegment {
        final double startFreq;
        final double endFreq;
        final double durationSec;
        final double volume;
        final int wave; // 0: kare, 1: ucgen, 2: gurultu (noise)

        ToneSegment(double startFreq, double endFreq, double durationSec, double volume, int wave) {
            this.startFreq = startFreq;
            this.endFreq = endFreq;
            this.durationSec = durationSec;
            this.volume = volume;
            this.wave = wave;
        }
    }

    static class ActiveSfx {
        final ToneSegment[] segments;
        int segIndex = 0;
        int sampleInSeg = 0;
        double phase = 0.0;

        ActiveSfx(ToneSegment[] segments) {
            this.segments = segments;
        }

        double nextSample(int sampleRate, Random rng) {
            if (segIndex >= segments.length) {
                return 0.0;
            }
            ToneSegment s = segments[segIndex];
            int totalSamples = Math.max(1, (int) (s.durationSec * sampleRate));
            double progress = (double) sampleInSeg / totalSamples;
            double freq = s.startFreq + (s.endFreq - s.startFreq) * progress;

            double raw;
            if (s.wave == 0) {
                raw = phase < 0.5 ? 1.0 : -1.0;
            } else if (s.wave == 1) {
                raw = phase < 0.5 ? (4.0 * phase - 1.0) : (3.0 - 4.0 * phase);
            } else {
                raw = rng.nextDouble() * 2.0 - 1.0;
            }

            phase += freq / sampleRate;
            if (phase >= 1.0) {
                phase -= Math.floor(phase);
            }

            // Citirti onlemek icin kisa giris-cikis zarfi
            double attack = Math.min(1.0, sampleInSeg / Math.max(1.0, sampleRate * 0.004));
            double release = Math.min(1.0, (totalSamples - sampleInSeg) / Math.max(1.0, sampleRate * 0.012));
            double env = Math.min(attack, release);

            sampleInSeg++;
            if (sampleInSeg >= totalSamples) {
                segIndex++;
                sampleInSeg = 0;
            }
            return raw * env * s.volume;
        }

        boolean isDone() {
            return segIndex >= segments.length;
        }
    }

    static class SoundEngine {
        private static final int SAMPLE_RATE = 44100;
        private static final int CHUNK_SAMPLES = 512;
        private static final double BASE_BPM = 150.0;

        // Nota frekanslari (Hz)
        private static final double R = 0.0;
        private static final double E2 = 82.41, GS2 = 103.83, A2 = 110.00, B2 = 123.47;
        private static final double C3 = 130.81, D3 = 146.83, E3 = 164.81, F3 = 174.61, GS3 = 207.65, A3 = 220.00,
                B3 = 246.94;
        private static final double C4 = 261.63, D4 = 293.66, E4 = 329.63, GS4 = 415.30, A4 = 440.00, B4 = 493.88;
        private static final double C5 = 523.25, D5 = 587.33, E5 = 659.25, F5 = 698.46, G5 = 783.99, A5 = 880.00;
        private static final double GS5 = 830.61, B5 = 987.77, C6 = 1046.50, E6 = 1318.51;

        // Korobeiniki (Tetris Theme A) - 16 olcu = 64 vurus
        private static final Note[] MELODY = {
                // Bar 1-4
                new Note(E5, 1.0), new Note(B4, 0.5), new Note(C5, 0.5), new Note(D5, 1.0), new Note(C5, 0.5),
                new Note(B4, 0.5),
                new Note(A4, 1.0), new Note(A4, 0.5), new Note(C5, 0.5), new Note(E5, 1.0), new Note(D5, 0.5),
                new Note(C5, 0.5),
                new Note(B4, 1.5), new Note(C5, 0.5), new Note(D5, 1.0), new Note(E5, 1.0),
                new Note(C5, 1.0), new Note(A4, 1.0), new Note(A4, 1.0), new Note(R, 1.0),
                // Bar 5-8
                new Note(R, 0.5), new Note(D5, 1.0), new Note(F5, 0.5), new Note(A5, 1.0), new Note(G5, 0.5),
                new Note(F5, 0.5),
                new Note(E5, 1.5), new Note(C5, 0.5), new Note(E5, 1.0), new Note(D5, 0.5), new Note(C5, 0.5),
                new Note(B4, 1.0), new Note(B4, 0.5), new Note(C5, 0.5), new Note(D5, 1.0), new Note(E5, 1.0),
                new Note(C5, 1.0), new Note(A4, 1.0), new Note(A4, 1.0), new Note(R, 1.0),
                // Bar 9-12 (Kopru)
                new Note(E4, 2.0), new Note(C4, 2.0),
                new Note(D4, 2.0), new Note(B3, 2.0),
                new Note(C4, 2.0), new Note(A3, 2.0),
                new Note(GS3, 2.0), new Note(B3, 1.0), new Note(R, 1.0),
                // Bar 13-16
                new Note(E4, 2.0), new Note(C4, 2.0),
                new Note(D4, 2.0), new Note(B3, 2.0),
                new Note(C4, 1.0), new Note(E4, 1.0), new Note(A4, 2.0),
                new Note(GS4, 3.0), new Note(R, 1.0)
        };

        // Es zamanli bas esligi - 16 olcu = 64 vurus
        private static final Note[] BASS = {
                // Bar 1 (E)
                new Note(E2, 0.5), new Note(E3, 0.5), new Note(E2, 0.5), new Note(E3, 0.5),
                new Note(E2, 0.5), new Note(E3, 0.5), new Note(E2, 0.5), new Note(E3, 0.5),
                // Bar 2 (Am)
                new Note(A2, 0.5), new Note(A3, 0.5), new Note(A2, 0.5), new Note(A3, 0.5),
                new Note(A2, 0.5), new Note(A3, 0.5), new Note(A2, 0.5), new Note(A3, 0.5),
                // Bar 3 (E7)
                new Note(GS2, 0.5), new Note(GS3, 0.5), new Note(GS2, 0.5), new Note(GS3, 0.5),
                new Note(E2, 0.5), new Note(E3, 0.5), new Note(E2, 0.5), new Note(E3, 0.5),
                // Bar 4 (Am)
                new Note(A2, 0.5), new Note(A3, 0.5), new Note(A2, 0.5), new Note(A3, 0.5),
                new Note(A2, 0.5), new Note(A3, 0.5), new Note(B2, 0.5), new Note(C3, 0.5),
                // Bar 5 (Dm)
                new Note(D3, 0.5), new Note(A2, 0.5), new Note(D3, 0.5), new Note(F3, 0.5),
                new Note(D3, 0.5), new Note(A2, 0.5), new Note(D3, 0.5), new Note(A2, 0.5),
                // Bar 6 (Am)
                new Note(A2, 0.5), new Note(E3, 0.5), new Note(A2, 0.5), new Note(E3, 0.5),
                new Note(A2, 0.5), new Note(E3, 0.5), new Note(C3, 0.5), new Note(B2, 0.5),
                // Bar 7 (E)
                new Note(GS2, 0.5), new Note(E3, 0.5), new Note(GS2, 0.5), new Note(E3, 0.5),
                new Note(GS2, 0.5), new Note(E3, 0.5), new Note(E2, 0.5), new Note(GS2, 0.5),
                // Bar 8 (Am)
                new Note(A2, 0.5), new Note(E3, 0.5), new Note(A2, 0.5), new Note(E3, 0.5),
                new Note(A2, 0.5), new Note(E3, 0.5), new Note(A2, 0.5), new Note(R, 0.5),
                // Bar 9 (Am)
                new Note(A2, 0.5), new Note(E3, 0.5), new Note(A2, 0.5), new Note(E3, 0.5),
                new Note(A2, 0.5), new Note(E3, 0.5), new Note(A2, 0.5), new Note(E3, 0.5),
                // Bar 10 (E)
                new Note(GS2, 0.5), new Note(E3, 0.5), new Note(GS2, 0.5), new Note(E3, 0.5),
                new Note(GS2, 0.5), new Note(E3, 0.5), new Note(GS2, 0.5), new Note(E3, 0.5),
                // Bar 11 (Am)
                new Note(A2, 0.5), new Note(E3, 0.5), new Note(A2, 0.5), new Note(E3, 0.5),
                new Note(A2, 0.5), new Note(E3, 0.5), new Note(A2, 0.5), new Note(E3, 0.5),
                // Bar 12 (E)
                new Note(GS2, 0.5), new Note(E3, 0.5), new Note(GS2, 0.5), new Note(E3, 0.5),
                new Note(GS2, 0.5), new Note(E3, 0.5), new Note(GS2, 0.5), new Note(B2, 0.5),
                // Bar 13 (Am)
                new Note(A2, 0.5), new Note(E3, 0.5), new Note(A2, 0.5), new Note(E3, 0.5),
                new Note(A2, 0.5), new Note(E3, 0.5), new Note(A2, 0.5), new Note(E3, 0.5),
                // Bar 14 (E)
                new Note(GS2, 0.5), new Note(E3, 0.5), new Note(GS2, 0.5), new Note(E3, 0.5),
                new Note(GS2, 0.5), new Note(E3, 0.5), new Note(GS2, 0.5), new Note(E3, 0.5),
                // Bar 15 (Am)
                new Note(A2, 0.5), new Note(E3, 0.5), new Note(A2, 0.5), new Note(E3, 0.5),
                new Note(A2, 0.5), new Note(E3, 0.5), new Note(A2, 0.5), new Note(E3, 0.5),
                // Bar 16 (E)
                new Note(GS2, 0.5), new Note(E3, 0.5), new Note(GS2, 0.5), new Note(E3, 0.5),
                new Note(GS2, 0.5), new Note(B2, 0.5), new Note(E3, 0.5), new Note(R, 0.5)
        };

        private static final double[] MELODY_STARTS = buildStarts(MELODY);
        private static final double[] BASS_STARTS = buildStarts(BASS);
        private static final double TOTAL_BEATS = totalBeats(MELODY);

        private final Object sfxLock = new Object();
        private final List<ActiveSfx> activeSfx = new ArrayList<ActiveSfx>();
        private final Random rng = new Random();

        private volatile boolean running = true;
        private volatile boolean musicMuted = false;
        private volatile boolean sfxMuted = false;
        private volatile boolean paused = false;
        private volatile boolean gameOver = false;
        private volatile int level = 1;
        private volatile double beatPos = 0.0;
        private volatile boolean available = false;
        private volatile String errorMsg = null;

        private SourceDataLine line;
        private Thread thread;

        private static double[] buildStarts(Note[] notes) {
            double[] starts = new double[notes.length];
            double sum = 0.0;
            for (int i = 0; i < notes.length; i++) {
                starts[i] = sum;
                sum += notes[i].beats;
            }
            return starts;
        }

        private static double totalBeats(Note[] notes) {
            double sum = 0.0;
            for (Note n : notes) {
                sum += n.beats;
            }
            return sum;
        }

        private static int findNoteIndex(double[] starts, double beat) {
            int last = starts.length - 1;
            for (int i = 0; i < last; i++) {
                if (beat >= starts[i] && beat < starts[i + 1]) {
                    return i;
                }
            }
            return last;
        }

        void start() {
            try {
                AudioFormat format = new AudioFormat((float) SAMPLE_RATE, 16, 1, true, false);
                DataLine.Info info = new DataLine.Info(SourceDataLine.class, format);
                line = (SourceDataLine) AudioSystem.getLine(info);
                line.open(format, 4096);
                line.start();
                available = true;
            } catch (Exception e) {
                available = false;
                errorMsg = e.getClass().getSimpleName();
                return;
            }

            thread = new Thread(this::mixLoop, "TetrisAudio");
            thread.setDaemon(true);
            thread.start();
        }

        private void mixLoop() {
            byte[] buf = new byte[CHUNK_SAMPLES * 2];
            double leadPhase = 0.0;
            double bassPhase = 0.0;

            while (running) {
                double tempoMult = 1.0 + Math.min(0.38, (level - 1) * 0.045);
                double beatsPerSample = ((BASE_BPM * tempoMult) / 60.0) / SAMPLE_RATE;

                for (int i = 0; i < CHUNK_SAMPLES; i++) {
                    double mix = 0.0;

                    if (!musicMuted && !paused && !gameOver) {
                        double bp = beatPos;
                        int mIdx = findNoteIndex(MELODY_STARTS, bp);
                        Note mNote = MELODY[mIdx];
                        double mLocal = bp - MELODY_STARTS[mIdx];
                        double mFrac = mLocal / mNote.beats;

                        if (mNote.freq > 0.0 && mFrac < 0.88) {
                            // 25% pulse-width kare dalga (Game Boy tonu)
                            double sq = leadPhase < 0.25 ? 0.95 : -0.95;
                            double mEnv = Math.min(1.0, mFrac / 0.04) * Math.min(1.0, (0.88 - mFrac) / 0.08);
                            mix += sq * mEnv * 0.12;
                            leadPhase += mNote.freq / SAMPLE_RATE;
                            if (leadPhase >= 1.0)
                                leadPhase -= Math.floor(leadPhase);
                        }

                        int bIdx = findNoteIndex(BASS_STARTS, bp);
                        Note bNote = BASS[bIdx];
                        double bLocal = bp - BASS_STARTS[bIdx];
                        double bFrac = bLocal / bNote.beats;

                        if (bNote.freq > 0.0 && bFrac < 0.86) {
                            // Ucgen dalga + hafif 2. harmonik (kucuk hoparlorlerde de duyulsun)
                            double tri1 = bassPhase < 0.5 ? (4.0 * bassPhase - 1.0) : (3.0 - 4.0 * bassPhase);
                            double p2 = (bassPhase * 2.0) % 1.0;
                            double tri2 = p2 < 0.5 ? (4.0 * p2 - 1.0) : (3.0 - 4.0 * p2);
                            double bWave = tri1 * 0.72 + tri2 * 0.28;
                            double bEnv = Math.min(1.0, bFrac / 0.05) * Math.min(1.0, (0.86 - bFrac) / 0.12);
                            mix += bWave * bEnv * 0.16;
                            bassPhase += bNote.freq / SAMPLE_RATE;
                            if (bassPhase >= 1.0)
                                bassPhase -= Math.floor(bassPhase);
                        }

                        beatPos += beatsPerSample;
                        if (beatPos >= TOTAL_BEATS) {
                            beatPos -= TOTAL_BEATS;
                        }
                    }

                    if (!sfxMuted) {
                        synchronized (sfxLock) {
                            Iterator<ActiveSfx> it = activeSfx.iterator();
                            while (it.hasNext()) {
                                ActiveSfx sfx = it.next();
                                mix += sfx.nextSample(SAMPLE_RATE, rng);
                                if (sfx.isDone()) {
                                    it.remove();
                                }
                            }
                        }
                    }

                    if (mix > 0.95)
                        mix = 0.95;
                    else if (mix < -0.95)
                        mix = -0.95;

                    short sample = (short) (mix * 28000.0);
                    buf[i * 2] = (byte) (sample & 0xFF);
                    buf[i * 2 + 1] = (byte) ((sample >> 8) & 0xFF);
                }

                try {
                    line.write(buf, 0, buf.length);
                } catch (Exception e) {
                    break;
                }
            }
        }

        private void trigger(ToneSegment... segs) {
            if (!available || sfxMuted)
                return;
            synchronized (sfxLock) {
                if (activeSfx.size() < 8) {
                    activeSfx.add(new ActiveSfx(segs));
                }
            }
        }

        void playMove() {
            trigger(new ToneSegment(210, 150, 0.022, 0.08, 0));
        }

        void playRotate() {
            trigger(new ToneSegment(520, 790, 0.050, 0.15, 0));
        }

        void playLock() {
            // Blok yerlesme tok vurus sesi
            trigger(
                    new ToneSegment(220, 95, 0.075, 0.24, 1),
                    new ToneSegment(0, 0, 0.025, 0.10, 2));
        }

        void playHardDrop() {
            // Hizli dusus + sert yerlesme carpma sesi
            trigger(
                    new ToneSegment(420, 85, 0.085, 0.26, 1),
                    new ToneSegment(120, 55, 0.060, 0.22, 2));
        }

        void playClear() {
            trigger(
                    new ToneSegment(C5, C5, 0.055, 0.20, 0),
                    new ToneSegment(E5, E5, 0.055, 0.20, 0),
                    new ToneSegment(G5, G5, 0.055, 0.22, 0),
                    new ToneSegment(C6, C6, 0.110, 0.22, 0));
        }

        void playTetris() {
            trigger(
                    new ToneSegment(E5, E5, 0.065, 0.22, 0),
                    new ToneSegment(GS5, GS5, 0.065, 0.22, 0),
                    new ToneSegment(B5, B5, 0.065, 0.24, 0),
                    new ToneSegment(E6, E6, 0.095, 0.26, 0),
                    new ToneSegment(B5, B5, 0.065, 0.22, 0),
                    new NoteEndSegment(E6, 0.200, 0.26));
        }

        void playLevelUp() {
            trigger(
                    new ToneSegment(C5, C5, 0.060, 0.20, 0),
                    new ToneSegment(G5, G5, 0.060, 0.20, 0),
                    new ToneSegment(C6, C6, 0.060, 0.22, 0),
                    new ToneSegment(E6, E6, 0.140, 0.22, 0));
        }

        void playPause() {
            trigger(
                    new ToneSegment(460, 460, 0.045, 0.14, 0),
                    new ToneSegment(340, 340, 0.055, 0.14, 0));
        }

        void playGameOver() {
            trigger(
                    new ToneSegment(E5, E5, 0.14, 0.20, 0),
                    new ToneSegment(D5, D5, 0.14, 0.20, 0),
                    new ToneSegment(C5, C5, 0.14, 0.20, 0),
                    new ToneSegment(B4, B4, 0.16, 0.20, 0),
                    new ToneSegment(A4, A4, 0.16, 0.20, 0),
                    new ToneSegment(GS4, GS4, 0.16, 0.20, 0),
                    new ToneSegment(A4, GS4, 0.34, 0.20, 1));
        }

        void resetMusic() {
            beatPos = 0.0;
            gameOver = false;
            paused = false;
            level = 1;
            synchronized (sfxLock) {
                activeSfx.clear();
            }
        }

        void toggleMusic() {
            musicMuted = !musicMuted;
        }

        void toggleSfx() {
            sfxMuted = !sfxMuted;
            if (!sfxMuted) {
                playRotate();
            }
        }

        boolean isMusicMuted() {
            return musicMuted;
        }

        boolean isSfxMuted() {
            return sfxMuted;
        }

        boolean isAvailable() {
            return available;
        }

        String getErrorMsg() {
            return errorMsg;
        }

        void setPaused(boolean p) {
            this.paused = p;
        }

        void setGameOver(boolean g) {
            this.gameOver = g;
        }

        void setLevel(int lvl) {
            this.level = lvl;
        }

        void close() {
            running = false;
            if (line != null) {
                try {
                    line.stop();
                    line.flush();
                    line.close();
                } catch (Exception ignored) {
                }
            }
        }
    }

    static class NoteEndSegment extends ToneSegment {
        NoteEndSegment(double freq, double dur, double vol) {
            super(freq, freq, dur, vol, 0);
        }
    }

    // -------------------------------------------------------------------------
    // TERMINAL GIRIS (Windows: PowerShell ReadKey + VT100 | Unix: stty raw)
    // -------------------------------------------------------------------------
    static class TerminalInput {
        private final ConcurrentLinkedQueue<String> queue = new ConcurrentLinkedQueue<String>();
        private final boolean isWindows = System.getProperty("os.name").toLowerCase(Locale.ROOT).contains("win");
        private Process psProcess;
        private Thread readerThread;
        private volatile boolean active = true;
        private volatile String initError = null;

        boolean start() {
            if (isWindows) {
                return startWindows();
            }
            return startUnix();
        }

        private boolean startWindows() {
            // 1) CONOUT$ uzerinde ENABLE_VIRTUAL_TERMINAL_PROCESSING (0x4) acilir
            // 2) [Console]::ReadKey($true) ile Enter gerektirmeden tus okunur
            String psScript = "try {\n"
                    + " Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public class VtWin {"
                    + " [DllImport(\"kernel32.dll\", CharSet = CharSet.Auto, SetLastError = true)]"
                    + " public static extern IntPtr CreateFile(string n, uint a, uint s, IntPtr sec, uint d, uint f, IntPtr t);"
                    + " [DllImport(\"kernel32.dll\")] public static extern bool GetConsoleMode(IntPtr h, out uint m);"
                    + " [DllImport(\"kernel32.dll\")] public static extern bool SetConsoleMode(IntPtr h, uint m);"
                    + " [DllImport(\"kernel32.dll\")] public static extern bool CloseHandle(IntPtr h);"
                    + " public static void Enable() {"
                    + " IntPtr h = CreateFile(\"CONOUT$\", 0xC0000000u, 3u, IntPtr.Zero, 3u, 0u, IntPtr.Zero);"
                    + " if (h != new IntPtr(-1)) { uint m; if (GetConsoleMode(h, out m)) SetConsoleMode(h, m | 4u); CloseHandle(h); }"
                    + " } }';\n"
                    + " [VtWin]::Enable();\n"
                    + "} catch {}\n"
                    + "try {\n"
                    + " [Console]::WriteLine('READY');\n"
                    + " [Console]::Out.Flush();\n"
                    + " while ($true) {\n"
                    + "   $k = [Console]::ReadKey($true);\n"
                    + "   [Console]::WriteLine($k.Key.ToString());\n"
                    + "   [Console]::Out.Flush();\n"
                    + " }\n"
                    + "} catch {\n"
                    + " [Console]::WriteLine('ERR:' + $_.Exception.Message);\n"
                    + " [Console]::Out.Flush();\n"
                    + "}\n";

            String encoded = Base64.getEncoder().encodeToString(psScript.getBytes(StandardCharsets.UTF_16LE));
            try {
                ProcessBuilder pb = new ProcessBuilder(
                        "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded);
                pb.redirectInput(ProcessBuilder.Redirect.INHERIT);
                pb.redirectOutput(ProcessBuilder.Redirect.PIPE);
                pb.redirectError(ProcessBuilder.Redirect.PIPE);
                psProcess = pb.start();

                drainStream(psProcess.getErrorStream());

                BufferedReader br = new BufferedReader(
                        new InputStreamReader(psProcess.getInputStream(), StandardCharsets.UTF_8));

                // READY sinyalini bekle (VT modunun acildigindan emin ol)
                String line;
                while ((line = br.readLine()) != null) {
                    line = line.trim();
                    if (line.equals("READY")) {
                        break;
                    }
                    if (line.startsWith("ERR:")) {
                        initError = line.substring(4);
                        return false;
                    }
                }
                if (line == null) {
                    initError = "PowerShell tus okuyucu baslatilamadi.";
                    return false;
                }

                readerThread = new Thread(() -> {
                    try {
                        String keyLine;
                        while (active && (keyLine = br.readLine()) != null) {
                            String k = keyLine.trim();
                            if (k.startsWith("ERR:")) {
                                queue.add("QUIT");
                                break;
                            }
                            String mapped = mapWindowsKey(k);
                            if (mapped != null) {
                                queue.add(mapped);
                            }
                        }
                    } catch (IOException ignored) {
                    }
                }, "TetrisKeyReader");
                readerThread.setDaemon(true);
                readerThread.start();
                return true;
            } catch (Exception e) {
                initError = e.getMessage();
                return false;
            }
        }

        private void drainStream(InputStream is) {
            Thread t = new Thread(() -> {
                byte[] dump = new byte[512];
                try {
                    while (active && is.read(dump) != -1) {
                        // stderr tamponu dolmasin
                    }
                } catch (IOException ignored) {
                }
            }, "TetrisErrDrain");
            t.setDaemon(true);
            t.start();
        }

        private String mapWindowsKey(String k) {
            String u = k.toUpperCase(Locale.ROOT);
            switch (u) {
                case "LEFTARROW":
                case "A":
                    return "LEFT";
                case "RIGHTARROW":
                case "D":
                    return "RIGHT";
                case "UPARROW":
                case "W":
                    return "UP";
                case "DOWNARROW":
                case "S":
                    return "DOWN";
                case "SPACEBAR":
                    return "SPACE";
                case "P":
                    return "PAUSE";
                case "R":
                    return "RESTART";
                case "Q":
                    return "QUIT";
                case "M":
                    return "MUSIC";
                case "F":
                    return "SFX";
                case "G":
                    return "GHOST";
                default:
                    return null;
            }
        }

        private boolean startUnix() {
            try {
                new ProcessBuilder("sh", "-c", "stty raw -echo < /dev/tty")
                        .inheritIO().start().waitFor();
            } catch (Exception e) {
                initError = e.getMessage();
                return false;
            }

            readerThread = new Thread(() -> {
                try {
                    InputStream in = System.in;
                    while (active) {
                        int ch = in.read();
                        if (ch == -1 || ch == 3) { // EOF veya Ctrl+C
                            queue.add("QUIT");
                            break;
                        }
                        if (ch == 27) {
                            if (in.available() > 0 && in.read() == '[') {
                                int arrow = in.read();
                                if (arrow == 'A')
                                    queue.add("UP");
                                else if (arrow == 'B')
                                    queue.add("DOWN");
                                else if (arrow == 'C')
                                    queue.add("RIGHT");
                                else if (arrow == 'D')
                                    queue.add("LEFT");
                            }
                        } else if (ch == ' ') {
                            queue.add("SPACE");
                        } else if (ch == 'a' || ch == 'A') {
                            queue.add("LEFT");
                        } else if (ch == 'd' || ch == 'D') {
                            queue.add("RIGHT");
                        } else if (ch == 'w' || ch == 'W') {
                            queue.add("UP");
                        } else if (ch == 's' || ch == 'S') {
                            queue.add("DOWN");
                        } else if (ch == 'p' || ch == 'P') {
                            queue.add("PAUSE");
                        } else if (ch == 'r' || ch == 'R') {
                            queue.add("RESTART");
                        } else if (ch == 'q' || ch == 'Q') {
                            queue.add("QUIT");
                        } else if (ch == 'm' || ch == 'M') {
                            queue.add("MUSIC");
                        } else if (ch == 'f' || ch == 'F') {
                            queue.add("SFX");
                        } else if (ch == 'g' || ch == 'G') {
                            queue.add("GHOST");
                        }
                    }
                } catch (IOException ignored) {
                }
            }, "TetrisUnixKeys");
            readerThread.setDaemon(true);
            readerThread.start();
            return true;
        }

        String poll() {
            return queue.poll();
        }

        String getInitError() {
            return initError;
        }

        void close() {
            active = false;
            if (isWindows) {
                if (psProcess != null) {
                    psProcess.destroyForcibly();
                }
            } else {
                try {
                    new ProcessBuilder("sh", "-c", "stty sane < /dev/tty")
                            .inheritIO().start().waitFor();
                } catch (Exception ignored) {
                }
            }
        }
    }

    // -------------------------------------------------------------------------
    // OYUN MANTIGI
    // -------------------------------------------------------------------------
    static class Piece {
        final int shapeIndex;
        int[][] blocks;
        int row;
        int col;

        Piece(int shapeIndex) {
            this.shapeIndex = shapeIndex;
            this.blocks = copyBlocks(SHAPE_COORDS[shapeIndex]);
            this.row = 0;
            this.col = WIDTH / 2 - 1;
        }

        static int[][] copyBlocks(int[][] src) {
            int[][] dst = new int[src.length][2];
            for (int i = 0; i < src.length; i++) {
                dst[i][0] = src[i][0];
                dst[i][1] = src[i][1];
            }
            return dst;
        }

        int[][] rotatedBlocks() {
            if ("O".equals(SHAPE_NAMES[shapeIndex])) {
                return copyBlocks(blocks);
            }
            int[][] res = new int[blocks.length][2];
            for (int i = 0; i < blocks.length; i++) {
                res[i][0] = blocks[i][1];
                res[i][1] = -blocks[i][0];
            }
            return res;
        }
    }

    static class TetrisGame {
        private final SoundEngine sound;
        private final Random rng = new Random();
        private final List<Integer> bag = new ArrayList<Integer>();

        int[][] board = new int[HEIGHT][WIDTH];
        int score;
        int highScore;
        int lines;
        int level;
        boolean gameOver;
        boolean paused;
        boolean showGhost = true;

        Piece current;
        Piece next;

        // Satir silme animasyonu & yerlesme toleransi (lock delay)
        final Set<Integer> clearingRows = new HashSet<Integer>();
        double clearEndTime = -1.0;
        double lockStartTime = -1.0;
        int lockResets = 0;

        TetrisGame(SoundEngine sound) {
            this.sound = sound;
            this.highScore = loadHighScore();
            reset();
        }

        void reset() {
            board = new int[HEIGHT][WIDTH];
            score = 0;
            lines = 0;
            level = 1;
            gameOver = false;
            paused = false;
            clearingRows.clear();
            clearEndTime = -1.0;
            lockStartTime = -1.0;
            lockResets = 0;
            bag.clear();
            sound.resetMusic();
            next = drawFromBag();
            current = spawnPiece();
        }

        private Piece drawFromBag() {
            if (bag.isEmpty()) {
                for (int i = 0; i < SHAPE_NAMES.length; i++) {
                    bag.add(i);
                }
                Collections.shuffle(bag, rng);
            }
            return new Piece(bag.remove(bag.size() - 1));
        }

        private Piece spawnPiece() {
            Piece p = next;
            next = drawFromBag();
            lockStartTime = -1.0;
            lockResets = 0;
            if (!isValid(p.row, p.col, p.blocks)) {
                gameOver = true;
                sound.setGameOver(true);
                sound.playGameOver();
                updateHighScore();
            }
            return p;
        }

        boolean isValid(int row, int col, int[][] blocks) {
            for (int[] b : blocks) {
                int r = row + b[0];
                int c = col + b[1];
                if (c < 0 || c >= WIDTH || r >= HEIGHT) {
                    return false;
                }
                if (r >= 0 && board[r][c] != 0) {
                    return false;
                }
            }
            return true;
        }

        boolean isClearing() {
            return !clearingRows.isEmpty();
        }

        boolean move(int dr, int dc, boolean playSound, double now) {
            if (isValid(current.row + dr, current.col + dc, current.blocks)) {
                current.row += dr;
                current.col += dc;
                if (playSound) {
                    sound.playMove();
                }
                if (!isValid(current.row + 1, current.col, current.blocks)) {
                    if (lockStartTime >= 0 && lockResets < 5 && dr == 0) {
                        lockStartTime = now;
                        lockResets++;
                    }
                } else {
                    lockStartTime = -1.0;
                }
                return true;
            }
            return false;
        }

        boolean rotate(double now) {
            int[][] rotated = current.rotatedBlocks();
            int[] offsets = { 0, -1, 1, -2, 2 };
            for (int off : offsets) {
                if (isValid(current.row, current.col + off, rotated)) {
                    current.blocks = rotated;
                    current.col += off;
                    sound.playRotate();
                    if (!isValid(current.row + 1, current.col, current.blocks)) {
                        if (lockStartTime >= 0 && lockResets < 5) {
                            lockStartTime = now;
                            lockResets++;
                        }
                    } else {
                        lockStartTime = -1.0;
                    }
                    return true;
                }
            }
            return false;
        }

        void hardDrop(double now) {
            int dropped = 0;
            while (isValid(current.row + 1, current.col, current.blocks)) {
                current.row++;
                dropped++;
            }
            score += dropped * 2;
            updateHighScore();
            lockPiece(true, now);
        }

        void lockPiece(boolean fromHardDrop, double now) {
            for (int[] b : current.blocks) {
                int r = current.row + b[0];
                int c = current.col + b[1];
                if (r < 0) {
                    gameOver = true;
                    sound.setGameOver(true);
                    sound.playGameOver();
                    updateHighScore();
                    return;
                }
                board[r][c] = 1;
            }
            lockStartTime = -1.0;
            lockResets = 0;

            clearingRows.clear();
            for (int r = 0; r < HEIGHT; r++) {
                boolean full = true;
                for (int c = 0; c < WIDTH; c++) {
                    if (board[r][c] == 0) {
                        full = false;
                        break;
                    }
                }
                if (full) {
                    clearingRows.add(r);
                }
            }

            if (clearingRows.isEmpty()) {
                if (fromHardDrop) {
                    sound.playHardDrop();
                } else {
                    sound.playLock();
                }
                current = spawnPiece();
            } else {
                if (clearingRows.size() == 4) {
                    sound.playTetris();
                } else {
                    sound.playClear();
                }
                clearEndTime = now + 0.16;
            }
        }

        void finishClearIfReady(double now) {
            if (isClearing() && now >= clearEndTime) {
                int cleared = clearingRows.size();
                List<int[]> remaining = new ArrayList<int[]>();
                for (int r = 0; r < HEIGHT; r++) {
                    if (!clearingRows.contains(r)) {
                        remaining.add(board[r]);
                    }
                }
                while (remaining.size() < HEIGHT) {
                    remaining.add(0, new int[WIDTH]);
                }
                for (int r = 0; r < HEIGHT; r++) {
                    board[r] = remaining.get(r);
                }
                clearingRows.clear();
                clearEndTime = -1.0;

                int[] pts = { 0, 100, 300, 500, 800 };
                score += pts[Math.min(cleared, 4)] * level;
                lines += cleared;
                int newLevel = lines / 10 + 1;
                if (newLevel > level) {
                    level = newLevel;
                    sound.setLevel(level);
                    sound.playLevelUp();
                }
                updateHighScore();
                current = spawnPiece();
            }
        }

        int ghostRow() {
            int gr = current.row;
            while (isValid(gr + 1, current.col, current.blocks)) {
                gr++;
            }
            return gr;
        }

        double dropInterval() {
            return Math.max(0.08, 0.72 - (level - 1) * 0.06);
        }

        private void updateHighScore() {
            if (score > highScore) {
                highScore = score;
                saveHighScore(highScore);
            }
        }

        private int loadHighScore() {
            Path path = Paths.get(HIGH_SCORE_FILE);
            try {
                if (Files.exists(path)) {
                    String text = new String(Files.readAllBytes(path), StandardCharsets.UTF_8).trim();
                    return Math.max(0, Integer.parseInt(text));
                }
            } catch (Exception ignored) {
            }
            return 0;
        }

        private void saveHighScore(int val) {
            try {
                Files.write(Paths.get(HIGH_SCORE_FILE), String.valueOf(val).getBytes(StandardCharsets.UTF_8));
            } catch (Exception ignored) {
            }
        }
    }

    // -------------------------------------------------------------------------
    // CIZIM (Elektronika 60 ASCII arayuzu)
    // -------------------------------------------------------------------------
    private static String padRight(String s, int len) {
        if (s.length() >= len) {
            return s.substring(0, len);
        }
        StringBuilder sb = new StringBuilder(len);
        sb.append(s);
        while (sb.length() < len) {
            sb.append(' ');
        }
        return sb.toString();
    }

    private static String buildPreviewRow(Piece next, int row) {
        StringBuilder sb = new StringBuilder(8);
        for (int c = -1; c <= 2; c++) {
            boolean hit = false;
            for (int[] b : next.blocks) {
                if (b[0] == row && b[1] == c) {
                    hit = true;
                    break;
                }
            }
            sb.append(hit ? "[]" : "  ");
        }
        return sb.toString();
    }

    private static void drawGame(TetrisGame game, SoundEngine sound, double now) {
        StringBuilder sb = new StringBuilder(2600);
        sb.append(HOME).append(C_BRIGHT).append('\n');

        boolean[][] active = new boolean[HEIGHT][WIDTH];
        boolean[][] ghost = new boolean[HEIGHT][WIDTH];

        if (!game.gameOver && !game.isClearing()) {
            for (int[] b : game.current.blocks) {
                int r = game.current.row + b[0];
                int c = game.current.col + b[1];
                if (r >= 0 && r < HEIGHT && c >= 0 && c < WIDTH) {
                    active[r][c] = true;
                }
            }
            if (game.showGhost) {
                int gr = game.ghostRow();
                for (int[] b : game.current.blocks) {
                    int r = gr + b[0];
                    int c = game.current.col + b[1];
                    if (r >= 0 && r < HEIGHT && c >= 0 && c < WIDTH && !active[r][c]) {
                        ghost[r][c] = true;
                    }
                }
            }
        }

        boolean flashPhase = ((long) (now * 22.0)) % 2 == 0;
        String musicText = !sound.isAvailable() ? "YOK" : (sound.isMusicMuted() ? "KAPALI" : "ACIK");
        String sfxText = !sound.isAvailable() ? "YOK" : (sound.isSfxMuted() ? "KAPALI" : "ACIK");

        String[] left = new String[HEIGHT];
        Arrays.fill(left, "");
        left[0] = "ELEKTRONIKA 60";
        left[1] = "-------------------";
        left[3] = "SKOR  : " + game.score;
        left[4] = "REKOR : " + game.highScore;
        left[5] = "SATIR : " + game.lines;
        left[6] = "SEVIYE: " + game.level;
        left[8] = "SIRADAKI:";
        left[9] = "  " + buildPreviewRow(game.next, 0);
        left[10] = "  " + buildPreviewRow(game.next, 1);
        left[12] = "MUZIK : " + musicText;
        left[13] = "EFEKT : " + sfxText;
        left[14] = "GOLGE : " + (game.showGhost ? "ACIK" : "KAPALI");
        if (!sound.isAvailable() && sound.getErrorMsg() != null) {
            left[16] = "SES HATA:" + sound.getErrorMsg();
        }

        String[] right = new String[HEIGHT];
        Arrays.fill(right, "");
        right[0] = "KONTROLLER";
        right[1] = "-----------------------";
        right[3] = "<- / A  : Sol";
        right[4] = "-> / D  : Sag";
        right[5] = " ^ / W  : Dondur";
        right[6] = " v / S  : Hizlan";
        right[7] = "SPACE   : Hizli Birak";
        right[8] = "G       : Golge Ac/Kapa";
        right[9] = "M       : Muzik Ac/Kapa";
        right[10] = "F       : Efekt Ac/Kapa";
        right[11] = "P       : Duraklat";
        right[12] = "R       : Yeniden Basla";
        right[13] = "Q       : Cikis";

        for (int r = 0; r < HEIGHT; r++) {
            sb.append("  ").append(C_BRIGHT).append(padRight(left[r], 19)).append("  ");
            sb.append("<!");

            if (game.paused && !game.gameOver && (r == 8 || r == 9 || r == 10)) {
                String msg = r == 8 ? "                    "
                        : r == 9 ? "    DURAKLATILDI    "
                                : "    P: Devam Et     ";
                sb.append(C_BANNER).append(msg).append(C_BRIGHT);
            } else if (game.gameOver && (r == 8 || r == 9 || r == 10)) {
                String msg = r == 8 ? "     OYUN BITTI     "
                        : r == 9 ? "  R: Tekrar  Q: Cik "
                                : "                    ";
                sb.append(C_BANNER).append(msg).append(C_BRIGHT);
            } else if (game.clearingRows.contains(r)) {
                String cell = flashPhase ? "##" : "==";
                sb.append(C_FLASH);
                for (int c = 0; c < WIDTH; c++) {
                    sb.append(cell);
                }
                sb.append(C_BRIGHT);
            } else {
                for (int c = 0; c < WIDTH; c++) {
                    if (game.board[r][c] != 0 || active[r][c]) {
                        sb.append(C_BRIGHT).append("[]");
                    } else if (ghost[r][c]) {
                        sb.append(C_DIM).append("::");
                    } else {
                        sb.append(C_DIM).append(" .");
                    }
                }
                sb.append(C_BRIGHT);
            }

            sb.append("!>  ").append(right[r]).append(ERASE_EOL).append('\n');
        }

        sb.append("  ").append(padRight("", 19)).append("  <!====================!>").append(ERASE_EOL).append('\n');
        sb.append("  ").append(padRight("", 19)).append("    \\/\\/\\/\\/\\/\\/\\/\\/\\/\\/  ").append(ERASE_EOL)
                .append(RESET);

        synchronized (RENDER_LOCK) {
            if (cleanedUp) {
                return;
            }
            System.out.print(sb.toString());
            System.out.flush();
        }
    }

    // -------------------------------------------------------------------------
    // ANA PROGRAM
    // -------------------------------------------------------------------------
    private static void cleanup() {
        synchronized (RENDER_LOCK) {
            if (cleanedUp)
                return;
            cleanedUp = true;
            running = false;
            if (activeSound != null) {
                activeSound.close();
            }
            if (activeInput != null) {
                activeInput.close();
            }
            System.out.print(RESET + CLEAR + SHOW_CURSOR + ALT_SCREEN_OFF);
            System.out.flush();
        }
    }

    public static void main(String[] args) {
        System.out.println("Terminal ve ses motoru hazirlaniyor...");

        TerminalInput input = new TerminalInput();
        activeInput = input;
        if (!input.start()) {
            System.out.println("Hata: Terminal tus okuyucu baslatilamadi.");
            if (input.getInitError() != null) {
                System.out.println("Detay: " + input.getInitError());
            }
            System.out.println(
                    "Lutfen programi dogrudan gercek bir terminalde (CMD / PowerShell / Windows Terminal) calistirin.");
            return;
        }

        SoundEngine sound = new SoundEngine();
        activeSound = sound;
        sound.start();

        Runtime.getRuntime().addShutdownHook(new Thread(Tetris::cleanup));

        TetrisGame game = new TetrisGame(sound);

        System.out.print(ALT_SCREEN_ON + HIDE_CURSOR + CLEAR);
        System.out.flush();

        double lastDrop = System.nanoTime() / 1e9;

        try {
            running = true;
            while (running) {
                double now = System.nanoTime() / 1e9;

                int maxPerFrame = 6;
                String key;
                while (maxPerFrame-- > 0 && (key = input.poll()) != null) {
                    if ("QUIT".equals(key)) {
                        running = false;
                        break;
                    } else if ("MUSIC".equals(key)) {
                        sound.toggleMusic();
                    } else if ("SFX".equals(key)) {
                        sound.toggleSfx();
                    } else if ("GHOST".equals(key)) {
                        game.showGhost = !game.showGhost;
                    } else if ("RESTART".equals(key)) {
                        game.reset();
                        lastDrop = now;
                    } else if ("PAUSE".equals(key) && !game.gameOver) {
                        game.paused = !game.paused;
                        sound.setPaused(game.paused);
                        sound.playPause();
                        lastDrop = now;
                    } else if (!game.gameOver && !game.paused && !game.isClearing()) {
                        if ("LEFT".equals(key)) {
                            game.move(0, -1, true, now);
                        } else if ("RIGHT".equals(key)) {
                            game.move(0, 1, true, now);
                        } else if ("UP".equals(key)) {
                            game.rotate(now);
                        } else if ("DOWN".equals(key)) {
                            if (game.move(1, 0, false, now)) {
                                game.score += 1;
                                game.updateHighScore();
                                lastDrop = now;
                            }
                        } else if ("SPACE".equals(key)) {
                            game.hardDrop(now);
                            lastDrop = now;
                        }
                    }
                }

                if (!running) {
                    break;
                }

                if (!game.gameOver && !game.paused) {
                    if (game.isClearing()) {
                        game.finishClearIfReady(now);
                        lastDrop = now;
                    } else {
                        boolean grounded = !game.isValid(game.current.row + 1, game.current.col, game.current.blocks);
                        if (grounded) {
                            if (game.lockStartTime < 0) {
                                game.lockStartTime = now;
                            } else if (now - game.lockStartTime >= 0.30) {
                                game.lockPiece(false, now);
                                lastDrop = now;
                            }
                        } else {
                            game.lockStartTime = -1.0;
                            if (now - lastDrop >= game.dropInterval()) {
                                game.move(1, 0, false, now);
                                lastDrop = now;
                            }
                        }
                    }
                }

                drawGame(game, sound, now);
                Thread.sleep(16);
            }
        } catch (InterruptedException ignored) {
            Thread.currentThread().interrupt();
        } finally {
            cleanup();
        }
    }
}
