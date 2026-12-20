import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import requests
import time
import threading
import csv
import json
from datetime import datetime
import os

CONFIG_FILE = "sites_list.json"

# ─── Цветовая палитра ───────────────────────────────────────────────
COLORS = {
    "bg":           "#1e1e2e",   # основной фон
    "bg_light":     "#2a2a3e",   # панели
    "bg_lighter":   "#35354d",   # поля ввода
    "fg":           "#e0e0f0",   # основной текст
    "fg_dim":       "#9090a8",   # вторичный текст
    "accent":       "#be5cff",   # фиолетовый акцент
    "accent_hover": "#e17fff",
    "success":      "#2eccb7",   # зелёный
    "success_bg":   "#225e40",
    "danger":       "#ff0000",   # красный
    "danger_bg":    "#6d1d1d",
    "warning":      "#f39c12",   # оранжевый
    "pending_bg":   "#2a2a3e",
    "border":       "#3d3d55",
}

def load_sites():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return ["https://google.com", "https://yandex.ru", "https://github.com"]

def check_site(url):
    start_time = time.time()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        response = requests.get(url, timeout=5)
        elapsed_ms = round((time.time() - start_time) * 1000, 2)
        if response.status_code == 200:
            return "Доступен", response.status_code, f"{elapsed_ms} ms", now_str, "OK"
        else:
            return f"Ошибка ({response.status_code})", response.status_code, f"{elapsed_ms} ms", now_str, "ERROR"
    except requests.exceptions.Timeout:
        return "Таймаут", "N/A", "Timeout (>5s)", now_str, "ERROR"
    except requests.exceptions.ConnectionError:
        return "Не доступен", "N/A", "-", now_str, "ERROR"
    except Exception:
        return "Ошибка запроса", "N/A", "-", now_str, "ERROR"

class SiteMonitorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Монитор доступности сайтов v1.2 — Site Pinger")
        self.root.geometry("900x620")
        self.root.minsize(800, 500)
        self.root.configure(bg=COLORS["bg"])

        self.sites = load_sites()
        self.history = []
        self.results = {}
        self.second_row_frame = None  # will be created later
        self.stream_thread = None
        self.streaming = False
        self.current_ping_url = None

        self._setup_styles()
        self.setup_ui()
        self.refresh_treeview()
        self.sites = load_sites()
        self.stream_thread = None
        self.streaming = False
        self.current_ping_url = None

    # ─── Стили ttk ───────────────────────────────────────────────────
    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure(".", background=COLORS["bg"], foreground=COLORS["fg"],
                        fieldbackground=COLORS["bg_lighter"], bordercolor=COLORS["border"])

        style.configure("TFrame", background=COLORS["bg"])
        style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["fg"])
        style.configure("Dim.TLabel", background=COLORS["bg"], foreground=COLORS["fg_dim"],
                        font=("Segoe UI", 9, "italic"))

        # LabelFrame
        style.configure("TLabelframe", background=COLORS["bg_light"],
                        bordercolor=COLORS["border"], relief="flat")
        style.configure("TLabelframe.Label", background=COLORS["bg_light"],
                        foreground=COLORS["accent"], font=("Segoe UI", 10, "bold"))

        # Entry
        style.configure("TEntry", fieldbackground=COLORS["bg_lighter"],
                        foreground=COLORS["fg"], insertcolor=COLORS["fg"],
                        bordercolor=COLORS["border"], padding=5)

        # Кнопки — акцентная
        style.configure("Accent.TButton", background=COLORS["accent"],
                        foreground="#ffffff", font=("Segoe UI", 9, "bold"),
                        borderwidth=0, focuscolor=COLORS["accent"], padding=(12, 6))
        style.map("Accent.TButton",
                  background=[("active", COLORS["accent_hover"]),
                              ("disabled", COLORS["bg_lighter"])],
                  foreground=[("disabled", COLORS["fg_dim"])])

        # Кнопки — обычная
        style.configure("TButton", background=COLORS["bg_lighter"],
                        foreground=COLORS["fg"], font=("Segoe UI", 9),
                        borderwidth=0, focuscolor=COLORS["bg_lighter"], padding=(10, 6))
        style.map("TButton",
                  background=[("active", COLORS["border"])])

        # Кнопка удаления — красная
        style.configure("Danger.TButton", background=COLORS["danger"],
                        foreground="#ffffff", font=("Segoe UI", 9, "bold"),
                        borderwidth=0, padding=(12, 6))
        style.map("Danger.TButton",
                  background=[("active", "#c0392b")])

        # Treeview
        style.configure("Treeview",
                        background=COLORS["bg_light"],
                        foreground=COLORS["fg"],
                        fieldbackground=COLORS["bg_light"],
                        bordercolor=COLORS["border"],
                        rowheight=30,
                        font=("Segoe UI", 9))
        style.configure("Treeview.Heading",
                        background=COLORS["bg_lighter"],
                        foreground=COLORS["accent"],
                        font=("Segoe UI", 9, "bold"),
                        relief="flat",
                        borderwidth=0)
        style.map("Treeview.Heading",
                  background=[("active", COLORS["border"])])
        style.map("Treeview",
                  background=[("selected", COLORS["accent"])],
                  foreground=[("selected", "#ffffff")])

        # Scrollbar
        style.configure("Vertical.TScrollbar",
                        background=COLORS["bg_lighter"],
                        troughcolor=COLORS["bg"],
                        bordercolor=COLORS["bg"],
                        arrowcolor=COLORS["fg_dim"])
        style.map("Vertical.TScrollbar",
                  background=[("active", COLORS["accent"])])

        # Progressbar
        style.configure("Accent.Horizontal.TProgressbar",
                        background=COLORS["accent"],
                        troughcolor=COLORS["bg_lighter"],
                        bordercolor=COLORS["bg"],
                        lightcolor=COLORS["accent"],
                        darkcolor=COLORS["accent"])

    # ─── Интерфейс ───────────────────────────────────────────────────
    def setup_ui(self):
        # Заголовок
        header = tk.Frame(self.root, bg=COLORS["bg"])
        header.pack(fill="x", padx=15, pady=(12, 0))
        tk.Label(header, text="Монитор доступности сайтов",
                 bg=COLORS["bg"], fg=COLORS["fg"],
                 font=("Segoe UI", 16, "bold")).pack(side="left")
        tk.Label(header, text="v1.2",
                 bg=COLORS["bg"], fg=COLORS["accent"],
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=(8, 0), pady=(4, 0))

        # Панель управления сайтами
        top_frame = ttk.LabelFrame(self.root, text=" Управление сайтами ", padding=12)
        top_frame.pack(fill="x", padx=15, pady=(10, 5))

        ttk.Label(top_frame, text="URL:").pack(side="left", padx=(0, 6))
        self.url_entry = ttk.Entry(top_frame, width=42)
        self.url_entry.pack(side="left", padx=4)
        self.url_entry.insert(0, "https://google.com")
        self.url_entry.bind("<FocusOut>", self._ensure_https)  # автозаполнение https://

        ttk.Button(top_frame, text="Добавить", style="Accent.TButton",
                   command=self.add_site).pack(side="left", padx=6)
        ttk.Button(top_frame, text="Удалить", style="Danger.TButton",
                   command=self.remove_site).pack(side="left", padx=2)

        # Панель действий
        action_frame = tk.Frame(self.root, bg=COLORS["bg"])
        action_frame.pack(fill="x", padx=15, pady=6)

        self.btn_check_all = ttk.Button(action_frame, text="Проверить все",
                                        style="Accent.TButton",
                                        command=self.start_check_thread)
        self.btn_check_all.pack(side="left", padx=(0, 6))

        ttk.Button(action_frame, text="Экспорт CSV",
                   command=self.export_csv).pack(side="left", padx=2)

        self.progress = ttk.Progressbar(action_frame, mode="indeterminate",
                                        style="Accent.Horizontal.TProgressbar",
                                        length=160)
        self.progress.pack(side="left", padx=14)

        self.lbl_status = tk.Label(action_frame, text="Готов к работе",
                                   bg=COLORS["bg"], fg=COLORS["fg_dim"],
                                   font=("Segoe UI", 9, "italic"))
        self.lbl_status.pack(side="right", padx=4)

        # Frame for second row of controls (initially hidden)
        self.second_row_frame = tk.Frame(self.root, bg=COLORS["bg"])
        self.second_row_frame.pack(fill="x", padx=15, pady=6)
        self.second_row_frame.pack_forget()  # скрываем пока

        # Arrow‑кнопка, переключающий второй ряд (дочерний элемент action_frame)
        self.btn_toggle_second = ttk.Button(action_frame, text="▶", style="Accent.TButton",
                                            command=self.toggle_second_row)
        self.btn_toggle_second.pack(side="left", padx=(0, 6))

        # Кнопки второго ряда
        self.btn_check_selected = ttk.Button(self.second_row_frame, text="Проверьте выбранный сайт",
                                             style="Accent.TButton", command=self.check_selected_site)
        self.btn_check_selected.pack(side="left", padx=5)

        self.btn_stream = ttk.Button(self.second_row_frame, text="Запустить стриминг пинга", style="Accent.TButton",
                                     command=self.start_streaming_ping)
        self.btn_stream.pack(side="left", padx=5)

        # New button to change URL
        self.btn_change_url = ttk.Button(self.second_row_frame, text="Изменить URL", style="Accent.TButton",
                                         command=self.change_url)
        self.btn_change_url.pack(side="left", padx=5)

        # Таблица
        table_frame = tk.Frame(self.root, bg=COLORS["bg"])
        table_frame.pack(fill="both", expand=True, padx=15, pady=(6, 15))

        columns = ("url", "status", "code", "time", "last_check")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings")

        self.tree.heading("url", text="URL ресурса")
        self.tree.heading("status", text="Статус")
        self.tree.heading("code", text="HTTP")
        self.tree.heading("time", text="Отклик")
        self.tree.heading("last_check", text="Проверка")

        self.tree.column("url", width=310)
        self.tree.column("status", width=140, anchor="center")
        self.tree.column("code", width=90, anchor="center")
        self.tree.column("time", width=130, anchor="center")
        self.tree.column("last_check", width=170, anchor="center")

        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._update_second_row_buttons_state())
        scrollbar.pack(side="right", fill="y")

        # Цветовые теги строк
        self.tree.tag_configure("OK", background=COLORS["success_bg"],
                                foreground=COLORS["success"])
        self.tree.tag_configure("ERROR", background=COLORS["danger_bg"],
                                foreground=COLORS["danger"])
        self.tree.tag_configure("PENDING", background=COLORS["pending_bg"],
                                foreground=COLORS["fg_dim"])

    # ─── Логика ──────────────────────────────────────────────────────
    def save_sites(self):
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(self.sites, f, ensure_ascii=False, indent=2)

    def refresh_treeview(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for url in self.sites:
            if url in self.results:
                status, code, resp_time, check_time, tag = self.results[url]
                self.tree.insert("", "end", iid=url,
                                 values=(url, status, code, resp_time, check_time),
                                 tags=(tag,))
            else:
                self.tree.insert("", "end", iid=url,
                                 values=(url, "Не проверен", "-", "-", "-"),
                                 tags=("PENDING",))

    def add_site(self):
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showwarning("Ошибка ввода", "Введите URL-адрес!")
            return
        # Ensure https prefix
        if not (url.startswith("http://") or url.startswith("https://")):
            url = "https://" + url

        if url not in self.sites:
            self.sites.append(url)
            self.save_sites()
            self.refresh_treeview()
            self.url_entry.delete(0, tk.END)
        else:
            messagebox.showinfo("Информация", "Этот сайт уже есть в списке!")

    def remove_site(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Выбор", "Выберите сайт из списка для удаления.")
            return
        for item in selected:
            if item in self.sites:
                self.sites.remove(item)
            self.results.pop(item, None)      # <-- убираем сохранённый результат
        self.save_sites()
        self.refresh_treeview()

    def start_check_thread(self):
        self.btn_check_all.config(state="disabled")
        self.lbl_status.config(text="Выполняется проверка...", fg=COLORS["warning"])
        self.progress.start(12)
        threading.Thread(target=self.run_checks, daemon=True).start()

    def run_checks(self):
        results = []
        for url in self.sites:
            res = check_site(url)
            results.append((url, res))
        self.root.after(0, self.update_ui_after_check, results)

    def update_ui_after_check(self, results):
        self.progress.stop()
        self.history.clear()
        for url, res in results:
            status, code, resp_time, check_time, tag = res
            self.results[url] = res          # <-- сохраняем результат
            if self.tree.exists(url):
                self.tree.item(url, values=(url, status, code, resp_time, check_time),
                               tags=(tag,))
            self.history.append({
                "url": url,
                "status": status,
                "code": code,
                "response_time": resp_time,
                "timestamp": check_time,
            })
        self.btn_check_all.config(state="normal")

        ok_count = sum(1 for r in self.history if r["status"] == "Доступен")
        total = len(self.history)
        color = COLORS["success"] if ok_count == total else COLORS["warning"]
        self.lbl_status.config(
            text=f"Готово: {ok_count}/{total} доступно ({datetime.now().strftime('%H:%M:%S')})",
            fg=color
        )

    def export_csv(self):
        if not self.history:
            messagebox.showwarning("Экспорт", "Нет данных для экспорта. Сначала проведите проверку.")
            return

        filepath = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV файлы", "*.csv"), ("Все файлы", "*.*")],
            title="Сохранить отчёт мониторинга"
        )
        if filepath:
            try:
                with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.DictWriter(
                        f,
                        fieldnames=["url", "status", "code", "response_time", "timestamp"]
                    )
                    writer.writeheader()
                    writer.writerows(self.history)
                messagebox.showinfo("Успех", f"Отчёт успешно сохранён:\n{filepath}")
            except Exception as e:
                messagebox.showerror("Ошибка", f"Не удалось сохранить файл:\n{e}")

    def toggle_second_row(self):
        if self.second_row_frame.winfo_ismapped():
            self.second_row_frame.pack_forget()
            self.btn_toggle_second.config(text="▶")
        else:
            self.second_row_frame.pack(fill="x", padx=15, pady=6)
            self.btn_toggle_second.config(text="◀")
            self._update_second_row_buttons_state()

    def _update_second_row_buttons_state(self):
        selected = self.tree.selection()
        enable = len(selected) > 0
        self.btn_check_selected.config(state="normal" if enable else "disabled")
        self.btn_stream.config(state="normal" if enable else "disabled")

    def check_selected_site(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Выбор", "Выберите сайт для проверки.")
            return
        url = selected[0]
        res = check_site(url)
        status, code, resp_time, check_time, tag = res
        if self.tree.exists(url):
            self.tree.item(url, values=(url, status, code, resp_time, check_time), tags=(tag,))
        self.results[url] = res
        ok_count = sum(1 for r in self.history if r["status"] == "Доступен")
        total = len(self.history)
        color = COLORS["success"] if ok_count == total else COLORS["warning"]
        self.lbl_status.config(
            text=f"Готово: {ok_count}/{total} доступно ({datetime.now().strftime('%H:%M:%S')})",
            fg=color
        )

    def start_streaming_ping(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Выбор", "Выберите сайт для стриминга.")
            return
        url = selected[0]
        if self.streaming:  # already running → stop
            self.stop_streaming()
            return
        self.current_ping_url = url
        self.streaming = True
        self.btn_stream.config(text="Остановить стриминг")
        self.stream_thread = threading.Thread(target=self._stream_loop, args=(url,), daemon=True)
        self.stream_thread.start()

    def _stream_loop(self, url):
        while self.streaming:
            res = check_site(url)
            status, code, resp_time, check_time, tag = res
            self.root.after(0, lambda: self._update_stream_status(url, status, code, resp_time, check_time, tag))
            time.sleep(5)  # интервал проверки

    def _update_stream_status(self, url, status, code, resp_time, check_time, tag):
        if self.tree.exists(url):
            self.tree.item(url, values=(url, status, code, resp_time, check_time), tags=(tag,))
        self.lbl_status.config(text=f"Стриминг пинга для {url}...", fg=COLORS["accent"])

    def stop_streaming(self):
        self.streaming = False
        self.btn_stream.config(text="Запустить стриминг пинга")

    # New method to change URL
    def _ensure_https(self, event):
        url = self.url_entry.get().strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            self.url_entry.delete(0, tk.END)
            self.url_entry.insert(0, "https://")

    def change_url(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Выбор", "Выберите сайт для изменения URL.")
            return
        old_url = selected[0]
        if old_url not in self.sites:
            messagebox.showerror("Ошибка", "URL не найден в списке.")
            return
        dlg = tk.Toplevel(self.root)
        dlg.title("Изменить URL")
        dlg.geometry("400x120")
        dlg.transient(self.root)
        dlg.grab_set()

        ttk.Label(dlg, text="Текущий URL:").pack(pady=5)
        url_var = tk.StringVar(value=old_url)
        url_entry = ttk.Entry(dlg, textvariable=url_var, width=40)
        url_entry.pack(pady=5)

        def on_ok():
            new_url = url_var.get().strip()
            if not new_url:
                messagebox.showwarning("Ошибка", "URL не может быть пустым.")
                return
            if not (new_url.startswith("http://") or new_url.startswith("https://")):
                new_url = "https://" + new_url
            # Update sites list
            try:
                idx = self.sites.index(old_url)
                self.sites[idx] = new_url
                # Update results dict
                if old_url in self.results:
                    result = self.results[old_url]
                    del self.results[old_url]
                    self.results[new_url] = result
                # Refresh treeview
                self.refresh_treeview()
                messagebox.showinfo("Успех", f"URL изменён на {new_url}")
            except ValueError:
                messagebox.showerror("Ошибка", "URL не найден в списке.")
            dlg.destroy()

        ttk.Button(dlg, text="OK", command=on_ok).pack(side="right", padx=5)
        ttk.Button(dlg, text="Отмена", command=dlg.destroy).pack(side="left", padx=5)

if __name__ == "__main__":
    root = tk.Tk()
    app = SiteMonitorApp(root)
    root.mainloop()