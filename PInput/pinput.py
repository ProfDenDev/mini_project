# -*- coding: utf-8 -*-
"""
PInput Enhanced - Умный ручной переключатель раскладки для Windows.
"""

import sys
import ctypes
import threading
import time
import json
import os
import winsound

import wx
import wx.adv
from pynput import keyboard, mouse

import win32clipboard
import win32gui
import win32con
import win32api
import win32process

# ==============================================================================
# 1. ЗАЩИТА ОТ ДВОЙНОГО ЗАПУСКА
# ==============================================================================
MUTEX_NAME = "Global\\PInput_Enhanced_Instance_Final"
mutex_handle = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
if ctypes.windll.kernel32.GetLastError() == 183:
    if mutex_handle: ctypes.windll.kernel32.CloseHandle(mutex_handle)
    sys.exit(0)

# ==============================================================================
# 2. НИЗКОУРОВНЕВЫЙ ВВОД И СИСТЕМНЫЕ ПРОВЕРКИ
# ==============================================================================
PUL = ctypes.POINTER(ctypes.c_ulong)


class KeyBdInput(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("dwExtraInfo", PUL)]


class HardwareInput(ctypes.Structure):
    _fields_ = [("uMsg", ctypes.c_ulong), ("wParamL", ctypes.c_short), ("wParamH", ctypes.c_ushort)]


class MouseInput(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("dwExtraInfo", PUL)]


class Input_I(ctypes.Union):
    _fields_ = [("ki", KeyBdInput), ("mi", MouseInput), ("hi", HardwareInput)]


class Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("ii", Input_I)]


def send_backspaces(count):
    inputs = (Input * (count * 2))()
    for i in range(count):
        inputs[i * 2].type = 1
        inputs[i * 2].ii.ki.wVk = win32con.VK_BACK
        inputs[i * 2].ii.ki.dwFlags = 0
        inputs[i * 2 + 1].type = 1
        inputs[i * 2 + 1].ii.ki.wVk = win32con.VK_BACK
        inputs[i * 2 + 1].ii.ki.dwFlags = 0x0002
    ctypes.windll.user32.SendInput(len(inputs), ctypes.byref(inputs), ctypes.sizeof(Input))


def send_unicode_string(text):
    inputs = (Input * (len(text) * 2))()
    for i, char in enumerate(text):
        inputs[i * 2].type = 1
        inputs[i * 2].ii.ki.wVk = 0
        inputs[i * 2].ii.ki.wScan = ord(char)
        inputs[i * 2].ii.ki.dwFlags = 0x0004
        inputs[i * 2 + 1].type = 1
        inputs[i * 2 + 1].ii.ki.wVk = 0
        inputs[i * 2 + 1].ii.ki.wScan = ord(char)
        inputs[i * 2 + 1].ii.ki.dwFlags = 0x0004 | 0x0002
    ctypes.windll.user32.SendInput(len(inputs), ctypes.byref(inputs), ctypes.sizeof(Input))


def wait_for_modifiers_release():
    """Ждет, пока пользователь физически уберет пальцы с модификаторов, чтобы избежать сбоев."""
    while (ctypes.windll.user32.GetAsyncKeyState(16) & 0x8000) or \
            (ctypes.windll.user32.GetAsyncKeyState(17) & 0x8000) or \
            (ctypes.windll.user32.GetAsyncKeyState(18) & 0x8000):
        time.sleep(0.01)


def is_console_window(hwnd):
    """Определяет, является ли активное окно терминалом/консолью."""
    try:
        class_name = win32gui.GetClassName(hwnd)
        return class_name in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "mintty", "PuTTY")
    except:
        return False


def switch_layout(hwnd, layout_code):
    """Переключает язык ОС активного окна."""
    try:
        win32api.PostMessage(hwnd, win32con.WM_INPUTLANGCHANGEREQUEST, 0, layout_code)
        time.sleep(0.05)
    except:
        pass


# ==============================================================================
# 3. НАСТРОЙКИ
# ==============================================================================
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PInput_config.json")
DEFAULT_CONFIG = {
    "sound": "Системный (умолч.)",
    "hotkey_word": "f9",
    "hotkey_selection": "x",
    "lang_mode": "rus"
}
SOUNDS = {"off": None, "Системный (умолч.)": "SystemDefault", "Уведомление": "SystemAsterisk"}


