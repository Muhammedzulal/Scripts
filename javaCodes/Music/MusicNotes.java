import java.util.HashMap;
import java.util.Map;

public class MusicNotes {

    private static final Map<String, Double> NOTE_FREQUENCIES = new HashMap<>();

    static {
        // Tüm oktavlar (0-8) için diyez (#) ve bemol (b) dahil nota frekanslarını hesapla (A4 = 440 Hz)
        String[] sharpNames = { "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B" };
        String[] flatNames  = { "C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B" };

        for (int octave = 0; octave <= 8; octave++) {
            for (int semitone = 0; semitone < 12; semitone++) {
                int midiNote = (octave + 1) * 12 + semitone;
                double freq = 440.0 * Math.pow(2.0, (midiNote - 69) / 12.0);
                NOTE_FREQUENCIES.put(sharpNames[semitone] + octave, freq);
                NOTE_FREQUENCIES.put(flatNames[semitone] + octave, freq);
            }
        }

        // Sessizlik (Es) için kısayollar
        NOTE_FREQUENCIES.put("ES", 0.0);
        NOTE_FREQUENCIES.put("R", 0.0);
        NOTE_FREQUENCIES.put("REST", 0.0);
        NOTE_FREQUENCIES.put("-", 0.0);
        NOTE_FREQUENCIES.put("", 0.0);
    }

    /**
     * Nota adına karşılık gelen frekansı (Hz) döndürür.
     * Diyez için "#", bemol için "b", sessizlik için "ES" veya "R" kullanılabilir.
     */
    public static double getFrequency(String noteName) {
        if (noteName == null || noteName.isBlank()) {
            return 0.0;
        }
        String trimmed = noteName.trim();
        String upper = trimmed.toUpperCase();
        if (NOTE_FREQUENCIES.containsKey(upper)) {
            return NOTE_FREQUENCIES.get(upper);
        }

        // Küçük/büyük harf duyarsız nota normalizasyonu (örn: "e5" -> "E5", "f#4" -> "F#4", "bb4" -> "Bb4")
        String normalized = Character.toUpperCase(trimmed.charAt(0)) + trimmed.substring(1).toLowerCase();
        Double freq = NOTE_FREQUENCIES.get(normalized);
        if (freq == null) {
            throw new IllegalArgumentException("Geçersiz nota adı: " + noteName);
        }
        return freq;
    }

    // Tetris (Korobeiniki) Teması
    public static final Object[][] TETRIS = {
            { "E5", 400 },
            { "B4", 200 },
            { "C5", 200 },
            { "D5", 400 },
            { "C5", 200 },
            { "B4", 200 },

            { "A4", 400 },
            { "A4", 200 },
            { "C5", 200 },
            { "E5", 400 },
            { "D5", 200 },
            { "C5", 200 },

            { "B4", 600 }, // uzun nota
            { "C5", 200 },
            { "D5", 400 },
            { "E5", 400 },

            { "C5", 400 },
            { "A4", 400 },
            { "A4", 400 },
            { "ES", 200 }
    };

