import ctypes
from ctypes import wintypes
import struct

# Windows API sabitleri
PROCESS_ALL_ACCESS = 0x1F0FFF
MEM_COMMIT = 0x1000
PAGE_READWRITE = 0x04

class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", wintypes.DWORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", wintypes.DWORD),
        ("Protect", wintypes.DWORD),
        ("Type", wintypes.DWORD),
    ]

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# 64-bit adreslerin bozulmaması için argüman tiplerini tanımlıyoruz
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE

kernel32.VirtualQueryEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.POINTER(MEMORY_BASIC_INFORMATION), ctypes.c_size_t]
kernel32.VirtualQueryEx.restype = ctypes.c_size_t

kernel32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
kernel32.ReadProcessMemory.restype = wintypes.BOOL

kernel32.WriteProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
kernel32.WriteProcessMemory.restype = wintypes.BOOL


def first_scan(process_handle, target_val):
    """Tüm yazılabilir RAM bloklarını tarar ve target_val içeren adresleri döndürür."""
    target_bytes = struct.pack("<i", target_val)  # 4 baytlık little-endian int
    found_addresses = []

    address = 0
    mbi = MEMORY_BASIC_INFORMATION()
    bytes_read = ctypes.c_size_t()

    # 64-bit Windows kullanıcı alanı bellek sınırı
    max_address = 0x7FFFFFFFFFFF

    while address < max_address:
        result = kernel32.VirtualQueryEx(process_handle, ctypes.c_void_p(address), ctypes.byref(mbi), ctypes.sizeof(mbi))
        if result == 0:
            break

        # Sadece aktif (MEM_COMMIT) ve okunup yazılabilir (PAGE_READWRITE) bölgeleri tara
        if mbi.State == MEM_COMMIT and mbi.Protect == PAGE_READWRITE:
            buffer = ctypes.create_string_buffer(mbi.RegionSize)
            if kernel32.ReadProcessMemory(process_handle, ctypes.c_void_p(mbi.BaseAddress), buffer, mbi.RegionSize, ctypes.byref(bytes_read)):
                data = buffer.raw[:bytes_read.value]
                offset = 0
                while True:
                    idx = data.find(target_bytes, offset)
                    if idx == -1:
                        break
                    found_addresses.append(mbi.BaseAddress + idx)
                    offset = idx + 4  # 4 baytlık hizalama

        address = mbi.BaseAddress + mbi.RegionSize

    return found_addresses


def next_scan(process_handle, addresses, new_val):
    """Önceki taramada bulunan adresleri tekrar okuyup yeni değere göre eler."""
    target_bytes = struct.pack("<i", new_val)
    remaining = []
    buffer = ctypes.create_string_buffer(4)
    bytes_read = ctypes.c_size_t()

    for addr in addresses:
        if kernel32.ReadProcessMemory(process_handle, ctypes.c_void_p(addr), buffer, 4, ctypes.byref(bytes_read)):
            if buffer.raw == target_bytes:
                remaining.append(addr)

    return remaining


def write_value(process_handle, addr, new_val):
    """Belirtilen RAM adresine yeni 4 baytlık tam sayıyı yazar."""
    data = struct.pack("<i", new_val)
    bytes_written = ctypes.c_size_t()
    return kernel32.WriteProcessMemory(process_handle, ctypes.c_void_p(addr), data, 4, ctypes.byref(bytes_written))


if __name__ == "__main__":
    pid = int(input("Hedef programın PID numarasını girin: "))
    handle = kernel32.OpenProcess(PROCESS_ALL_ACCESS, False, pid)

    if not handle:
        print("Hata: İşleme bağlanılamadı! Terminali Yönetici olarak çalıştırmayı deneyin.")
        exit()

    # 1. İlk Tarama
    val = int(input("İlk aranacak değer (örn: 30): "))
    print("Bellek taranıyor...")
    addresses = first_scan(handle, val)
    print(f"Bulunan adres sayısı: {len(addresses)}")

    # 2. Eleme Döngüsü (Next Scan)
    while len(addresses) > 1:
        val = int(input("\nHedef programda değeri değiştirin ve yeni değeri girin: "))
        addresses = next_scan(handle, addresses, val)
        print(f"Kalan adres sayısı: {len(addresses)}")
        if len(addresses) <= 10:
            for i, addr in enumerate(addresses):
                print(f"  [{i}] {hex(addr)}")

    if not addresses:
        print("Hiç adres kalmadı.")
    else:
        target_addr = addresses[0]
        print(f"\nADRES BULUNDU: {hex(target_addr)}")

        # 3. Manuel Değer Yazma
        while True:
            new_val = input("Bu adrese yazmak istediğiniz yeni değer (çıkış için 'q'): ")
            if new_val.lower() == "q":
                break
            if write_value(handle, target_addr, int(new_val)):
                print(f"{hex(target_addr)} adresine {new_val} yazıldı! Hedef programda 1'e basıp kontrol et.")
            else:
                print("Yazma başarısız oldu.")

    kernel32.CloseHandle(handle)