def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
                for key in DEFAULT_CONFIG:
                    if key not in cfg: cfg[key] = DEFAULT_CONFIG[key]
                return cfg
        except:
            pass
    return DEFAULT_CONFIG.copy()


def save_config(config):
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=4)
    except:
        pass


config = load_config()


def play_switch_sound():
    snd = SOUNDS.get(config.get("sound", "Системный (умолч.)"))
    if snd:
        try:
            winsound.PlaySound(snd, winsound.SND_ALIAS | winsound.SND_ASYNC)
        except:
            pass


# ==============================================================================
# 4. СЛОВАРИ И ЛОГИКА ПЕРЕВОДА
# ==============================================================================
ENG = '`1234567890-=qwertyuiop[]asdfghjkl;\'\\zxcvbnm,./~!@#$%^&*()_+QWERTYUIOP{}ASDFGHJKL:"|ZXCVBNM<>?'
RUS = 'ё1234567890-=йцукенгшщзхъфывапролджэ\\ячсмитьбю.Ё!"№;%:?*()_+ЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭ/ЯЧСМИТЬБЮ,'
UKR = '`1234567890-=йцукенгшщзхїфівапролджєґячсмитьбю.~!@#$%^&*()_+ЙЦУКЕНГШЩЗХЇФІВАПРОЛДЖЄҐЯЧСМИТЬБЮ,'

ru_to_en = {RUS[i]: ENG[i] for i in range(len(RUS))}
en_to_ru = {ENG[i]: RUS[i] for i in range(len(ENG))}
uk_to_en = {UKR[i]: ENG[i] for i in range(len(UKR))}
en_to_uk = {ENG[i]: UKR[i] for i in range(len(ENG))}

all_rus = set(RUS)
all_ukr = set(UKR)
all_eng = set(ENG)


def detect_language(text):
    for ch in text:
        if ch in all_rus: return 'ru'
        if ch in all_ukr: return 'uk'
        if ch in all_eng: return 'en'
    return 'en'


def get_current_keyboard_layout(hwnd):
    try:
        thread_id, _ = win32process.GetWindowThreadProcessId(hwnd)
        return win32api.GetKeyboardLayout(thread_id) & 0xFFFF
    except:
        return 0x0409


def determine_translation(text, mode, layout_id):
    source_lang = detect_language(text)
    target_lang = 'en'

    if mode == 'rus':
        target_lang = 'ru' if source_lang == 'en' else 'en'
    elif mode == 'ukr':
        target_lang = 'uk' if source_lang == 'en' else 'en'
    elif mode == 'rus+ukr':
        if layout_id == 0x0422:  # UKR
            if source_lang == 'en':
                target_lang = 'uk'
            elif source_lang == 'uk':
                target_lang = 'ru'
            else:
                target_lang = 'en'
        else:  # RUS/ENG
            if source_lang == 'en':
                target_lang = 'ru'
            elif source_lang == 'ru':
                target_lang = 'uk'
            else:
                target_lang = 'en'

    en_base_text = ""
    for ch in text:
        if ch in ru_to_en:
            en_base_text += ru_to_en[ch]
        elif ch in uk_to_en:
            en_base_text += uk_to_en[ch]
        else:
            en_base_text += ch

    if target_lang == 'en':
        return en_base_text, 0x04090409
    elif target_lang == 'ru':
        return ''.join(en_to_ru.get(ch, ch) for ch in en_base_text), 0x04190419
    elif target_lang == 'uk':
        return ''.join(en_to_uk.get(ch, ch) for ch in en_base_text), 0x04220422


# ==============================================================================
# 5. БУФЕР ОБМЕНА
# ==============================================================================
def backup_clipboard():
    data = {}
    try:
        win32clipboard.OpenClipboard()
        fmt = win32clipboard.EnumClipboardFormats(0)
        while fmt:
            try:
                data[fmt] = win32clipboard.GetClipboardData(fmt)
            except:
                pass
            fmt = win32clipboard.EnumClipboardFormats(fmt)
        win32clipboard.CloseClipboard()
    except:
        pass
    return data


