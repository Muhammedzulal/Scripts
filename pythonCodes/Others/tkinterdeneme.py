import tkinter as tk
from tkinter import messagebox

def hesapla():
    sayi = int(entry.get())
    sonuc = sayi ** 2
    messagebox.showinfo("Sonuç", f"Karesi: {sonuc}")

root = tk.Tk()
root.title("Hesap Makinesi")
root.geometry("300x150")

tk.Label(root, text="Bir sayı girin:").pack(pady=10)

entry = tk.Entry(root)
entry.pack()

tk.Button(root, text="Hesapla", command=hesapla).pack(pady=10)

root.mainloop()