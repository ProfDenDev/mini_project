
"""
PInput Enhanced - аналог Punto Switcher для Windows
Поддержка русского, украинского, английского языков
Автоматическое переключение раскладки + по выделению
"""

import sys
import ctypes
import threading
import time
import json
import os
import winsound
from collections import deque

# Библиотеки для GUI и хуков
import wx
import wx.adv
from pynput import keyboard

# Для работы с буфером обмена и окнами
import win32clipboard
import win32gui
import win32con
import win32api
from win32gui import GetWindowText, GetClassName

# ========== 1. Проверка единственного экземпляра (мьютекс) ==========
MUTEX_NAME = "Global\\PInput_Enhanced_Instance_{F7A8B4C1-2D3E-4F5A-9B6C-7D8E9F0A1B2C}"
mutex_handle = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
    if mutex_handle:
        ctypes.windll.kernel32.CloseHandle(mutex_handle)
    sys.exit(0)  # Выход, если уже запущен

# ========== 2. Конфигурация и настройки ==========
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pinput_config.json")
DEFAULT_CONFIG = {
    "sound": "Системный (умолч.)",   # Выбранный звук (ключ из SOUNDS)
    "auto_switch": True,             # Автоматически переключать при наборе
    "hotkey": "<ctrl>+<shift>+x"     # Горячая клавиша для выделенного текста
}

# Доступные звуки (системные алиасы)
SOUNDS = {
    "off": None,
    "Системный (умолч.)": "SystemDefault",
    "Уведомление": "SystemAsterisk",
    "Предупреждение": "SystemExclamation",
    "Ошибка": "SystemHand",
    "Вопрос": "SystemQuestion",
}

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                config = json.load(f)
                for key in DEFAULT_CONFIG:
                    if key not in config:
                        config[key] = DEFAULT_CONFIG[key]
                return config
        except:
            return DEFAULT_CONFIG.copy()
    return DEFAULT_CONFIG.copy()

def save_config(config):
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=4)
    except:
        pass

# Глобальные переменные
config = load_config()
auto_switch_enabled = config.get("auto_switch", True)

# ========== 3. Звуковое сопровождение ==========
def play_switch_sound():
    """Воспроизводит выбранный системный звук (если не off)"""
    sound_name = config.get("sound", "Системный (умолч.)")
    if sound_name == "off":
        return
    sound_alias = SOUNDS.get(sound_name)
    if sound_alias:
        try:
            winsound.PlaySound(sound_alias, winsound.SND_ALIAS | winsound.SND_ASYNC)
        except:
            pass

# ========== 4. Таблицы перекодировки (RU, UA, EN) ==========
# Раскладки должны быть строго в одном порядке символов
ENG = '`1234567890-=qwertyuiop[]asdfghjkl;\'\\zxcvbnm,./~!@#$%^&*()_+QWERTYUIOP{}ASDFGHJKL:"|ZXCVBNM<>?'
RUS = 'ё1234567890-=йцукенгшщзхъфывапролджэ\\ячсмитьбю.Ё!"№;%:?*()_+ЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭ/ЯЧСМИТЬБЮ,'
UKR = '`1234567890-=йцукенгшщзхїфівапролджєґячсмитьбю.~!@#$%^&*()_+ЙЦУКЕНГШЩЗХЇФІВАПРОЛДЖЄҐЯЧСМИТЬБЮ,'

# Словари для быстрого преобразования (символ -> символ)
ru_to_en = {RUS[i]: ENG[i] for i in range(len(RUS))}
en_to_ru = {ENG[i]: RUS[i] for i in range(len(ENG))}
uk_to_en = {UKR[i]: ENG[i] for i in range(len(UKR))}
en_to_uk = {ENG[i]: UKR[i] for i in range(len(ENG))}

# Объединяем для определения языка
all_rus = set(RUS)
all_ukr = set(UKR)
all_eng = set(ENG)

def detect_language(text):
    """Определяет, на каком языке написан текст (по первому буквенному символу)"""
    for ch in text:
        if ch in all_rus:
            return 'ru'
        if ch in all_ukr:
            return 'uk'
        if ch in all_eng:
            return 'en'
    return 'en'  # по умолчанию

def convert_text(text, from_lang, to_lang):
    """Преобразует текст из одной раскладки в другую"""
    if from_lang == 'ru' and to_lang == 'en':
        return ''.join(ru_to_en.get(ch, ch) for ch in text)
    elif from_lang == 'en' and to_lang == 'ru':
        return ''.join(en_to_ru.get(ch, ch) for ch in text)
    elif from_lang == 'uk' and to_lang == 'en':
        return ''.join(uk_to_en.get(ch, ch) for ch in text)
    elif from_lang == 'en' and to_lang == 'uk':
        return ''.join(en_to_uk.get(ch, ch) for ch in text)
    else:
        return text

# ========== 5. Работа с буфером обмена (с сохранением) ==========
def get_clipboard_text():
    """Получить текст из буфера обмена"""
    try:
        win32clipboard.OpenClipboard()
        data = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        win32clipboard.CloseClipboard()
        return data
    except:
        return ""

