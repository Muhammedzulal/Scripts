import ctypes
import os
import struct
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

# Dosya farklı bir çalışma dizininden başlatılsa bile miniCheatEngine.py'yi bulabilsin
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

import miniCheatEngine as mce

MAX_DISPLAY_ROWS = 500
INT32_MIN = -2147483648
INT32_MAX = 2147483647


def read_int32(pid, addr):
    """Belirtilen süreç ve adresten güncel 4 baytlık signed int değerini okur."""
    handle = mce.kernel32.OpenProcess(mce.ACCESS_RIGHTS, False, pid)
    if not handle:
        return None
    try:
        buf = ctypes.create_string_buffer(4)
        bytes_read = ctypes.c_size_t()
        ok = mce.kernel32.ReadProcessMemory(
            handle, ctypes.c_void_p(addr), buf, 4, ctypes.byref(bytes_read)
        )
        if ok and bytes_read.value == 4:
            return struct.unpack("<i", buf.raw)[0]
        return None
    finally:
        mce.kernel32.CloseHandle(handle)


def scan_single_process(pid, proc_name, target_val):
    """Tek bir süreçte ilk taramayı miniCheatEngine.scan_process ile yapar."""
    target_bytes = struct.pack("<i", target_val)
    handle = mce.kernel32.OpenProcess(mce.ACCESS_RIGHTS, False, pid)
    if not handle:
        return []
    try:
        addrs = mce.scan_process(handle, target_bytes)
        return [(pid, proc_name, addr) for addr in addrs]
    finally:
        mce.kernel32.CloseHandle(handle)


class MiniCheatEngineGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Mini Cheat Engine - Arayüz")
        self.root.geometry("820x600")
        self.root.minsize(720, 520)

        # Durum değişkenleri
        self.results = []  # [(pid, proc_name, addr), ...]
        self.displayed_results = []  # Tabloda gösterilen dilim
        self.selected_item = None  # (pid, proc_name, addr)
        self.is_scanning = False
        self.process_map = {}  # label -> (name, pid)
        self.all_process_options = ["Tüm Süreçler"]

        self._setup_style()
        self._build_ui()
        self._refresh_processes()

    def _setup_style(self):
        style = ttk.Style(self.root)
        available = style.theme_names()
        if "clam" in available:
            style.theme_use("clam")

        bg = "#0a0d0a"
        surface = "#111711"
        input_bg = "#141c14"
        fg = "#f2f7f2"          # Okunaklı beyaz
        accent = "#20C20E"      # Canlı yeşil
        accent_hover = "#20C20E"  # Hover için aynı canlı yeşil
        accent_dark = "#123524"
        muted = "#8ca894"
        border = "#1e3a28"

        self.root.configure(bg=bg)

        # Combobox açılır liste (Listbox) renkleri
        self.root.option_add("*TCombobox*Listbox.background", surface)
        self.root.option_add("*TCombobox*Listbox.foreground", fg)
        self.root.option_add("*TCombobox*Listbox.selectBackground", accent)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#050805")
        self.root.option_add("*TCombobox*Listbox.font", ("Segoe UI", 10))

        style.configure(".", background=bg, foreground=fg, font=("Segoe UI", 10))
        style.configure("TFrame", background=bg)
        style.configure("Card.TFrame", background=surface)
        style.configure(
            "TLabelframe",
            background=bg,
            foreground=accent,
            bordercolor=border,
            lightcolor=border,
            darkcolor=border,
            font=("Segoe UI", 10, "bold"),
        )
        style.configure("TLabelframe.Label", background=bg, foreground=accent)
        style.configure("TLabel", background=bg, foreground=fg)
        style.configure("Muted.TLabel", background=bg, foreground=muted, font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=bg, foreground=accent, font=("Segoe UI", 14, "bold"))

        style.configure(
            "TButton",
            background=surface,
            foreground=fg,
            bordercolor=border,
            padding=(10, 6),
            borderwidth=1,
        )
        style.map(
            "TButton",
            background=[("active", accent_dark), ("disabled", "#0e120e")],
            foreground=[("active", "#ffffff"), ("disabled", "#4a5c50")],
        )

        style.configure(
            "Accent.TButton",
            background=accent,
            foreground="#050a05",
            font=("Segoe UI", 10, "bold"),
            padding=(12, 6),
            borderwidth=0,
        )
        style.map(
            "Accent.TButton",
            background=[("active", accent_hover), ("disabled", "#15261b")],
            foreground=[("disabled", "#4a5c50")],
        )

        style.configure(
            "TEntry",
            fieldbackground=input_bg,
            foreground="#ffffff",
            insertcolor=accent,
            bordercolor=border,
            padding=5,
        )
        style.configure(
            "TCombobox",
            fieldbackground=input_bg,
            background=surface,
            foreground="#ffffff",
            insertcolor=accent,
            arrowcolor=accent,
            bordercolor=border,
            padding=4,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", input_bg), ("disabled", "#0e120e")],
            foreground=[("readonly", "#ffffff"), ("disabled", "#4a5c50")],
            background=[("active", accent_dark)],
        )

        style.configure(
            "Treeview",
            background="#070a07",
            fieldbackground="#070a07",
            foreground=fg,
            rowheight=26,
            borderwidth=1,
            bordercolor=border,
        )
        style.configure(
            "Treeview.Heading",
            background=surface,
            foreground=accent,
            bordercolor=border,
            font=("Segoe UI", 10, "bold"),
            padding=6,
        )
        style.map(
            "Treeview",
            background=[("selected", accent_dark)],
            foreground=[("selected", "#ffffff")],
        )
        style.configure(
            "Horizontal.TProgressbar",
            troughcolor="#070a07",
            background=accent,
            bordercolor=border,
            thickness=8,
        )
        style.configure(
            "Vertical.TScrollbar",
            background=surface,
            troughcolor="#070a07",
            arrowcolor=accent,
            bordercolor=border,
        )

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=14)
        main.pack(fill=tk.BOTH, expand=True)

        # Başlık
        header = ttk.Frame(main)
        header.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(header, text="Mini Engine", style="Title.TLabel").pack(side=tk.LEFT)
        ttk.Label(
            header,
            text="4-Byte (int32) Bellek Tarayıcı & Düzenleyici",
            style="Muted.TLabel",
        ).pack(side=tk.LEFT, padx=(10, 0), pady=(4, 0))

        # Tarama Paneli
        scan_frame = ttk.LabelFrame(main, text=" Bellek Taraması ", padding=10)
        scan_frame.pack(fill=tk.X, pady=(0, 10))

        # Satır 1: Süreç seçimi (elle yazarak filtrelenebilir)
        row1 = ttk.Frame(scan_frame)
        row1.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(row1, text="Hedef Süreç:").pack(side=tk.LEFT)
        self.process_var = tk.StringVar(value="Tüm Süreçler")
        self.process_combo = ttk.Combobox(
            row1, textvariable=self.process_var, state="normal", width=44
        )
        self.process_combo.pack(side=tk.LEFT, padx=(8, 6), fill=tk.X, expand=True)
        self.process_combo.bind("<KeyRelease>", self._filter_processes)
        self.process_combo.bind("<FocusIn>", self._on_process_focus_in)

        self.all_proc_btn = ttk.Button(
            row1, text="Tümü", command=self._select_all_processes
        )
        self.all_proc_btn.pack(side=tk.LEFT, padx=(0, 6))

        self.refresh_proc_btn = ttk.Button(
            row1, text="Süreçleri Yenile", command=self._refresh_processes
        )
        self.refresh_proc_btn.pack(side=tk.LEFT)

        # Satır 2: Değer girişi ve tarama butonları
        row2 = ttk.Frame(scan_frame)
        row2.pack(fill=tk.X)

        ttk.Label(row2, text="Aranacak Değer:").pack(side=tk.LEFT)
        self.scan_val_var = tk.StringVar()
        self.scan_val_entry = ttk.Entry(row2, textvariable=self.scan_val_var, width=18)
        self.scan_val_entry.pack(side=tk.LEFT, padx=(8, 10))
        self.scan_val_entry.bind("<Return>", self._on_scan_enter)

        self.first_scan_btn = ttk.Button(
            row2,
            text="İlk Tarama",
            style="Accent.TButton",
            command=self._start_first_scan,
        )
        self.first_scan_btn.pack(side=tk.LEFT, padx=(0, 6))

        self.next_scan_btn = ttk.Button(
            row2,
            text="Sonraki Tarama",
            command=self._start_next_scan,
            state=tk.DISABLED,
        )
        self.next_scan_btn.pack(side=tk.LEFT, padx=(0, 6))

        self.reset_btn = ttk.Button(
            row2, text="Sıfırla", command=self._reset_scan, state=tk.DISABLED
        )
        self.reset_btn.pack(side=tk.LEFT)

        # Sonuçlar Paneli
        results_frame = ttk.LabelFrame(main, text=" Bulunan Adresler ", padding=10)
        results_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        info_bar = ttk.Frame(results_frame)
        info_bar.pack(fill=tk.X, pady=(0, 6))

        self.count_label = ttk.Label(info_bar, text="Bulunan adres: 0", style="Muted.TLabel")
        self.count_label.pack(side=tk.LEFT)

        self.refresh_vals_btn = ttk.Button(
            info_bar,
            text="Güncel Değerleri Oku",
            command=self._refresh_displayed_values,
            state=tk.DISABLED,
        )
        self.refresh_vals_btn.pack(side=tk.RIGHT)

        table_container = ttk.Frame(results_frame)
        table_container.pack(fill=tk.BOTH, expand=True)

        columns = ("idx", "process", "pid", "address", "value")
        self.tree = ttk.Treeview(
            table_container, columns=columns, show="headings", selectmode="browse"
        )
        self.tree.heading("idx", text="#")
        self.tree.heading("process", text="Süreç Adı")
        self.tree.heading("pid", text="PID")
        self.tree.heading("address", text="Adres (Hex)")
        self.tree.heading("value", text="Değer")

        self.tree.column("idx", width=55, anchor=tk.CENTER, stretch=False)
        self.tree.column("process", width=230, anchor=tk.W)
        self.tree.column("pid", width=90, anchor=tk.CENTER, stretch=False)
        self.tree.column("address", width=180, anchor=tk.CENTER)
        self.tree.column("value", width=120, anchor=tk.CENTER)

        vsb = ttk.Scrollbar(table_container, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)

        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        self.tree.bind("<<TreeviewSelect>>", self._on_row_select)
        self.tree.bind("<Double-1>", self._on_row_double_click)

        # Yazma Paneli
        write_frame = ttk.LabelFrame(main, text=" Bellek Değerini Değiştir ", padding=10)
        write_frame.pack(fill=tk.X, pady=(0, 10))

        self.selected_label = ttk.Label(
            write_frame,
            text="Seçili Adres: Henüz bir adres seçilmedi (tablodan seçin)",
            style="Muted.TLabel",
        )
        self.selected_label.pack(anchor=tk.W, pady=(0, 8))

        write_row = ttk.Frame(write_frame)
        write_row.pack(fill=tk.X)

        ttk.Label(write_row, text="Yeni Değer:").pack(side=tk.LEFT)
        self.new_val_var = tk.StringVar()
        self.new_val_entry = ttk.Entry(write_row, textvariable=self.new_val_var, width=18)
        self.new_val_entry.pack(side=tk.LEFT, padx=(8, 10))
        self.new_val_entry.bind("<Return>", lambda _e: self._write_selected_value())

        self.write_btn = ttk.Button(
            write_row,
            text="Değeri Yaz",
            style="Accent.TButton",
            command=self._write_selected_value,
            state=tk.DISABLED,
        )
        self.write_btn.pack(side=tk.LEFT)

        # Alt Durum Çubuğu ve İlerleme Çubuğu
        status_frame = ttk.Frame(main)
        status_frame.pack(fill=tk.X)

        self.status_var = tk.StringVar(value="Hazır. Aramak istediğiniz değeri girip İlk Tarama'ya basın.")
        ttk.Label(status_frame, textvariable=self.status_var, style="Muted.TLabel").pack(
            side=tk.LEFT, fill=tk.X, expand=True
        )

        self.progress = ttk.Progressbar(status_frame, mode="indeterminate", length=160)
        self.progress.pack(side=tk.RIGHT)

        self.scan_val_entry.focus_set()

    def _parse_int32(self, text: str):
        text = text.strip()
        if not text:
            raise ValueError("Lütfen bir tam sayı girin.")
        val = int(text)
        if not (INT32_MIN <= val <= INT32_MAX):
            raise ValueError(f"Değer {INT32_MIN} ile {INT32_MAX} arasında olmalıdır.")
        return val

    def _refresh_processes(self):
        try:
            procs = mce.get_all_processes()
            procs.sort(key=lambda item: (item[0].lower(), item[1]))
            self.process_map.clear()
            options = ["Tüm Süreçler"]
            for name, pid in procs:
                label = f"{name} (PID: {pid})"
                self.process_map[label] = (name, pid)
                options.append(label)

            self.all_process_options = options
            current = self.process_var.get()
            self.process_combo["values"] = options
            if current in options:
                self.process_var.set(current)
            else:
                self.process_var.set("Tüm Süreçler")
            self.status_var.set(f"{len(procs)} süreç listelendi. Süreç kutusuna yazarak filtreleyebilirsiniz.")
        except Exception as exc:
            messagebox.showerror("Hata", f"Süreçler alınamadı:\n{exc}")

    def _on_process_focus_in(self, _event=None):
        if self.process_var.get() == "Tüm Süreçler":
            self.process_combo.selection_range(0, tk.END)

    def _select_all_processes(self):
        self.process_var.set("Tüm Süreçler")
        self.process_combo["values"] = self.all_process_options

    def _filter_processes(self, event=None):
        if event and event.keysym in ("Up", "Down", "Left", "Right", "Return", "Escape", "Tab"):
            return
        query = self.process_var.get().strip().lower()
        if not query or query == "tüm süreçler":
            filtered = self.all_process_options
        else:
            filtered = [
                opt for opt in self.all_process_options
                if query in opt.lower()
            ]
        self.process_combo["values"] = filtered
        if filtered:
            self.status_var.set(f"Filtre: '{query}' için {len(filtered)} süreç eşleşti.")
        else:
            self.status_var.set(f"Filtre: '{query}' ile eşleşen süreç bulunamadı.")

    def _resolve_selected_process(self):
        """
        Süreç kutusundaki metni çözümler:
        - Boş veya 'Tüm Süreçler' -> None (tüm süreçler taranır)
        - Tam eşleşme veya tek filtrelenmiş eşleşme -> (proc_name, pid, label)
        - Belirsiz/bulunamayan giriş -> ValueError fırlatır
        """
        text = self.process_var.get().strip()
        if not text or text.lower() == "tüm süreçler":
            return None

        if text in self.process_map:
            name, pid = self.process_map[text]
            return (name, pid, text)

        query = text.lower()
        matches = [
            (label, self.process_map[label])
            for label in self.all_process_options
            if label != "Tüm Süreçler" and query in label.lower()
        ]
        if len(matches) == 1:
            label, (name, pid) = matches[0]
            self.process_var.set(label)
            return (name, pid, label)
        if len(matches) > 1:
            raise ValueError(
                f"'{text}' ile {len(matches)} süreç eşleşiyor.\n"
                "Lütfen açılır listeden tam bir süreç seçin veya PID yazın."
            )
        raise ValueError(f"'{text}' ile eşleşen bir süreç bulunamadı.")

    def _set_busy(self, busy: bool, status_text: str = ""):
        self.is_scanning = busy
        if status_text:
            self.status_var.set(status_text)

        if busy:
            self.progress.start(10)
            self.first_scan_btn.config(state=tk.DISABLED)
            self.next_scan_btn.config(state=tk.DISABLED)
            self.reset_btn.config(state=tk.DISABLED)
            self.refresh_proc_btn.config(state=tk.DISABLED)
            self.all_proc_btn.config(state=tk.DISABLED)
            self.refresh_vals_btn.config(state=tk.DISABLED)
            self.process_combo.config(state=tk.DISABLED)
            self.write_btn.config(state=tk.DISABLED)
        else:
            self.progress.stop()
            self.first_scan_btn.config(state=tk.NORMAL)
            self.refresh_proc_btn.config(state=tk.NORMAL)
            self.all_proc_btn.config(state=tk.NORMAL)
            self.process_combo.config(state="normal")
            has_results = len(self.results) > 0
            self.next_scan_btn.config(state=tk.NORMAL if has_results else tk.DISABLED)
            self.reset_btn.config(state=tk.NORMAL if has_results else tk.DISABLED)
            self.refresh_vals_btn.config(state=tk.NORMAL if has_results else tk.DISABLED)
            self.write_btn.config(state=tk.NORMAL if self.selected_item else tk.DISABLED)

    def _on_scan_enter(self, _event=None):
        if self.is_scanning:
            return
        if self.results:
            self._start_next_scan()
        else:
            self._start_first_scan()

    def _start_first_scan(self):
        if self.is_scanning:
            return
        try:
            target_val = self._parse_int32(self.scan_val_var.get())
        except ValueError as exc:
            messagebox.showwarning("Geçersiz Değer", str(exc))
            return

        try:
            resolved_proc = self._resolve_selected_process()
        except ValueError as exc:
            messagebox.showwarning("Geçersiz Süreç", str(exc))
            return

        if resolved_proc is None:
            status = "Tüm çalışan süreçler taranıyor (10-30 saniye sürebilir)..."
        else:
            status = f"{resolved_proc[2]} taranıyor..."

        self.selected_item = None
        self.selected_label.config(text="Seçili Adres: Henüz bir adres seçilmedi (tablodan seçin)")
        self._set_busy(True, status)

        def worker():
            try:
                if resolved_proc is None:
                    found = mce.first_scan_all(target_val)
                else:
                    proc_name, pid, _label = resolved_proc
                    found = scan_single_process(pid, proc_name, target_val)
                self.root.after(0, lambda: self._on_scan_complete(found, target_val, is_first=True))
            except Exception as exc:
                self.root.after(0, lambda: self._on_scan_error(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _start_next_scan(self):
        if self.is_scanning or not self.results:
            return
        try:
            new_val = self._parse_int32(self.scan_val_var.get())
        except ValueError as exc:
            messagebox.showwarning("Geçersiz Değer", str(exc))
            return

        previous_results = list(self.results)
        self.selected_item = None
        self.selected_label.config(text="Seçili Adres: Henüz bir adres seçilmedi (tablodan seçin)")
        self._set_busy(True, f"{len(previous_results)} adres tekrar kontrol ediliyor...")

        def worker():
            try:
                remaining = mce.next_scan_all(previous_results, new_val)
                self.root.after(0, lambda: self._on_scan_complete(remaining, new_val, is_first=False))
            except Exception as exc:
                self.root.after(0, lambda: self._on_scan_error(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_scan_complete(self, found, scanned_val, is_first: bool):
        self.results = found
        self._populate_table(default_val=scanned_val)

        total = len(self.results)
        if total == 0:
            msg = "Hiç eşleşen adres bulunamadı."
        elif total > MAX_DISPLAY_ROWS:
            msg = f"Tarama tamamlandı: {total:,} adres bulundu (ilk {MAX_DISPLAY_ROWS} tanesi gösteriliyor)."
        else:
            msg = f"Tarama tamamlandı: {total:,} adres bulundu."

        self._set_busy(False, msg)

        # Tek sonuç kaldıysa otomatik seç
        if total == 1:
            children = self.tree.get_children()
            if children:
                self.tree.selection_set(children[0])
                self.tree.focus(children[0])
                self._on_row_select()

    def _on_scan_error(self, exc: Exception):
        self._set_busy(False, "Tarama sırasında hata oluştu.")
        messagebox.showerror("Tarama Hatası", str(exc))

    def _populate_table(self, default_val=None):
        self.tree.delete(*self.tree.get_children())
        self.displayed_results = self.results[:MAX_DISPLAY_ROWS]

        for idx, (pid, name, addr) in enumerate(self.displayed_results):
            val_str = str(default_val) if default_val is not None else "-"
            self.tree.insert(
                "",
                tk.END,
                iid=str(idx),
                values=(idx, name, pid, hex(addr), val_str),
            )

        total = len(self.results)
        if total > MAX_DISPLAY_ROWS:
            self.count_label.config(
                text=f"Bulunan adres: {total:,} (İlk {MAX_DISPLAY_ROWS} gösteriliyor — daraltmak için Sonraki Tarama yapın)"
            )
        else:
            self.count_label.config(text=f"Bulunan adres: {total:,}")

    def _refresh_displayed_values(self):
        if self.is_scanning or not self.displayed_results:
            return
        updated = 0
        for idx, (pid, name, addr) in enumerate(self.displayed_results):
            val = read_int32(pid, addr)
            val_str = str(val) if val is not None else "Okunamadı"
            if val is not None:
                updated += 1
            self.tree.item(str(idx), values=(idx, name, pid, hex(addr), val_str))
        self.status_var.set(f"{updated}/{len(self.displayed_results)} adresin güncel değeri okundu.")

    def _reset_scan(self):
        if self.is_scanning:
            return
        self.results = []
        self.displayed_results = []
        self.selected_item = None
        self.tree.delete(*self.tree.get_children())
        self.count_label.config(text="Bulunan adres: 0")
        self.selected_label.config(text="Seçili Adres: Henüz bir adres seçilmedi (tablodan seçin)")
        self.next_scan_btn.config(state=tk.DISABLED)
        self.reset_btn.config(state=tk.DISABLED)
        self.refresh_vals_btn.config(state=tk.DISABLED)
        self.write_btn.config(state=tk.DISABLED)
        self.status_var.set("Tarama sıfırlandı.")

    def _on_row_select(self, _event=None):
        selection = self.tree.selection()
        if not selection:
            self.selected_item = None
            self.write_btn.config(state=tk.DISABLED)
            return

        idx = int(selection[0])
        pid, name, addr = self.displayed_results[idx]
        self.selected_item = (pid, name, addr)
        self.selected_label.config(
            text=f"Seçili Adres: [{idx}] {name} (PID: {pid}) -> {hex(addr)}"
        )
        if not self.is_scanning:
            self.write_btn.config(state=tk.NORMAL)

    def _on_row_double_click(self, _event=None):
        if self.selected_item:
            self.new_val_entry.focus_set()
            self.new_val_entry.select_range(0, tk.END)

    def _write_selected_value(self):
        if self.is_scanning or not self.selected_item:
            return
        try:
            new_val = self._parse_int32(self.new_val_var.get())
        except ValueError as exc:
            messagebox.showwarning("Geçersiz Değer", str(exc))
            return

        pid, name, addr = self.selected_item
        ok = mce.write_value(pid, addr, new_val)
        if ok:
            self.status_var.set(f"{name} (PID: {pid}) -> {hex(addr)} adresine {new_val} yazıldı!")
            selection = self.tree.selection()
            if selection:
                idx = int(selection[0])
                self.tree.item(str(idx), values=(idx, name, pid, hex(addr), str(new_val)))
        else:
            self.status_var.set("Yazma başarısız oldu (yetki veya süreç kapalı olabilir).")
            messagebox.showerror(
                "Yazma Başarısız",
                f"{hex(addr)} adresine yazılamadı.\n"
                "Süreç kapanmış olabilir veya yönetici (Administrator) izni gerekebilir.",
            )


def main():
    root = tk.Tk()
    MiniCheatEngineGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