def clear_clipboard():
    """Жесткая очистка буфера, чтобы get_text_only не считывал старые данные."""
    try:
        win32clipboard.OpenClipboard()
        win32clipboard.EmptyClipboard()
        win32clipboard.CloseClipboard()
    except:
        pass


def restore_clipboard(data):
    if not data: return
    try:
        win32clipboard.OpenClipboard()
        win32clipboard.EmptyClipboard()
        for fmt, content in data.items():
            try:
                win32clipboard.SetClipboardData(fmt, content)
            except:
                pass
        win32clipboard.CloseClipboard()
    except:
        pass


def get_text_only():
    try:
        win32clipboard.OpenClipboard()
        data = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        win32clipboard.CloseClipboard()
        return data
    except:
        return ""


def set_text_only(text):
    try:
        win32clipboard.OpenClipboard()
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
        win32clipboard.CloseClipboard()
    except:
        pass


# ==============================================================================
# 6. БУФЕР ВВОДА (ПАМЯТЬ ПРОГРАММЫ)
# ==============================================================================
class InputBuffer:
    def __init__(self):
        self.word = []

    def add_char(self, ch):
        if len(self.word) > 50: self.reset()
        self.word.append(ch)

    def reset(self):
        self.word = []

    def get_text_and_spaces(self):
        word_str = ''.join(self.word)
        spaces = ""
        while word_str and word_str[-1] in (' ', '\t'):
            spaces = word_str[-1] + spaces
            word_str = word_str[:-1]
        return word_str, spaces


input_buffer = InputBuffer()


# ==============================================================================
# 7. ЗАДАЧИ ПЕРЕВОДА
# ==============================================================================
def hybrid_fix_task():
    target_hwnd = win32gui.GetForegroundWindow()
    current_layout = get_current_keyboard_layout(target_hwnd)
    is_console = is_console_window(target_hwnd)

    KeyboardListener.is_translating = True
    wait_for_modifiers_release()  # Ждем отжатия Shift/Ctrl, если они были нажаты

    old_cb = backup_clipboard()

    selected = ""
    # В терминалах выделение не работает корректно, пропускаем Сценарий А
    if not is_console:
        clear_clipboard()
        win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
        time.sleep(0.02)
        win32api.keybd_event(ord('C'), 0, 0, 0)
        time.sleep(0.05)
        win32api.keybd_event(ord('C'), 0, win32con.KEYEVENTF_KEYUP, 0)
        win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
        time.sleep(0.05)
        selected = get_text_only()

    if selected:
        # [СЦЕНАРИЙ А] Текст был выделен
        converted, target_layout_code = determine_translation(selected, config['lang_mode'], current_layout)
        if converted != selected:
            set_text_only(converted)
            time.sleep(0.02)
            switch_layout(target_hwnd, target_layout_code)

            # Вставка
            win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
            time.sleep(0.02)
            win32api.keybd_event(ord('V'), 0, 0, 0)
            time.sleep(0.05)
            win32api.keybd_event(ord('V'), 0, win32con.KEYEVENTF_KEYUP, 0)
            win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
            time.sleep(0.05)
            play_switch_sound()

        restore_clipboard(old_cb)
        input_buffer.reset()

    else:
        # Пытаемся взять слово из памяти
        word_str, trailing_spaces = input_buffer.get_text_and_spaces()

        if len(word_str) > 0:
            # [СЦЕНАРИЙ Б] Слово из памяти
            converted, target_layout_code = determine_translation(word_str, config['lang_mode'], current_layout)
            if converted != word_str:
                total_len = len(word_str) + len(trailing_spaces)
                send_backspaces(total_len)
                time.sleep(0.05)

                switch_layout(target_hwnd, target_layout_code)

                send_unicode_string(converted + trailing_spaces)
                play_switch_sound()

                input_buffer.word = list(converted + trailing_spaces)

            restore_clipboard(old_cb)

        else:
            # [СЦЕНАРИЙ В] Кликнули мышкой в середину слова
            if not is_console:  # В терминалах макрос выделения ломает строку
                win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
                time.sleep(0.02)
                win32api.keybd_event(win32con.VK_LEFT, 0, 0, 0)
                time.sleep(0.02)
                win32api.keybd_event(win32con.VK_LEFT, 0, win32con.KEYEVENTF_KEYUP, 0)
                time.sleep(0.02)

                win32api.keybd_event(win32con.VK_SHIFT, 0, 0, 0)
                time.sleep(0.02)
                win32api.keybd_event(win32con.VK_RIGHT, 0, 0, 0)
                time.sleep(0.02)
                win32api.keybd_event(win32con.VK_RIGHT, 0, win32con.KEYEVENTF_KEYUP, 0)
                time.sleep(0.02)
                win32api.keybd_event(win32con.VK_SHIFT, 0, win32con.KEYEVENTF_KEYUP, 0)
                time.sleep(0.02)

                clear_clipboard()
                win32api.keybd_event(ord('C'), 0, 0, 0)
                time.sleep(0.05)
                win32api.keybd_event(ord('C'), 0, win32con.KEYEVENTF_KEYUP, 0)
                time.sleep(0.02)
                win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
                time.sleep(0.05)

                macro_selected = get_text_only()
                if macro_selected:
                    converted, target_layout_code = determine_translation(macro_selected, config['lang_mode'],
                                                                          current_layout)
                    if converted != macro_selected:
                        set_text_only(converted)
                        time.sleep(0.02)
                        switch_layout(target_hwnd, target_layout_code)

                        win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
                        time.sleep(0.02)
                        win32api.keybd_event(ord('V'), 0, 0, 0)
                        time.sleep(0.05)
                        win32api.keybd_event(ord('V'), 0, win32con.KEYEVENTF_KEYUP, 0)
                        win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
                        time.sleep(0.05)
                        play_switch_sound()

                win32api.keybd_event(win32con.VK_RIGHT, 0, 0, 0)
                time.sleep(0.02)
                win32api.keybd_event(win32con.VK_RIGHT, 0, win32con.KEYEVENTF_KEYUP, 0)

            restore_clipboard(old_cb)
            input_buffer.reset()

    time.sleep(0.1)
    KeyboardListener.is_translating = False


