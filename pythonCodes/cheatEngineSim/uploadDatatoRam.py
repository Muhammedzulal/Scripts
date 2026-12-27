import ctypes
import os

# RAM'de sabit bir adreste duran gerçek 4 baytlık C tam sayısı
value = ctypes.c_int(30)

print(f"Hedef Program PID: {os.getpid()}")
print(f"Bilgi amaçlı gerçek adres: {hex(ctypes.addressof(value))}\n")

while True:
    in_val = input("0 ile azalt - 1 ile yazdır: ")
    if in_val == "0":
        value.value -= 1
    elif in_val == "1":
        print(f"Güncel Değer: {value.value}")