def set_clipboard_text(text):
    """Установить текст в буфер обмена"""
    try:
        win32clipboard.OpenClipboard()
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
        win32clipboard.CloseClipboard()
    except:
        pass

def replace_selected_text(new_text):
    """
    Заменяет выделенный текст в активном окне.
    Сохраняет исходный буфер обмена.
    """
    # Сохраняем текущее содержимое буфера
    old_clipboard = get_clipboard_text()
    # Копируем новый текст в буфер
    set_clipboard_text(new_text)
    # Эмулируем Ctrl+V (вставка)
    ctrl_v()
    # Восстанавливаем старый буфер
    set_clipboard_text(old_clipboard)

def ctrl_v():
    """Имитирует нажатие Ctrl+V"""
    win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
    win32api.keybd_event(ord('V'), 0, 0, 0)
    time.sleep(0.02)
    win32api.keybd_event(ord('V'), 0, win32con.KEYEVENTF_KEYUP, 0)
    win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)

# ========== 6. Определение поля пароля ==========
def is_password_field(hwnd):
    """Проверяет, является ли текущий элемент управления полем ввода пароля"""
    try:
        class_name = GetClassName(hwnd)
        if class_name in ("Edit", "RichEdit20W", "WindowsForms10.EDIT.app.0...."):
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
            return (style & win32con.ES_PASSWORD) != 0
        # Дополнительная проверка для веб-полей (Chrome, Firefox)
        # Упрощённо: проверяем, не содержит ли класс "Chrome" или "Mozilla"
        if "Chrome" in class_name or "Mozilla" in class_name:
            # В браузерах сложно определить пароль, но можно пропустить
            # Для простоты считаем, что парольные поля не обрабатываем
            return True  # пропускаем автоисправление в браузерах
    except:
        pass
    return False

# ========== 7. Логика автоматического переключения при наборе ==========
class InputBuffer:
    """Собирает набираемое слово и исправляет его при завершении"""
    def __init__(self):
        self.word = []
        self.last_key_time = 0
        self.timer = None

    def add_char(self, ch):
        self.word.append(ch)

    def reset(self):
        self.word = []

    def get_word(self):
        return ''.join(self.word)

    def check_and_fix(self):
        """Вызывается при завершении слова (пробел, enter, tab)"""
        if not auto_switch_enabled:
            self.reset()
            return
        word_str = self.get_word()
        if len(word_str) < 2:
            self.reset()
            return
        # Определяем язык слова
        lang = detect_language(word_str)
        # Если слово написано в одной раскладке, но может быть осмысленным в другой?
        # Для простоты: если все символы из одной раскладки, пробуем переключить
        if lang == 'ru':
            converted = convert_text(word_str, 'ru', 'en')
        elif lang == 'uk':
            converted = convert_text(word_str, 'uk', 'en')
        elif lang == 'en':
            # Пробуем русский, потом украинский
            converted_ru = convert_text(word_str, 'en', 'ru')
            converted_uk = convert_text(word_str, 'en', 'uk')
            # Выбираем тот, который кажется более реальным (можно по словарю, но для простоты берём русский)
            converted = converted_ru
        else:
            converted = word_str

        if converted != word_str:
            # Стираем введённое слово (эмуляция backspace)
            for _ in range(len(word_str)):
                win32api.keybd_event(win32con.VK_BACK, 0, 0, 0)
                time.sleep(0.01)
                win32api.keybd_event(win32con.VK_BACK, 0, win32con.KEYEVENTF_KEYUP, 0)
            # Печатаем исправленное слово
            for ch in converted:
                # Эмуляция ввода символа (упрощённо, через SendInput)
                # В реальном проекте лучше использовать keybd_event с виртуальными кодами
                # Но для простоты используем win32api keybd_event с символом через VkKeyScan
                vk = win32api.VkKeyScan(ch)
                if vk != -1:
                    win32api.keybd_event(vk & 0xFF, 0, 0, 0)
                    win32api.keybd_event(vk & 0xFF, 0, win32con.KEYEVENTF_KEYUP, 0)
            play_switch_sound()
        self.reset()

# Глобальный буфер
input_buffer = InputBuffer()

# ========== 8. Обработка выделенного текста по горячей клавише ==========
def process_selected_text():
    """Получает выделенный текст, преобразует раскладку и вставляет обратно"""
    # Сохраняем текущий буфер обмена
    old_clipboard = get_clipboard_text()
    # Копируем выделенный текст (Ctrl+C)
    win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
    win32api.keybd_event(ord('C'), 0, 0, 0)
    time.sleep(0.05)
    win32api.keybd_event(ord('C'), 0, win32con.KEYEVENTF_KEYUP, 0)
    win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
    # Получаем текст из буфера
    selected = get_clipboard_text()
    if selected:
        lang = detect_language(selected)
        if lang == 'ru':
            converted = convert_text(selected, 'ru', 'en')
        elif lang == 'uk':
            converted = convert_text(selected, 'uk', 'en')
        elif lang == 'en':
            # По умолчанию в русский, можно добавить выбор
            converted = convert_text(selected, 'en', 'ru')
        else:
            converted = selected
        if converted != selected:
            replace_selected_text(converted)
            play_switch_sound()
    # Восстанавливаем буфер
    set_clipboard_text(old_clipboard)