def process_selected_text():
    target_hwnd = win32gui.GetForegroundWindow()
    is_console = is_console_window(target_hwnd)

    if is_console:
        return  # Выделение Ctrl+Shift+X отключено для терминалов (используйте F9)

    KeyboardListener.is_translating = True
    wait_for_modifiers_release()  # Обязательно ждем, пока пользователь отпустит Ctrl и Shift

    old_cb = backup_clipboard()
    clear_clipboard()

    win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
    time.sleep(0.02)
    win32api.keybd_event(ord('C'), 0, 0, 0)
    time.sleep(0.05)
    win32api.keybd_event(ord('C'), 0, win32con.KEYEVENTF_KEYUP, 0)
    win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
    time.sleep(0.05)

    if win32gui.GetForegroundWindow() != target_hwnd:
        restore_clipboard(old_cb)
        KeyboardListener.is_translating = False
        return

    selected = get_text_only()
    if selected:
        current_layout = get_current_keyboard_layout(target_hwnd)
        converted, target_layout_code = determine_translation(selected, config['lang_mode'], current_layout)

        if converted != selected:
            set_text_only(converted)
            time.sleep(0.02)
            switch_layout(target_hwnd, target_layout_code)

            win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
            time.sleep(0.02)
            win32api.keybd_event(ord('V'), 0, 0, 0)
            time.sleep(0.05)
            win32api.keybd_event(ord('V'), 0, win32con.KEYEVENTF_KEYUP, 0)
            win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
            time.sleep(0.05)
            play_switch_sound()

    restore_clipboard(old_cb)
    time.sleep(0.1)
    KeyboardListener.is_translating = False


