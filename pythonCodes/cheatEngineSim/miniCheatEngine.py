import ctypes
from ctypes import wintypes
import struct
import subprocess
import csv
import io
import os
from collections import defaultdict

# Windows API sabitleri
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_VM_OPERATION = 0x0008
PROCESS_QUERY_INFORMATION = 0x0400
ACCESS_RIGHTS = (
    PROCESS_VM_READ
    | PROCESS_VM_WRITE
    | PROCESS_VM_OPERATION
    | PROCESS_QUERY_INFORMATION
)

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

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE

kernel32.VirtualQueryEx.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    ctypes.POINTER(MEMORY_BASIC_INFORMATION),
    ctypes.c_size_t,
]
kernel32.VirtualQueryEx.restype = ctypes.c_size_t

kernel32.ReadProcessMemory.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
kernel32.ReadProcessMemory.restype = wintypes.BOOL

kernel32.WriteProcessMemory.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
kernel32.WriteProcessMemory.restype = wintypes.BOOL


def get_all_processes():
    """Çalışan tüm (isim, pid) çiftlerini döndürür."""
    output = subprocess.check_output(
        "tasklist /FO CSV /NH",
        shell=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).decode("cp1254", errors="ignore")
    processes = []
    my_pid = os.getpid()
    for row in csv.reader(io.StringIO(output)):
        if len(row) >= 2:
            name, pid = row[0], int(row[1])
            if pid not in (0, 4, my_pid):  # Sistem ve kendi sürecimizi atla
                processes.append((name, pid))
    return processes


def scan_process(handle, target_bytes):
    """Tek bir sürecin yazılabilir RAM alanını tarar."""
    found = []
    address = 0
    mbi = MEMORY_BASIC_INFORMATION()
    bytes_read = ctypes.c_size_t()
    max_address = 0x7FFFFFFFFFFF

    while address < max_address:
        if (
            kernel32.VirtualQueryEx(
                handle, ctypes.c_void_p(address), ctypes.byref(mbi), ctypes.sizeof(mbi)
            )
            == 0
        ):
            break

        base_addr = mbi.BaseAddress or 0

        if mbi.State == MEM_COMMIT and mbi.Protect == PAGE_READWRITE:
            buffer = ctypes.create_string_buffer(mbi.RegionSize)
            if kernel32.ReadProcessMemory(
                handle,
                ctypes.c_void_p(base_addr),
                buffer,
                mbi.RegionSize,
                ctypes.byref(bytes_read),
            ):
                data = buffer.raw[: bytes_read.value]
                offset = 0
                while True:
                    idx = data.find(target_bytes, offset)
                    if idx == -1:
                        break
                    found.append(base_addr + idx)
                    offset = idx + 4

        address = base_addr + mbi.RegionSize

    return found

#! TARAYICI
def first_scan_all(target_val):
    """Erişilebilen tüm süreçlerde ilk taramayı yapar."""
    target_bytes = struct.pack("<i", target_val)
    results = []  # (pid, proc_name, address) listesi
    processes = get_all_processes()

    for name, pid in processes:
        handle = kernel32.OpenProcess(ACCESS_RIGHTS, False, pid)
        if not handle:
            continue
        try:
            addrs = scan_process(handle, target_bytes)
            for addr in addrs:
                results.append((pid, name, addr))
        finally:
            kernel32.CloseHandle(handle)

    return results

#! TARAMA
def next_scan_all(results, new_val):
    """Sadece önceki taramada eşleşen (pid, adres) çiftlerini tekrar kontrol eder."""
    target_bytes = struct.pack("<i", new_val)
    grouped = defaultdict(list)
    for pid, name, addr in results:
        grouped[(pid, name)].append(addr)

    remaining = []
    buffer = ctypes.create_string_buffer(4)
    bytes_read = ctypes.c_size_t()

    for (pid, name), addrs in grouped.items():
        handle = kernel32.OpenProcess(ACCESS_RIGHTS, False, pid)
        if not handle:
            continue
        try:
            for addr in addrs:
                if kernel32.ReadProcessMemory(
                    handle, ctypes.c_void_p(addr), buffer, 4, ctypes.byref(bytes_read)
                ):
                    if buffer.raw == target_bytes:
                        remaining.append((pid, name, addr))
        finally:
            kernel32.CloseHandle(handle)

    return remaining

#! YAZMA
def write_value(pid, addr, new_val):
    handle = kernel32.OpenProcess(ACCESS_RIGHTS, False, pid)
    if not handle:
        return False
    try:
        data = struct.pack("<i", new_val)
        bytes_written = ctypes.c_size_t()
        return bool(
            kernel32.WriteProcessMemory(
                handle, ctypes.c_void_p(addr), data, 4, ctypes.byref(bytes_written)
            )
        )
    finally:
        kernel32.CloseHandle(handle)

#! MAIN
if __name__ == "__main__":
    val = int(input("İlk aranacak değer (örn: 30): "))
    print("Tüm çalışan programların belleği taranıyor (10-30 saniye sürebilir)...")
    results = first_scan_all(val)
    print(f"Toplam bulunan adres sayısı: {len(results)}")

    while len(results) > 1:
        if len(results) < 10:
            for i, (pid, name, addr) in enumerate(results):
                print(f"  [{i}] {name} (PID: {pid}) -> {hex(addr)}")
            giris = input("\nYeni değeri girin (adres seçip yazmak için 's'): ")
            if giris.lower() == "s":
                break
        else:
            giris = input("\nDeğeri değiştirin ve yeni değeri girin: ")

        results = next_scan_all(results, int(giris))
        print(f"Kalan adres sayısı: {len(results)}")

    if not results:
        print("Hiç adres kalmadı.")
    else:
        while True:
            print("\n--- Mevcut Adresler ---")
            for i, (pid, name, addr) in enumerate(results):
                print(f"  [{i}] {name} (PID: {pid}) -> {hex(addr)}")

            secim = input("Yazmak istediğiniz index (çıkış için 'q'): ")
            if secim.lower() == "q":
                break

            idx = int(secim)
            if not (0 <= idx < len(results)):
                print("Geçersiz index!")
                continue

            pid, name, target_addr = results[idx]
            new_val = int(input(f"[{idx}] {hex(target_addr)} adresine yazılacak yeni değer: "))

            if write_value(pid, target_addr, new_val):
                print(f"{hex(target_addr)} adresine {new_val} yazıldı!")
            else:
                print("Yazma başarısız oldu.")
