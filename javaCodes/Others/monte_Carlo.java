package Others;

import java.util.Random;

public class monte_Carlo {
    public static Random rnd = new Random();

    public static void main(String[] args) {
        double avg = 0;
        int totalP = 0;
        int num = 1_000_000;
        for (int i = 0; i < num; i++) {
            int val = totalPoint();
            totalP += val;
        }
        avg = (double) totalP / num;
        System.out.println("Ort:" + avg

        );
    }

    public static int totalPoint() {
        int total = 0;
        // !Home
        for (int i = 0; i < 17; i++) {
            double a = rnd.nextDouble(1);
            if (a < 0.4 && a > 0.1) // Berabere
                total += 1;
            else if (a > 0.4 && a < 1.0) // Kazanma
                total += 3;

        }
        // !Enemy
        for (int i = 0; i < 17; i++) {
            double b = rnd.nextDouble(1);
            if (b < 0.6 && b > 0.2) // Berabere
                total += 1;
            else if (b > 0.6 && b < 1.0) // Kazanma
                total += 3;
        }
        return total;
    }
}