# ==============================================================================
# 8. ГЛОБАЛЬНЫЙ ХУК
# ==============================================================================
class KeyboardListener:
    is_translating = False
    pressed_keys = set()
    last_hwnd = 0

    def __init__(self):
        self.listener = None
        self.mouse_listener = None
        self.hk_word = "f9"
        self.hk_sel = "X"
        self.load_hotkeys()
        self.start()

    def load_hotkeys(self):
        self.hk_word = config.get("hotkey_word", "f9").lower()
        self.hk_sel = config.get("hotkey_selection", "x").upper()

    def on_click(self, x, y, button, pressed):
        if pressed: input_buffer.reset()

    def on_press(self, key):
        if KeyboardListener.is_translating: return

        current_hwnd = win32gui.GetForegroundWindow()
        if current_hwnd != self.last_hwnd:
            input_buffer.reset()
            self.pressed_keys.clear()
            self.last_hwnd = current_hwnd

        try:
            if hasattr(key, 'vk') and key.vk:
                self.pressed_keys.add(key.vk)
            elif hasattr(key, 'value') and hasattr(key.value, 'vk'):
                self.pressed_keys.add(key.value.vk)
        except:
            pass

        if 91 in self.pressed_keys or 92 in self.pressed_keys:
            return

        is_ctrl = (17 in self.pressed_keys or 162 in self.pressed_keys or 163 in self.pressed_keys)
        is_shift = (16 in self.pressed_keys or 160 in self.pressed_keys or 161 in self.pressed_keys)

        is_sel_letter = hasattr(key, 'char') and key.char and key.char.upper() == self.hk_sel

        # 1. Жесткое выделение (Ctrl+Shift+X)
        if is_ctrl and is_shift and is_sel_letter:
            input_buffer.reset()
            threading.Thread(target=process_selected_text, daemon=True).start()
            return

        # 2. Карусель (Считываем кнопку из JSON)
        is_word_key = False
        try:
            if hasattr(key, 'name') and key.name == self.hk_word:
                is_word_key = True
            elif hasattr(key, 'char') and key.char and key.char.lower() == self.hk_word:
                is_word_key = True
            elif hasattr(key, 'vk') and key.vk == 145 and self.hk_word == "scroll_lock":
                is_word_key = True
        except:
            pass

        if is_word_key:
            if self.hk_word == "scroll_lock" or (hasattr(key, 'name') and key.name == "scroll_lock"):
                if ctypes.windll.user32.GetKeyState(0x91) & 1:
                    win32api.keybd_event(0x91, 0, 0, 0)
                    win32api.keybd_event(0x91, 0, win32con.KEYEVENTF_KEYUP, 0)

            threading.Thread(target=hybrid_fix_task, daemon=True).start()
            return

        # СБОР БУКВ
        if hasattr(key, 'char') and key.char is not None:
            ch = key.char
            if ch.isalpha():
                if input_buffer.word and input_buffer.word[-1] in (' ', '\t'):
                    input_buffer.reset()
                input_buffer.add_char(ch)
            else:
                input_buffer.reset()
        elif key in (keyboard.Key.space, keyboard.Key.tab):
            if input_buffer.word:
                input_buffer.add_char(' ' if key == keyboard.Key.space else '\t')
        elif key == keyboard.Key.enter:
            input_buffer.reset()
        elif key == keyboard.Key.backspace:
            if input_buffer.word: input_buffer.word.pop()
        else:
            if key not in (
            keyboard.Key.ctrl_l, keyboard.Key.ctrl_r, keyboard.Key.shift, keyboard.Key.shift_r, keyboard.Key.alt_l,
            keyboard.Key.alt_r):
                input_buffer.reset()

    def on_release(self, key):
        try:
            if hasattr(key, 'vk') and key.vk:
                self.pressed_keys.discard(key.vk)
            elif hasattr(key, 'value') and hasattr(key.value, 'vk'):
                self.pressed_keys.discard(key.value.vk)
        except:
            pass

    def start(self):
        self.listener = keyboard.Listener(on_press=self.on_press, on_release=self.on_release)
        self.listener.daemon = True
        self.listener.start()
        self.mouse_listener = mouse.Listener(on_click=self.on_click)
        self.mouse_listener.daemon = True
        self.mouse_listener.start()


