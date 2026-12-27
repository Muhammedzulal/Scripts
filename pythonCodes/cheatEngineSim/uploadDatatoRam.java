import java.util.Scanner;

public class uploadDatatoRam {
    // volatile: Ram'e yazdırma garantisi
    static volatile int value = 30;

    public static void main(String[] args) {
        long pid = ProcessHandle.current().pid();
        System.out.println("Hedef Program PID: " + pid);
        
        try(Scanner scanner = new Scanner(System.in)) {
            System.out.println("Guncel Deger: " + value);
        
        while (value>0) {
            System.out.print("0 ile azalt - 1 ile yazdir: ");
            int inVal = scanner.nextInt();

            if (inVal == 0){
                value--;
                System.out.println("Guncel Deger: " + value);
            }else if (inVal == 1) 
                System.out.println("Guncel Deger: " + value);
        }
    }catch (Exception e) {
        System.out.println("Hata: " + e.getMessage());
    }
    }
}
