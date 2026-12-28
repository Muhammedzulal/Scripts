import javax.sound.sampled.*;

public class eightBitMusic {

    private static final float SAMPLE_RATE = 55000f; // CD kalitesi (saniyedeki örnek sayısı)

    public static void main(String[] args) throws LineUnavailableException {
        // 8-bit, mono, signed PCM ses formatı
        AudioFormat format = new AudioFormat(SAMPLE_RATE, 8, 1, true, false);
        SourceDataLine line = AudioSystem.getSourceDataLine(format);
        line.open(format);
        line.start();

        // Tetris (Korobeiniki) Teması - (Frekans Hz, Süre ms)
        double[][] melody = {
                { 659.25, 400 }, // E5
                { 493.88, 200 }, // B4
                { 523.25, 200 }, // C5
                { 587.33, 400 }, // D5
                { 523.25, 200 }, // C5
                { 493.88, 200 }, // B4

                { 440.00, 400 }, // A4
                { 440.00, 200 }, // A4
                { 523.25, 200 }, // C5
                { 659.25, 400 }, // E5
                { 587.33, 200 }, // D5
                { 523.25, 200 }, // C5

                { 493.88, 600 }, // B4 (uzun nota)
                { 523.25, 200 }, // C5
                { 587.33, 400 }, // D5
                { 659.25, 400 }, // E5

                { 523.25, 400 }, // C5
                { 440.00, 400 }, // A4
                { 440.00, 400 }, // A4
                { 0, 200 } // Es
                
        };

        for (double[] note : melody) {
            playSquareWave(line, note[0], (int) note[1], 0.3);
            playSquareWave(line, 0, 20, 0); // Notalar arası çok kısa boşluk (staccato hissi)
            System.out.println(note[0]);
        }

        line.drain();
        line.close();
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
/*
 * double[][] melody = {
 * { 466.16, 400 }, // Bb4
 * { 349.23, 600 }, // F4
 * { 466.16, 170 }, // Bb4
 * { 0, 30 }, // Es (aynı notayı ayırmak için)
 * { 466.16, 100 }, // Bb4
 * { 523.25, 100 }, // C5
 * { 587.33, 100 }, // D5
 * { 622.25, 100 }, // Eb5
 * 
 * { 698.46, 750 }, // F5 (uzun nota)
 * { 0, 50 }, // Es
 * { 698.46, 267 }, // F5 (üçleme)
 * { 739.99, 267 }, // Gb5 (üçleme)
 * { 830.61, 267 }, // Ab5 (üçleme)
 * 
 * { 932.33, 750 }, // Bb5 (uzun nota)
 * { 0, 50 }, // Es
 * { 932.33, 267 }, // Bb5 (üçleme)
 * { 830.61, 267 }, // Ab5 (üçleme)
 * { 739.99, 267 }, // Gb5 (üçleme)
 * 
 * { 830.61, 200 }, // Ab5
 * { 739.99, 200 }, // Gb5
 * { 698.46, 1000 }, // F5 (uzun nota)
 * { 0, 200 } // Es
 * };
 */
//!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
/*
 * double[][] melody = {
 * { 293.66, 180 }, // D4
 * { 349.23, 180 }, // F4
 * { 587.33, 720 }, // D5 (uzun nota)
 * 
 * { 293.66, 180 }, // D4
 * { 349.23, 180 }, // F4
 * { 587.33, 720 }, // D5 (uzun nota)
 * 
 * { 659.25, 540 }, // E5
 * { 698.46, 180 }, // F5
 * { 659.25, 180 }, // E5
 * { 698.46, 180 }, // F5
 * 
 * { 659.25, 180 }, // E5
 * { 523.25, 180 }, // C5
 * { 440.00, 660 }, // A4
 * { 0, 60 }, // Es
 * 
 * { 440.00, 360 }, // A4
 * { 293.66, 360 }, // D4
 * { 349.23, 180 }, // F4
 * { 392.00, 180 }, // G4
 * 
 * { 440.00, 900 }, // A4 (uzun nota)
 * { 0, 180 }, // Es
 * 
 * { 440.00, 360 }, // A4
 * { 293.66, 360 }, // D4
 * { 349.23, 180 }, // F4
 * { 392.00, 180 }, // G4
 * 
 * { 329.63, 900 }, // E4 (uzun nota)
 * { 0, 180 } // Es
 * };
 */