    // Zelda Original Soundtrack - Saria's Song (The Lost Woods)
    public static final Object[][] SARIAS_SONG = {
            // Bölüm 1
            { "F4", 200 }, { "A4", 200 }, { "B4", 400 },
            { "F4", 200 }, { "A4", 200 }, { "B4", 400 },
            { "F4", 200 }, { "A4", 200 }, { "B4", 200 }, { "E5", 200 },
            { "D5", 400 }, { "B4", 200 }, { "C5", 200 },
            { "B4", 200 }, { "G4", 200 }, { "E4", 1000 }, { "D4", 200 },
            { "E4", 200 }, { "G4", 200 }, { "E4", 1000 }, { "ES", 200 },

            // Bölüm 2
            { "F4", 200 }, { "A4", 200 }, { "B4", 400 },
            { "F4", 200 }, { "A4", 200 }, { "B4", 400 },
            { "F4", 200 }, { "A4", 200 }, { "B4", 200 }, { "E5", 200 },
            { "D5", 400 }, { "B4", 200 }, { "C5", 200 },
            { "E5", 200 }, { "B4", 200 }, { "G4", 1000 }, { "B4", 200 },
            { "G4", 200 }, { "D4", 200 }, { "E4", 1000 }, { "ES", 200 },

            // Bölüm 3 (Ara Geçiş)
            { "D4", 200 }, { "E4", 200 }, { "F4", 400 },
            { "G4", 200 }, { "A4", 200 }, { "B4", 400 },
            { "C5", 200 }, { "B4", 200 }, { "E4", 1200 },

            { "D4", 200 }, { "E4", 200 }, { "F4", 400 },
            { "G4", 200 }, { "A4", 200 }, { "B4", 400 },
            { "C5", 200 }, { "D5", 200 }, { "E5", 1200 },

            { "D4", 200 }, { "E4", 200 }, { "F4", 400 },
            { "G4", 200 }, { "A4", 200 }, { "B4", 400 },
            { "C5", 200 }, { "B4", 200 }, { "E4", 1200 },

            // Yükselen Kapanış
            { "D4", 200 }, { "C4", 200 }, { "F4", 200 }, { "E4", 200 },
            { "G4", 200 }, { "F4", 200 }, { "A4", 200 }, { "G4", 200 },
            { "B4", 200 }, { "A4", 200 }, { "C5", 200 }, { "B4", 200 },
            { "D5", 200 }, { "C5", 200 }, { "E5", 400 }, { "ES", 200 }
    };

    // The Legend of Zelda - Main Theme
    public static final Object[][] ZELDA_MAIN_THEME = {
            { "Bb4", 400 },
            { "F4", 600 },
            { "Bb4", 170 },
            { "ES", 30 }, // aynı notayı ayırmak için
            { "Bb4", 100 },
            { "C5", 100 },
            { "D5", 100 },
            { "Eb5", 100 },

            { "F5", 750 }, // uzun nota
            { "ES", 50 },
            { "F5", 267 }, // üçleme
            { "Gb5", 267 }, // üçleme
            { "Ab5", 267 }, // üçleme

            { "Bb5", 750 }, // uzun nota
            { "ES", 50 },
            { "Bb5", 267 }, // üçleme
            { "Ab5", 267 }, // üçleme
            { "Gb5", 267 }, // üçleme

            { "Ab5", 200 },
            { "Gb5", 200 },
            { "F5", 1000 }, // uzun nota
            { "ES", 200 }
    };

    // The Legend of Zelda - Song of Storms
    public static final Object[][] SONG_OF_STORMS = {
            { "D4", 180 },
            { "F4", 180 },
            { "D5", 720 }, // uzun nota

            { "D4", 180 },
            { "F4", 180 },
            { "D5", 720 }, // uzun nota

            { "E5", 540 },
            { "F5", 180 },
            { "E5", 180 },
            { "F5", 180 },

            { "E5", 180 },
            { "C5", 180 },
            { "A4", 660 },
            { "ES", 60 },

            { "A4", 360 },
            { "D4", 360 },
            { "F4", 180 },
            { "G4", 180 },

            { "A4", 900 }, // uzun nota
            { "ES", 180 },

            { "A4", 360 },
            { "D4", 360 },
            { "F4", 180 },
            { "G4", 180 },

            { "E4", 900 }, // uzun nota
            { "ES", 180 }
    };
    public static final Object[][] ARKADASIM_ESSEK = {
            { "D4", 400 },
            { "D4", 400 },
            { "A4", 400 },
            { "A4", 400 },
            { "Bb4", 400 },
            { "Bb4", 400 },
            { "A4", 700 },
            { "G4", 400 },
            { "G4", 400 },
            { "Bb4", 400 },
            { "Bb4", 400 },
            { "A4", 700 },
            { "ES", 200 },
            //---
            { "G4", 400 },
            { "G4", 400 },
            { "Bb4", 400 },
            { "Bb4", 400 },
            { "A4", 400 },
            { "G4", 400 },
            { "F4", 700 },
            //----
            { "E4", 400 },
            { "E4", 400 },
            { "F4", 400 },
            { "E4", 400 },
            { "D4", 800 },
                            };
}
