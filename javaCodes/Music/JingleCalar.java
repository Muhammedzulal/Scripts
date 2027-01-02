import javax.sound.sampled.*;

public class JingleCalar {
    public static void main(String[] args) throws Exception {
        // 1. Ses formatını belirle (44100 Hz, 8-bit, Mono, İşaretli, Little-Endian)
        float orneklemeHizi = 44100;
        AudioFormat format = new AudioFormat(orneklemeHizi, 8, 1, true, false);

        // 2. Hoparlöre giden ses hattını aç ve başlat
        SourceDataLine hat = AudioSystem.getSourceDataLine(format);
        hat.open(format);
        hat.start();

        // 3. Çalınacak notaların frekansları (Do, Mi, Sol, İnce Do) ve süreleri (ms)
        double[] notalar = { 523.25, 659.25, 783.99, 1046.50 };
        int[] sureler    = { 150,    150,    150,    400     };

        // 4. Her notayı sırayla üretip ses hattına gönder
        for (int n = 0; n < notalar.length; n++) {
            int toplamOrnek = (int) (sureler[n] * orneklemeHizi / 1000);
            byte[] tampon = new byte[toplamOrnek];

            for (int i = 0; i < toplamOrnek; i++) {
                double aci = 2.0 * Math.PI * i * notalar[n] / orneklemeHizi;
                tampon[i] = (byte) (Math.sin(aci) * 100); // 100: ses yüksekliği (max 127)
            }
            hat.write(tampon, 0, tampon.length);
        }

        // 5. Sesin bitmesini bekle ve hattı kapat
        hat.drain();
        hat.close();
    }
} 