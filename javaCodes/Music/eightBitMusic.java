import javax.sound.sampled.*;

public class eightBitMusic {

    private static final float SAMPLE_RATE = 55000f; // CD kalitesi (saniyedeki örnek sayısı)

    public static void main(String[] args) throws LineUnavailableException {
        // 8-bit, mono, signed PCM ses formatı
        AudioFormat format = new AudioFormat(SAMPLE_RATE, 8, 1, true, false);
        SourceDataLine line = AudioSystem.getSourceDataLine(format);
        line.open(format);
        line.start();

        // Çalmak istediğin melodiyi MusicNotes üzerinden seçebilirsin:
        //playMelody(line, MusicNotes.SARIAS_SONG);
       playMelody(line, MusicNotes.TETRIS);
       /// playMelody(line, MusicNotes.ARKADASIM_ESSEK);
        // playMelody(line, MusicNotes.ZELDA_MAIN_THEME);
        // playMelody(line, MusicNotes.SONG_OF_STORMS);

        line.drain();
        line.close();
    }

    private static void playMelody(SourceDataLine line, Object[][] melody) {
        for (Object[] note : melody) {
            String noteName = (String) note[0];
            int duration = ((Number) note[1]).intValue();
            double freq = MusicNotes.getFrequency(noteName);

            playSquareWave(line, freq, duration, 0.3);
            playSquareWave(line, 0, 20, 0); // Notalar arası çok kısa boşluk (staccato hissi)
            System.out.printf("%s (%.2f Hz)%n", noteName, freq);
        }
    }

    /**
     * Kare dalga (8-bit atari sesi) üretir ve ses kartına gönderir.
     *
     * @param line     Ses çıkış hattı
     * @param freq     Frekans (Hz) - 0 ise sessizlik üretir
     * @param duration Süre (milisaniye)
     * @param volume   Ses seviyesi (0.0 - 1.0 arası)
     */
    private static void playSquareWave(SourceDataLine line, double freq, int duration, double volume) {
        int numSamples = (int) ((duration / 1000.0) * SAMPLE_RATE);
        byte[] buffer = new byte[numSamples];

        for (int i = 0; i < numSamples; i++) {
            if (freq == 0) {
                buffer[i] = 0;
            } else {
                // Sinüs dalgasının pozitif olduğu yerleri +1, negatif olduğu yerleri -1 yaparak Kare Dalga elde ediyoruz
                double angle = 2.0 * Math.PI * i * freq / SAMPLE_RATE;
                double wave = Math.sin(angle) >= 0 ? 1.0 : -1.0;

                // 8-bit signed byte aralığı -127 ile +127 arasıdır
                buffer[i] = (byte) (wave * 127 * volume);
            }
        }
        line.write(buffer, 0, buffer.length);
    }
}
