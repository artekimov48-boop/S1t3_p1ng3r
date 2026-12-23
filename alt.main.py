import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import requests
import threading
import csv
import json
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlparse
import os
import time

CONFIG_FILE = "sites.json"

COLORS = {
    "bg":           "#1e1e2e",
    "bg_light":     "#2a2a3e",
    "bg_lighter":   "#35354d",
    "fg":           "#e0e0f0",
    "fg_dim":       "#9090a8",
    "accent":       "#be5cff",
    "accent_hover": "#e17fff",
    "success":      "#2eccb7",
    "success_bg":   "#225e40",
    "danger":       "#ff0000",
    "danger_bg":    "#6d1d1d",
    "warning":      "#f39c12",
    "border":       "#3d3d55",
}

# Поток-локальная сессия requests (Session не потокобезопасна)
_thread_local = threading.local()


def _get_session() -> requests.Session:
    s = getattr(_thread_local, "session", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": "SitePinger/1.2"})
        _thread_local.session = s
    return s


@dataclass
class CheckResult:
    url: str
    status: str
    code: str | int
    response_time: str
    timestamp: str
    tag: str

    def as_row(self):
        return self.url, self.status, self.code, self.response_time, self.timestamp


def load_sites():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return [u for u in data if isinstance(u, str)]
        except Exception:
            pass
    return ["https://google.com", "https://yandex.ru", "https://github.com"]


def save_sites(sites):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(sites, f, ensure_ascii=False, indent=2)
    except Exception as e:
        messagebox.showerror("Ошибка", f"Не удалось сохранить конфигурацию:\n{e}")


def is_valid_url(url: str) -> bool:
    try:
        p = urlparse(url)
        return p.scheme in ("http", "https") and bool(p.netloc)
    except Exception:
        return False


def assess_site(url: str) -> CheckResult:
    start_time = time.time()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        response = _get_session().get(url, timeout=5)
        elapsed_ms = round((time.time() - start_time) * 1000, 2)
        if response.status_code == 200:
            return CheckResult(url, "Доступен", response.status_code,
                               f"{elapsed_ms} ms", now_str, "OK")
        return CheckResult(url, f"Ошибка ({response.status_code})",
                           response.status_code, f"{elapsed_ms} ms", now_str, "ERROR")
    except requests.exceptions.Timeout:
        return CheckResult(url, "Таймаут", "N/A", "Timeout (>5s)", now_str, "ERROR")
    except requests.exceptions.ConnectionError:
        return CheckResult(url, "Не доступен", "N/A", "-", now_str, "ERROR")
    except Exception:
        return CheckResult(url, "Ошибка запроса", "N/A", "-", now_str, "ERROR")





class SiteMonitorApplication:
    def __init__(self, root):
        self.root = root
        self.root.title("Монитор доступности сайтов v1.2 — Site Pinger")
        self.root.geometry("900x620")
        self.root.minsize(800, 500)
        self.root.configure(bg=COLORS["bg"])

        self.sites = load_sites()
        self.history = deque(maxlen=1000)
        self.results: dict[str, CheckResult] = {}

        self.streaming = False
        self.current_ping_url = None
        self._stream_after_id = None
        self.busy = False

        self._configure_styles()
        self._create_ui()
        self._update_treeview_display()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # -----------------------------------------------------------------
    # Стили
    # -----------------------------------------------------------------

    # -----------------------------------------------------------------
    # UI
    # -----------------------------------------------------------------
    def _configure_styles(self):
        """
        Настраивает стили ttk‑виджетов для приложения, используя заданную палитру цветов.
        """
        style = ttk.Style()
        style.theme_use("clam")

        # Общий внешний вид
        style.configure(".", background=COLORS["bg"], foreground=COLORS["fg"],
                        fieldbackground=COLORS["bg_lighter"], bordercolor=COLORS["border"])

        # Фреймы
        style.configure("TFrame", background=COLORS["bg"])
        style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["fg"])
        style.configure("Dim.TLabel", background=COLORS["bg"], foreground=COLORS["fg_dim"],
                        font=("Segoe UI", 9, "italic"))

        # Фрейм с подписью
        style.configure("TLabelframe", background=COLORS["bg_light"],
                        bordercolor=COLORS["border"], relief="flat")
        style.configure("TLabelframe.Label", background=COLORS["bg_light"],
                        foreground=COLORS["accent"], font=("Segoe UI", 10, "bold"))

        # Поля ввода
        style.configure("TEntry", fieldbackground=COLORS["bg_lighter"],
                        foreground=COLORS["fg"], insertcolor=COLORS["fg"],
                        bordercolor=COLORS["border"], padding=5)

        # Кнопки‑акценты (основные действия)
        style.configure("Accent.TButton", background=COLORS["accent"],
                        foreground="#ffffff", font=("Segoe UI", 9, "bold"),
                        borderwidth=0, focuscolor=COLORS["accent"], padding=(12, 6))
        style.map("Accent.TButton",
                  background=[("active", COLORS["accent_hover"]),
                              ("disabled", COLORS["bg_lighter"])],
                  foreground=[("disabled", COLORS["fg_dim"])])

        # Обычные кнопки
        style.configure("TButton", background=COLORS["bg_lighter"],
                        foreground=COLORS["fg"], font=("Segoe UI", 9),
                        borderwidth=0, focuscolor=COLORS["bg_lighter"], padding=(10, 6))
        style.map("TButton",
                  background=[("active", COLORS["border"])])

        # Кнопки‑опасности (удаление)
        style.configure("Danger.TButton", background=COLORS["danger"],
                        foreground="#ffffff", font=("Segoe UI", 9, "bold"),
                        borderwidth=0, padding=(12, 6))
        style.map("Danger.TButton",
                  background=[("active", "#c0392b")])

        # Таблица (Treeview)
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

        # Прокрутка
        style.configure("Vertical.TScrollbar",
                        background=COLORS["bg_lighter"],
                        troughcolor=COLORS["bg"],
                        bordercolor=COLORS["bg"],
                        arrowcolor=COLORS["fg_dim"])
        style.map("Vertical.TScrollbar",
                  background=[("active", COLORS["accent"])])

        # Прогресс‑бар
        style.configure("Accent.Horizontal.TProgressbar",
                        background=COLORS["accent"],
                        troughcolor=COLORS["bg_lighter"],
                        bordercolor=COLORS["bg"],
                        lightcolor=COLORS["accent"],
                        darkcolor=COLORS["accent"])
    def _create_ui(self):
        header = tk.Frame(self.root, bg=COLORS["bg"])
        header.pack(fill="x", padx=15, pady=(12, 0))
        tk.Label(header, text="Монитор доступности сайтов",
                 bg=COLORS["bg"], fg=COLORS["fg"],
                 font=("Segoe UI", 16, "bold")).pack(side="left")
        tk.Label(header, text="v1.2", bg=COLORS["bg"], fg=COLORS["accent"],
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=(8, 0), pady=(4, 0))

        top_frame = ttk.LabelFrame(self.root, text=" Управление сайтами ", padding=12)
        top_frame.pack(fill="x", padx=15, pady=(10, 5))

        ttk.Label(top_frame, text="URL:").pack(side="left", padx=(0, 6))
        self.url_entry = ttk.Entry(top_frame, width=42)
        self.url_entry.pack(side="left", padx=4)
        self.url_entry.bind("<FocusOut>", self._ensure_https_prefix)

        ttk.Button(top_frame, text="Добавить", style="Accent.TButton",
                   command=self._add_new_site).pack(side="left", padx=6)
        ttk.Button(top_frame, text="Удалить", style="Danger.TButton",
                   command=self._remove_site).pack(side="left", padx=2)

        action_frame = tk.Frame(self.root, bg=COLORS["bg"])
        action_frame.pack(fill="x", padx=15, pady=6)

        self.btn_check_all = ttk.Button(action_frame, text="Проверить все",
                                        style="Accent.TButton",
                                        command=self._start_check_process)
        self.btn_check_all.pack(side="left", padx=(0, 6))

        self.btn_export = ttk.Button(action_frame, text="Экспорт CSV",
                                     command=self._export_to_csv)
        self.btn_export.pack(side="left", padx=2)

        self.progress = ttk.Progressbar(action_frame, mode="indeterminate",
                                        style="Accent.Horizontal.TProgressbar",
                                        length=160)
        self.progress.pack(side="left", padx=14)

        self.lbl_status = tk.Label(action_frame, text="Готов к работе",
                                   bg=COLORS["bg"], fg=COLORS["fg_dim"],
                                   font=("Segoe UI", 9, "italic"))
        self.lbl_status.pack(side="right", padx=4)

        self.btn_toggle_second = ttk.Button(action_frame, text="▶",
                                            style="Accent.TButton",
                                            command=self._toggle_secondary_controls)
        self.btn_toggle_second.pack(side="left", padx=(0, 6))

        self.second_row_frame = tk.Frame(self.root, bg=COLORS["bg"])

        self.btn_check_selected = ttk.Button(self.second_row_frame,
                                             text="Проверить выбранный",
                                             style="Accent.TButton",
                                             command=self._check_single_site)
        self.btn_check_selected.pack(side="left", padx=5)

        self.btn_stream = ttk.Button(self.second_row_frame,
                                     text="Запустить стриминг пинга",
                                     style="Accent.TButton",
                                     command=self._toggle_streaming)
        self.btn_stream.pack(side="left", padx=5)

        self.btn_change_url = ttk.Button(self.second_row_frame,
                                         text="Изменить URL",
                                         style="Accent.TButton",
                                         command=self._modify_site_url)
        self.btn_change_url.pack(side="left", padx=5)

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
        self.tree.bind("<<TreeviewSelect>>",
                       lambda e: self._update_secondary_controls_state())
        scrollbar.pack(side="right", fill="y")

        self.tree.tag_configure("OK", background=COLORS["success_bg"],
                                foreground=COLORS["success"])
        self.tree.tag_configure("ERROR", background=COLORS["danger_bg"],
                                foreground=COLORS["danger"])
        self.tree.tag_configure("PENDING", background=COLORS["bg_light"],
                                foreground=COLORS["fg_dim"])

    # -----------------------------------------------------------------
    # Вспомогательные UI-методы
    # -----------------------------------------------------------------
    def _set_status(self, text, color=None):
        self.lbl_status.config(text=text, fg=color or COLORS["fg_dim"])

    def _set_row(self, url, res: CheckResult):
        self.results[url] = res
        if self.tree.exists(url):
            self.tree.item(url, values=res.as_row(), tags=(res.tag,))

    def _set_controls_enabled(self, enabled: bool):
        state = "normal" if enabled else "disabled"
        self.btn_check_all.config(state=state)
        self.btn_export.config(state=state)
        self._update_secondary_controls_state()

    # -----------------------------------------------------------------
    # Управление URL
    # -----------------------------------------------------------------
    def _ensure_https_prefix(self, event):
        url = self.url_entry.get().strip()
        if url and not url.startswith(("http://", "https://")):
            self.url_entry.delete(0, tk.END)
            self.url_entry.insert(0, "https://" + url)

    def _add_new_site(self):
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showwarning("Ошибка ввода", "Введите URL-адрес!")
            return
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        if not is_valid_url(url):
            messagebox.showwarning("Ошибка ввода", "Некорректный URL.")
            return
        if url in self.sites:
            messagebox.showinfo("Информация", "Этот сайт уже есть в списке!")
            return
        self.sites.append(url)
        save_sites(self.sites)
        self._update_treeview_display()
        self.url_entry.delete(0, tk.END)

    def _remove_site(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Выбор", "Выберите сайт из списка для удаления.")
            return
        for item in selected:
            if item in self.sites:
                self.sites.remove(item)
                self.results.pop(item, None)
                if self.current_ping_url == item:
                    self._stop_streaming()
        save_sites(self.sites)
        self._update_treeview_display()

    def _modify_site_url(self):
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
        dlg.geometry("400x130")
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.configure(bg=COLORS["bg"])

        ttk.Label(dlg, text="Текущий URL:").pack(pady=5)
        url_var = tk.StringVar(value=old_url)
        url_entry = ttk.Entry(dlg, textvariable=url_var, width=40)
        url_entry.pack(pady=5)
        url_entry.focus_set()

        def on_ok():
            new_url = url_var.get().strip()
            if not new_url:
                messagebox.showwarning("Ошибка", "URL не может быть пустым.")
                return
            if not new_url.startswith(("http://", "https://")):
                new_url = "https://" + new_url
            if not is_valid_url(new_url):
                messagebox.showwarning("Ошибка", "Некорректный URL.")
                return
            if new_url in self.sites and new_url != old_url:
                messagebox.showwarning("Ошибка", "Такой URL уже есть в списке.")
                return
            try:
                idx = self.sites.index(old_url)
                self.sites[idx] = new_url
            except ValueError:
                messagebox.showerror("Ошибка", "URL не найден в списке.")
                dlg.destroy()
                return

            if old_url in self.results:
                res = self.results.pop(old_url)
                res.url = new_url
                self.results[new_url] = res
            if self.current_ping_url == old_url:
                self.current_ping_url = new_url
            save_sites(self.sites)
            self._update_treeview_display()
            dlg.destroy()

        ttk.Button(dlg, text="OK", style="Accent.TButton",
                   command=on_ok).pack(side="right", padx=5, pady=5)
        ttk.Button(dlg, text="Отмена", command=dlg.destroy).pack(side="left", padx=5, pady=5)

    # -----------------------------------------------------------------
    # Отображение таблицы
    # -----------------------------------------------------------------
    def _update_treeview_display(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for url in self.sites:
            if url in self.results:
                res = self.results[url]
                self.tree.insert("", "end", iid=url,
                                 values=res.as_row(), tags=(res.tag,))
            else:
                self.tree.insert("", "end", iid=url,
                                 values=(url, "Не проверен", "-", "-", "-"),
                                 tags=("PENDING",))
        self._update_secondary_controls_state()

    # -----------------------------------------------------------------
    # Проверка всех сайтов
    # -----------------------------------------------------------------
    def _start_check_process(self):
        if self.busy:
            return
        if not self.sites:
            messagebox.showinfo("Проверка", "Список сайтов пуст.")
            return
        self.busy = True
        self._set_controls_enabled(False)
        self._set_status("Выполняется проверка...", COLORS["warning"])
        self.progress.start(12)
        threading.Thread(target=self._execute_checks, daemon=True).start()

    def _execute_checks(self):
        sites = list(self.sites)
        with ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(assess_site, sites))
        self.root.after(0, self._apply_check_results, results)

    def _apply_check_results(self, results: list[CheckResult]):
        self.progress.stop()
        self.busy = False
        self._set_controls_enabled(True)
        for res in results:
            self._set_row(res.url, res)
            self.history.append({
                "url": res.url,
                "status": res.status,
                "code": res.code,
                "response_time": res.response_time,
                "timestamp": res.timestamp,
            })
        ok_count = sum(1 for r in results if r.tag == "OK")
        total = len(results)
        color = COLORS["success"] if ok_count == total else COLORS["warning"]
        self._set_status(
            f"Готово: {ok_count}/{total} доступно "
            f"({datetime.now().strftime('%H:%M:%S')})",
            color
        )

    # -----------------------------------------------------------------
    # Проверка одного сайта
    # -----------------------------------------------------------------
    def _check_single_site(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Выбор", "Выберите сайт для проверки.")
            return
        url = selected[0]
        self._set_status(f"Проверка {url}...", COLORS["warning"])
        threading.Thread(target=self._run_single_check, args=(url,), daemon=True).start()

    def _run_single_check(self, url):
        res = assess_site(url)
        self.root.after(0, self._finish_single_check, res)

    def _finish_single_check(self, res: CheckResult):
        self._set_row(res.url, res)
        self.history.append({
            "url": res.url,
            "status": res.status,
            "code": res.code,
            "response_time": res.response_time,
            "timestamp": res.timestamp,
        })
        self._set_status(
            f"{res.url}: {res.status} ({datetime.now().strftime('%H:%M:%S')})",
            COLORS["success"] if res.tag == "OK" else COLORS["danger"]
        )

    # -----------------------------------------------------------------
    # Стриминг
    # -----------------------------------------------------------------
    def _toggle_streaming(self):
        if self.streaming:
            self._stop_streaming()
        else:
            self._start_streaming()

    def _start_streaming(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Выбор", "Выберите сайт для стриминга.")
            return
        self.current_ping_url = selected[0]
        self.streaming = True
        self.btn_stream.config(text="Остановить стриминг")
        self._stream_tick()

    def _stream_tick(self):
        if not self.streaming or not self.current_ping_url:
            return
        url = self.current_ping_url
        if url not in self.sites:
            self._stop_streaming()
            return
        threading.Thread(target=self._stream_worker, args=(url,), daemon=True).start()
        self._stream_after_id = self.root.after(5000, self._stream_tick)

    def _stream_worker(self, url):
        res = assess_site(url)
        self.root.after(0, self._stream_result, url, res)

    def _stream_result(self, url, res: CheckResult):
        if not self.streaming or url != self.current_ping_url:
            return
        self._set_row(url, res)
        self.history.append({
            "url": res.url,
            "status": res.status,
            "code": res.code,
            "response_time": res.response_time,
            "timestamp": res.timestamp,
        })
        self._set_status(f"Стриминг: {url} — {res.status}", COLORS["accent"])

    def _stop_streaming(self):
        self.streaming = False
        if self._stream_after_id is not None:
            try:
                self.root.after_cancel(self._stream_after_id)
            except Exception:
                pass
            self._stream_after_id = None
        self.btn_stream.config(text="Запустить стриминг пинга")
        self.current_ping_url = None
        self._set_status("Стриминг остановлен", COLORS["fg_dim"])

    # -----------------------------------------------------------------
    # Вторая строка кнопок
    # -----------------------------------------------------------------
    def _toggle_secondary_controls(self):
        if self.second_row_frame.winfo_ismapped():
            self.second_row_frame.pack_forget()
            self.btn_toggle_second.config(text="▶")
        else:
            self.second_row_frame.pack(fill="x", padx=15, pady=6)
            self.btn_toggle_second.config(text="◀")
            self._update_secondary_controls_state()

    def _update_secondary_controls_state(self):
        if self.busy:
            self.btn_check_selected.config(state="disabled")
            self.btn_stream.config(state="disabled")
            self.btn_change_url.config(state="disabled")
            return
        has_selection = bool(self.tree.selection())
        self.btn_check_selected.config(state="normal" if has_selection else "disabled")
        self.btn_stream.config(state="normal" if has_selection else "disabled")
        self.btn_change_url.config(state="normal" if has_selection else "disabled")

    # -----------------------------------------------------------------
    # Экспорт CSV
    # -----------------------------------------------------------------
    def _export_to_csv(self):
        if not self.history and not self.results:
            messagebox.showwarning("Экспорт",
                                   "Нет данных для экспорта. Сначала проведите проверку.")
            return

        filepath = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV файлы", "*.csv"), ("Все файлы", "*.*")],
            title="Сохранить отчёт мониторинга"
        )
        if not filepath:
            return

        rows = list(self.history)
        if not rows:
            rows = [{
                "url": r.url,
                "status": r.status,
                "code": r.code,
                "response_time": r.response_time,
                "timestamp": r.timestamp,
            } for r in self.results.values()]

        try:
            with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=["url", "status", "code", "response_time", "timestamp"]
                )
                writer.writeheader()
                writer.writerows(rows)
            messagebox.showinfo("Успех", f"Отчёт сохранён:\n{filepath}")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось сохранить файл:\n{e}")

    # -----------------------------------------------------------------
    # Закрытие
    # -----------------------------------------------------------------
    def _on_close(self):
        if self.streaming:
            self.streaming = False
            if self._stream_after_id is not None:
                try:
                    self.root.after_cancel(self._stream_after_id)
                except Exception:
                    pass
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = SiteMonitorApplication(root)
    app.root.mainloop()