# ==============================================================================
# 9. GUI: ИКОНКА В СИСТЕМНОМ ТРЕЕ
# ==============================================================================
class PInputTrayIcon(wx.adv.TaskBarIcon):
    def __init__(self):
        super(PInputTrayIcon, self).__init__()
        self.set_icon()
        self.Bind(wx.adv.EVT_TASKBAR_LEFT_DOWN, self.on_left_click)

    def set_icon(self):
        bmp = wx.Bitmap(16, 16)
        dc = wx.MemoryDC(bmp)
        if hasattr(dc, "SetGraphicsContext"):
            gc = dc.GetGraphicsContext()
            if gc: gc.SetAntialiasMode(wx.ANTIALIAS_NONE)

        dc.SetBackground(wx.Brush(wx.Colour(240, 240, 240)))
        dc.Clear()
        dc.SetPen(wx.Pen(wx.Colour(40, 50, 70), 1))
        dc.SetBrush(wx.Brush(wx.Colour(40, 150, 250)))
        dc.DrawRoundedRectangle(0, 0, 16, 16, 2)

        font = wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD, False, "Arial")
        dc.SetFont(font)
        dc.SetTextForeground(wx.Colour(255, 255, 255))
        dc.DrawText("P", 4, 2)
        dc.SelectObject(wx.NullBitmap)

        icon = wx.Icon()
        icon.CopyFromBitmap(bmp)
        self.SetIcon(icon, "PInput Enhanced")

    def CreatePopupMenu(self):
        menu = wx.Menu()
        hk_word = config.get("hotkey_word", "f9").upper()
        hk_sel = config.get("hotkey_selection", "x").upper()

        item1 = menu.Append(wx.ID_ANY, f"[Слово/Выделение/Курсор]: {hk_word}")
        item1.Enable(False)
        item2 = menu.Append(wx.ID_ANY, f"[Только Выделение]: Ctrl + Shift + {hk_sel}")
        item2.Enable(False)
        item3 = menu.Append(wx.ID_ANY, "[БАЙПАС/Пропуск]: Зажать Win")
        item3.Enable(False)
        menu.AppendSeparator()

        lang_menu = wx.Menu()
        modes = {"rus": "Только Русский (EN ↔ RU)",
                 "ukr": "Только Украинский (EN ↔ UK)",
                 "rus+ukr": "Русский + Украинский"}
        for mode_key, mode_name in modes.items():
            item = lang_menu.Append(wx.ID_ANY, mode_name, kind=wx.ITEM_RADIO)
            self.Bind(wx.EVT_MENU, lambda evt, k=mode_key: self.set_lang_mode(k), item)
            if config.get("lang_mode") == mode_key: item.Check()
        menu.AppendSubMenu(lang_menu, "Языки перевода")

        sound_menu = wx.Menu()
        for snd in SOUNDS:
            item = sound_menu.Append(wx.ID_ANY, snd, kind=wx.ITEM_RADIO)
            self.Bind(wx.EVT_MENU, lambda evt, name=snd: self.set_sound(name), item)
            if config.get("sound") == snd: item.Check()
        menu.AppendSubMenu(sound_menu, "Звук")

        menu.AppendSeparator()
        menu.Append(3, "Настройки клавиш (открыть файл)")
        self.Bind(wx.EVT_MENU, self.open_settings, id=3)

        menu.AppendSeparator()
        menu.Append(1, "Выход")
        self.Bind(wx.EVT_MENU, self.on_exit, id=1)
        return menu

    def set_lang_mode(self, mode_key):
        config['lang_mode'] = mode_key
        save_config(config)

    def set_sound(self, snd):
        config['sound'] = snd
        save_config(config)
        play_switch_sound()

    def open_settings(self, event):
        save_config(config)
        try:
            os.startfile(CONFIG_FILE)
        except:
            pass

    def on_left_click(self, event):
        pass

    def on_exit(self, event):
        wx.CallAfter(self.Destroy)
        wx.Exit()
        sys.exit(0)


# ==============================================================================
# 10. ТОЧКА ВХОДА WXPYTHON
# ==============================================================================
class PInputApp(wx.App):
    def OnInit(self):
        self.tray_icon = PInputTrayIcon()
        self.listener = KeyboardListener()
        return True

    def OnExit(self):
        if mutex_handle: ctypes.windll.kernel32.CloseHandle(mutex_handle)
        return 0


if __name__ == "__main__":
    app = PInputApp(False)
    app.MainLoop()