import java.util.Random;
import java.util.Scanner;

public class xoxGame{
    static Scanner scn = new Scanner(System.in);
    static Random rnd=new Random();
    static String [][] mat={
        { "_", "_", "_",  },
        { "_", "_", "_",  },
        { "_", "_", "_",  }};
    
    public static void main(String[] args) {
        while(true){
            writeMat();
            makeaMove();
        }
    }
    
   
    public static void writeMat(){
        for (int i = 0; i < mat.length; i++) {
            for (int j = 0; j < mat[0].length; j++) {
            System.out.print(mat[i][j]);
            }
            System.out.println();
        }
        
    }
    public static void makeaMove(){
       try {
           System.out.print("\nX:");
           int x = scn.nextInt();
           System.out.print("Y:");
           int y = scn.nextInt();
           System.out.println();
            //clearWithANSICodes();
           mat[x][y] = "X";
           if(winControl()){
            writeMat();
            System.out.println("WINNER X!");
            System.exit(0);
            }
           writeMat();
           makePCmove();
           if (winControl()){
            writeMat();
            System.out.println("WINNER O!");
            System.exit(0);
           }
           
       } catch (Exception e) {
        System.out.println(e);
       }
    }
    public static void makePCmove(){
        System.out.println("\nDüşünüyorum..");
        long beklemeSuresi = rnd.nextLong(1000);
        try {
            Thread.sleep(beklemeSuresi);
        } catch (Exception e) {
            System.out.println(e);
        }
        
       
        int rndX=rnd.nextInt(2);
        int rndY=rnd.nextInt(2);
        while(!mat[rndX][rndY].equals("_")){
            rndX = rnd.nextInt(3);
            rndY = rnd.nextInt(3);
            //System.out.println(rndX+","+rndY+"->"+mat[rndX][rndY]);
        }
        mat[rndX][rndY] = "O";
        //System.out.println(beklemeSuresi + " ms Bekledim ve oynadım("+rndX+","+rndY+")");
    }
    public static boolean winControl(){
        //!Yatay
        if(mat[0][0].equals(mat[0][1]) && mat[0][1].equals(mat[0][2])&&!mat[0][0].equals("_")) 
            return true;
        if (mat[1][0].equals(mat[1][1]) && mat[1][0].equals(mat[1][2]) && !mat[1][0].equals("_"))
            return true;
        if (mat[2][0].equals(mat[2][1]) && mat[2][0].equals(mat[2][2]) && !mat[2][0].equals("_"))
            return true;

        //!Dikey
        if (mat[0][0].equals(mat[1][0]) && mat[1][0].equals(mat[2][0]) && !mat[0][0].equals("_"))
            return true;
        if (mat[0][1].equals(mat[1][1]) && mat[1][1].equals(mat[2][1]) && !mat[0][1].equals("_"))
            return true;
        if (mat[0][2].equals(mat[1][2]) && mat[1][2].equals(mat[2][2]) && !mat[0][2].equals("_"))
            return true;
        return false;
        //!Çarpraz
    }
    public static void clearWithANSICodes() {
        System.out.print("\033[H\033[2J");
        System.out.flush();
    }
}