# ========== 9. Глобальный хук клавиатуры (pynput) ==========
class KeyboardListener:
    def __init__(self):
        self.listener = None
        self.start()

    def on_press(self, key):
        global auto_switch_enabled
        # Горячая клавиша для выделенного текста (Ctrl+Shift+X)
        try:
            if (keyboard.Key.ctrl_l in keyboard.Listener._modifiers or
                keyboard.Key.ctrl_r in keyboard.Listener._modifiers) and \
               (keyboard.Key.shift in keyboard.Listener._modifiers) and \
               hasattr(key, 'char') and key.char == 'X':
                process_selected_text()
                return
        except:
            pass

        # Если автопереключение выключено — не обрабатываем набор
        if not auto_switch_enabled:
            return

        # Обработка обычных символов для автопереключения
        if hasattr(key, 'char') and key.char is not None:
            # Игнорируем, если активное окно — поле пароля
            hwnd = win32gui.GetForegroundWindow()
            if is_password_field(hwnd):
                return
            ch = key.char
            # Добавляем символ в буфер, если это буква
            if ch.isalpha():
                input_buffer.add_char(ch)
            else:
                # Конец слова: пробел, enter, tab
                if ch in (' ', '\n', '\t'):
                    input_buffer.check_and_fix()
                else:
                    input_buffer.reset()
        elif key == keyboard.Key.space:
            input_buffer.check_and_fix()
        elif key == keyboard.Key.enter:
            input_buffer.check_and_fix()
        elif key == keyboard.Key.tab:
            input_buffer.check_and_fix()
        else:
            # Другие клавиши (управляющие) сбрасывают буфер
            input_buffer.reset()

    def start(self):
        self.listener = keyboard.Listener(on_press=self.on_press)
        self.listener.daemon = True
        self.listener.start()

# ========== 10. GUI: иконка в трее и меню ==========
class PInputTrayIcon(wx.adv.TaskBarIcon):
    def __init__(self):
        super(PInputTrayIcon, self).__init__()
        self.set_icon()
        self.Bind(wx.adv.EVT_TASKBAR_LEFT_DOWN, self.on_left_click)
        self.Bind(wx.EVT_MENU, self.on_exit, id=1)
        self.Bind(wx.EVT_MENU, self.toggle_auto_switch, id=2)
        # Привязываем события для пунктов звука (будут созданы динамически)
        self.sound_menu_items = {}

    def set_icon(self):
        """Устанавливаем иконку (можно заменить на свою)"""
        # Создаём простую иконку из ресурсов wx (или загружаем из файла)
        icon = wx.Icon()
        icon.CopyFromBitmap(wx.Bitmap(16, 16))
        self.SetIcon(icon, "PInput Enhanced")

    def CreatePopupMenu(self):
        menu = wx.Menu()
        # Пункт "Автопереключение" (галочка)
        auto_item = menu.Append(2, "Автоматическое переключение", kind=wx.ITEM_CHECK)
        auto_item.Check(auto_switch_enabled)
        self.Bind(wx.EVT_MENU, self.toggle_auto_switch, auto_item)

        # Подменю "Звук"
        sound_menu = wx.Menu()
        for sound_name in SOUNDS:
            item = sound_menu.Append(wx.ID_ANY, sound_name, kind=wx.ITEM_RADIO)
            self.Bind(wx.EVT_MENU, lambda evt, name=sound_name: self.set_sound(name), item)
            if config.get("sound") == sound_name:
                item.Check()
        menu.AppendSubMenu(sound_menu, "Звук")

        menu.AppendSeparator()
        menu.Append(1, "Выход")
        return menu

    def toggle_auto_switch(self, event):
        global auto_switch_enabled
        auto_switch_enabled = not auto_switch_enabled
        config['auto_switch'] = auto_switch_enabled
        save_config(config)
        # Обновляем вид пункта меню
        # (при следующем открытии меню статус обновится автоматически)

    def set_sound(self, sound_name):
        config['sound'] = sound_name
        save_config(config)
        # Воспроизводим для обратной связи
        play_switch_sound()

    def on_left_click(self, event):
        """Левый клик — ничего не делаем (можно открыть меню)"""
        pass

    def on_exit(self, event):
        wx.CallAfter(self.Destroy)
        wx.Exit()
        # Также завершаем основной цикл
        sys.exit(0)

# ========== 11. Запуск приложения ==========
class PInputApp(wx.App):
    def OnInit(self):
        # Создаём иконку в трее
        self.tray_icon = PInputTrayIcon()
        # Запускаем слушатель клавиатуры в отдельном потоке
        self.listener = KeyboardListener()
        return True

    def OnExit(self):
        # Освобождаем мьютекс при выходе
        if mutex_handle:
            ctypes.windll.kernel32.CloseHandle(mutex_handle)
        return 0

if __name__ == "__main__":
    app = PInputApp(False)
    app.MainLoop()