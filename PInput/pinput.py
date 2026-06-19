"""
PInput Enhanced - аналог Punto Switcher для Windows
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

# ========== 1. Проверка мьютекса ==========
MUTEX_NAME = "Global\\PInput_Enhanced_Instance_{F7A8B4C1-2D3E-4F5A-9B6C-7D8E9F0A1B2C}"
mutex_handle = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
if ctypes.windll.kernel32.GetLastError() == 183:
    if mutex_handle: ctypes.windll.kernel32.CloseHandle(mutex_handle)
    sys.exit(0)

# ========== 2. НАДЕЖНЫЙ ВВОД (SendInput) ==========
# Структуры C++ для прямой работы с ядром Windows (без багов с кодировкой)
PUL = ctypes.POINTER(ctypes.c_ulong)

class KeyBdInput(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort),
                ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", PUL)]

class HardwareInput(ctypes.Structure):
    _fields_ = [("uMsg", ctypes.c_ulong),
                ("wParamL", ctypes.c_short),
                ("wParamH", ctypes.c_ushort)]

class MouseInput(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long),
                ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", PUL)]

class Input_I(ctypes.Union):
    _fields_ = [("ki", KeyBdInput),
                ("mi", MouseInput),
                ("hi", HardwareInput)]

class Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong),
                ("ii", Input_I)]

def send_backspaces(count):
    """Мгновенно стирает текст без задержек"""
    inputs = (Input * (count * 2))()
    for i in range(count):
        inputs[i*2].type = 1
        inputs[i*2].ii.ki.wVk = win32con.VK_BACK
        inputs[i*2].ii.ki.dwFlags = 0

        inputs[i*2+1].type = 1
        inputs[i*2+1].ii.ki.wVk = win32con.VK_BACK
        inputs[i*2+1].ii.ki.dwFlags = 0x0002 # KEYUP
    ctypes.windll.user32.SendInput(len(inputs), ctypes.byref(inputs), ctypes.sizeof(Input))

def send_unicode_string(text):
    """Надежная печать юникода (никаких кракозябр)"""
    inputs = (Input * (len(text) * 2))()
    for i, char in enumerate(text):
        inputs[i*2].type = 1
        inputs[i*2].ii.ki.wVk = 0
        inputs[i*2].ii.ki.wScan = ord(char)
        inputs[i*2].ii.ki.dwFlags = 0x0004 # KEYEVENTF_UNICODE

        inputs[i*2+1].type = 1
        inputs[i*2+1].ii.ki.wVk = 0
        inputs[i*2+1].ii.ki.wScan = ord(char)
        inputs[i*2+1].ii.ki.dwFlags = 0x0004 | 0x0002 # KEYUP
    ctypes.windll.user32.SendInput(len(inputs), ctypes.byref(inputs), ctypes.sizeof(Input))


# ========== 3. Конфигурация ==========
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PInput_config.json")
DEFAULT_CONFIG = {"sound": "Системный (умолч.)", "auto_switch": True}
SOUNDS = {"off": None, "Системный (умолч.)": "SystemDefault", "Уведомление": "SystemAsterisk"}

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f: return json.load(f)
        except: pass
    return DEFAULT_CONFIG.copy()

def save_config(config):
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f: json.dump(config, f)
    except: pass

config = load_config()
auto_switch_enabled = config.get("auto_switch", True)

def play_switch_sound():
    snd = SOUNDS.get(config.get("sound", "Системный (умолч.)"))
    if snd:
        try: winsound.PlaySound(snd, winsound.SND_ALIAS | winsound.SND_ASYNC)
        except: pass

# ========== 4. Словари ==========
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

def convert_text(text, from_lang, to_lang):
    if from_lang == 'ru' and to_lang == 'en': return ''.join(ru_to_en.get(ch, ch) for ch in text)
    elif from_lang == 'en' and to_lang == 'ru': return ''.join(en_to_ru.get(ch, ch) for ch in text)
    elif from_lang == 'uk' and to_lang == 'en': return ''.join(uk_to_en.get(ch, ch) for ch in text)
    elif from_lang == 'en' and to_lang == 'uk': return ''.join(en_to_uk.get(ch, ch) for ch in text)
    return text

def is_password_field(hwnd):
    try:
        class_name = win32gui.GetClassName(hwnd)
        if class_name in ("Edit", "RichEdit20W", "WindowsForms10.EDIT.app.0...."):
            return (win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE) & win32con.ES_PASSWORD) != 0
    except: pass
    return False

# ========== 5. Буфер обмена ==========
def get_clipboard_text():
    try:
        win32clipboard.OpenClipboard()
        data = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        win32clipboard.CloseClipboard()
        return data
    except: return ""

def set_clipboard_text(text):
    try:
        win32clipboard.OpenClipboard()
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
        win32clipboard.CloseClipboard()
    except: pass

def replace_selected_text(new_text):
    old_clipboard = get_clipboard_text()
    set_clipboard_text(new_text)
    time.sleep(0.02)
    win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
    win32api.keybd_event(ord('V'), 0, 0, 0)
    time.sleep(0.05)
    win32api.keybd_event(ord('V'), 0, win32con.KEYEVENTF_KEYUP, 0)
    win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
    time.sleep(0.05)
    set_clipboard_text(old_clipboard)


# ========== 6. Буфер ввода ==========
class InputBuffer:
    def __init__(self):
        self.word = []

    def add_char(self, ch):
        if len(self.word) > 50: self.reset()
        self.word.append(ch)

    def reset(self):
        self.word = []

    def get_text_and_spaces(self):
        """Разделяет буфер на само слово и прилипшие пробелы/табы"""
        word_str = ''.join(self.word)
        spaces = ""
        while word_str and word_str[-1] in (' ', '\t'):
            spaces = word_str[-1] + spaces
            word_str = word_str[:-1]
        return word_str, spaces


input_buffer = InputBuffer()


# ========== 7. Задачи перевода ==========
def hybrid_fix_task():
    """Трехступенчатая логика: Выделение -> Память -> Макрос для слова по центру"""
    target_hwnd = win32gui.GetForegroundWindow()
    current_layout = get_current_keyboard_layout(target_hwnd)
    KeyboardListener.ignore_until = time.time() + 1.0

    old_cb = backup_clipboard()
    set_text_only("")

    # 1. Пытаемся скопировать текущее выделение (Сценарий А)
    win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
    time.sleep(0.02)
    win32api.keybd_event(win32con.VK_INSERT, 0, 0, 0)
    time.sleep(0.05)
    win32api.keybd_event(win32con.VK_INSERT, 0, win32con.KEYEVENTF_KEYUP, 0)
    win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
    time.sleep(0.05)

    selected = get_text_only()

    if selected:
        # [СЦЕНАРИЙ А] Текст был выделен
        converted, target_layout_code = determine_translation(selected, config['lang_mode'], current_layout)
        if converted != selected:
            set_text_only(converted)
            time.sleep(0.02)
            try:
                win32api.PostMessage(target_hwnd, win32con.WM_INPUTLANGCHANGEREQUEST, 0,
                                     target_layout_code); time.sleep(0.05)
            except:
                pass

            win32api.keybd_event(win32con.VK_SHIFT, 0, 0, 0)
            time.sleep(0.02)
            win32api.keybd_event(win32con.VK_INSERT, 0, 0, 0)
            time.sleep(0.05)
            win32api.keybd_event(win32con.VK_INSERT, 0, win32con.KEYEVENTF_KEYUP, 0)
            win32api.keybd_event(win32con.VK_SHIFT, 0, win32con.KEYEVENTF_KEYUP, 0)
            time.sleep(0.05)
            play_switch_sound()
        restore_clipboard(old_cb)
    else:
        # Пытаемся взять слово из памяти (Сценарий Б)
        word_str, trailing_spaces = input_buffer.get_text_and_spaces()

        if len(word_str) > 0:
            # [СЦЕНАРИЙ Б] Пользователь только что набрал текст
            converted, target_layout_code = determine_translation(word_str, config['lang_mode'], current_layout)
            if converted != word_str:
                total_len = len(word_str) + len(trailing_spaces)
                send_backspaces(total_len)
                time.sleep(0.02)
                try:
                    win32api.PostMessage(target_hwnd, win32con.WM_INPUTLANGCHANGEREQUEST, 0,
                                         target_layout_code); time.sleep(0.05)
                except:
                    pass

                send_unicode_string(converted + trailing_spaces)
                play_switch_sound()
                input_buffer.word = list(converted + trailing_spaces)
            restore_clipboard(old_cb)
        else:
            # [СЦЕНАРИЙ В] Память пуста (Кликнули мышкой в середину слова)
            # Включаем слепой макрос выделения текущего слова: Ctrl+Left -> Ctrl+Shift+Right
            win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)  # Зажали Ctrl
            time.sleep(0.02)

            win32api.keybd_event(win32con.VK_LEFT, 0, 0, 0)  # Прыжок в начало
            time.sleep(0.02)
            win32api.keybd_event(win32con.VK_LEFT, 0, win32con.KEYEVENTF_KEYUP, 0)
            time.sleep(0.02)

            win32api.keybd_event(win32con.VK_SHIFT, 0, 0, 0)  # Зажали Shift
            time.sleep(0.02)
            win32api.keybd_event(win32con.VK_RIGHT, 0, 0, 0)  # Выделение до конца
            time.sleep(0.02)
            win32api.keybd_event(win32con.VK_RIGHT, 0, win32con.KEYEVENTF_KEYUP, 0)
            time.sleep(0.02)
            win32api.keybd_event(win32con.VK_SHIFT, 0, win32con.KEYEVENTF_KEYUP, 0)  # Отпустили Shift
            time.sleep(0.02)

            # Копируем (Ctrl всё ещё зажат)
            win32api.keybd_event(win32con.VK_INSERT, 0, 0, 0)
            time.sleep(0.05)
            win32api.keybd_event(win32con.VK_INSERT, 0, win32con.KEYEVENTF_KEYUP, 0)
            time.sleep(0.02)

            win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)  # Отпустили Ctrl
            time.sleep(0.05)

            macro_selected = get_text_only()
            if macro_selected:
                converted, target_layout_code = determine_translation(macro_selected, config['lang_mode'],
                                                                      current_layout)
                if converted != macro_selected:
                    set_text_only(converted)
                    time.sleep(0.02)
                    try:
                        win32api.PostMessage(target_hwnd, win32con.WM_INPUTLANGCHANGEREQUEST, 0,
                                             target_layout_code); time.sleep(0.05)
                    except:
                        pass

                    # Вставляем переведенное
                    win32api.keybd_event(win32con.VK_SHIFT, 0, 0, 0)
                    time.sleep(0.02)
                    win32api.keybd_event(win32con.VK_INSERT, 0, 0, 0)
                    time.sleep(0.05)
                    win32api.keybd_event(win32con.VK_INSERT, 0, win32con.KEYEVENTF_KEYUP, 0)
                    win32api.keybd_event(win32con.VK_SHIFT, 0, win32con.KEYEVENTF_KEYUP, 0)
                    time.sleep(0.05)
                    play_switch_sound()

            # Нажимаем "Стрелка вправо", чтобы снять выделение и оставить курсор за словом
            win32api.keybd_event(win32con.VK_RIGHT, 0, 0, 0)
            time.sleep(0.02)
            win32api.keybd_event(win32con.VK_RIGHT, 0, win32con.KEYEVENTF_KEYUP, 0)

            restore_clipboard(old_cb)

    input_buffer.reset()
    KeyboardListener.ignore_until = time.time() + 0.05


def process_selected_text():
    target_hwnd = win32gui.GetForegroundWindow()
    KeyboardListener.ignore_until = time.time() + 1.0

    old_cb = backup_clipboard()
    set_text_only("")

    win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
    time.sleep(0.02)
    win32api.keybd_event(win32con.VK_INSERT, 0, 0, 0)
    time.sleep(0.05)
    win32api.keybd_event(win32con.VK_INSERT, 0, win32con.KEYEVENTF_KEYUP, 0)
    win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
    time.sleep(0.05)

    if win32gui.GetForegroundWindow() != target_hwnd:
        restore_clipboard(old_cb)
        KeyboardListener.ignore_until = time.time()
        return

    selected = get_text_only()
    if selected:
        current_layout = get_current_keyboard_layout(target_hwnd)
        converted, target_layout_code = determine_translation(selected, config['lang_mode'], current_layout)

        if converted != selected:
            set_text_only(converted)
            time.sleep(0.02)
            try:
                win32api.PostMessage(target_hwnd, win32con.WM_INPUTLANGCHANGEREQUEST, 0,
                                     target_layout_code); time.sleep(0.05)
            except:
                pass

            win32api.keybd_event(win32con.VK_SHIFT, 0, 0, 0)
            time.sleep(0.02)
            win32api.keybd_event(win32con.VK_INSERT, 0, 0, 0)
            time.sleep(0.05)
            win32api.keybd_event(win32con.VK_INSERT, 0, win32con.KEYEVENTF_KEYUP, 0)
            win32api.keybd_event(win32con.VK_SHIFT, 0, win32con.KEYEVENTF_KEYUP, 0)
            time.sleep(0.05)
            play_switch_sound()

    restore_clipboard(old_cb)
    KeyboardListener.ignore_until = time.time() + 0.05


# ========== 8. Глобальный хук ==========
class KeyboardListener:
    ignore_until = 0
    pressed_keys = set()
    last_hwnd = 0

    def __init__(self):
        self.listener = None
        self.mouse_listener = None
        self.hk_sel = "X"
        self.load_hotkeys()
        self.start()

    def load_hotkeys(self):
        self.hk_sel = config.get("hotkey_selection", "x").upper()

    def on_click(self, x, y, button, pressed):
        if pressed: input_buffer.reset()

    def on_press(self, key):
        if time.time() < KeyboardListener.ignore_until: return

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
        is_alt = (18 in self.pressed_keys or 164 in self.pressed_keys or 165 in self.pressed_keys)

        is_sel_letter = hasattr(key, 'char') and key.char and key.char.upper() == self.hk_sel

        is_backslash = False
        try:
            if hasattr(key, 'vk') and key.vk == 220:
                is_backslash = True
            elif hasattr(key, 'char') and key.char == '\\':
                is_backslash = True
        except:
            pass

        if is_ctrl and is_shift and is_sel_letter:
            input_buffer.reset()
            threading.Thread(target=process_selected_text, daemon=True).start()
            return

        is_scroll_lock = hasattr(key, 'name') and key.name == "scroll_lock"
        if (is_alt and is_backslash) or is_scroll_lock:
            if is_scroll_lock:
                if ctypes.windll.user32.GetKeyState(0x91) & 1:
                    win32api.keybd_event(0x91, 0, 0, 0)
                    win32api.keybd_event(0x91, 0, win32con.KEYEVENTF_KEYUP, 0)
            threading.Thread(target=hybrid_fix_task, daemon=True).start()
            return

        # СБОР БУКВ С УЧЕТОМ ПРОБЕЛОВ
        if hasattr(key, 'char') and key.char is not None:
            ch = key.char
            if ch.isalpha():
                # Если перед буквой был пробел - значит началось новое слово. Сбрасываем старое.
                if input_buffer.word and input_buffer.word[-1] in (' ', '\t'):
                    input_buffer.reset()
                input_buffer.add_char(ch)
            else:
                # Точки, запятые и т.д. сбрасывают слово
                input_buffer.reset()
        elif key in (keyboard.Key.space, keyboard.Key.tab):
            # Пробелы и табы ПРОСТО ДОБАВЛЯЕМ (не сбрасываем)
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


# ========== 9. GUI ==========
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
        auto_item = menu.Append(2, "Автоматическое переключение", kind=wx.ITEM_CHECK)
        auto_item.Check(auto_switch_enabled)
        self.Bind(wx.EVT_MENU, self.toggle_auto_switch, auto_item)

        sound_menu = wx.Menu()
        for snd in SOUNDS:
            item = sound_menu.Append(wx.ID_ANY, snd, kind=wx.ITEM_RADIO)
            self.Bind(wx.EVT_MENU, lambda evt, name=snd: self.set_sound(name), item)
            if config.get("sound") == snd: item.Check()
        menu.AppendSubMenu(sound_menu, "Звук")

        menu.AppendSeparator()
        menu.Append(1, "Выход")
        self.Bind(wx.EVT_MENU, self.on_exit, id=1)
        return menu

    def toggle_auto_switch(self, event):
        global auto_switch_enabled
        auto_switch_enabled = not auto_switch_enabled
        config['auto_switch'] = auto_switch_enabled
        save_config(config)

    def set_sound(self, snd):
        config['sound'] = snd
        save_config(config)
        play_switch_sound()

    def on_left_click(self, event): pass

    def on_exit(self, event):
        wx.CallAfter(self.Destroy)
        wx.Exit()
        sys.exit(0)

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