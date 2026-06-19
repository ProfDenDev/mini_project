
"""
Punto Switcher - Автоматическая смена раскладки клавиатуры
Программа отслеживает нажатия клавиш и при нажатии определенной комбинации
(по умолчанию Pause/Break) переключает раскладку последнего слова или выделенного текста.

Установка зависимостей:
    pip install pynput pyperclip keyboard

Использование:
    python pinput_switcher.py

Горячие клавиши:
    Pause/Break - Переключить раскладку последнего слова
    Ctrl + Shift + U - Переключить раскладку выделенного текста
    Ctrl + Shift + P - Переключить раскладку буфера обмена
"""

import time
import threading
from collections import deque
from pynput import keyboard
from pynput.keyboard import Key, Controller, Listener
import pyperclip

# ═══════════════════════════════════════════════════════════════════════════════
# КОНФИГУРАЦИЯ
# ═══════════════════════════════════════════════════════════════════════════════

CONFIG = {
    'hotkey_switch_last': 'pause',           # Клавиша для переключения последнего слова
    'hotkey_switch_selected': '<ctrl>+<shift>+u',  # Переключить выделенный текст
    'hotkey_switch_clipboard': '<ctrl>+<shift>+p', # Переключить буфер обмена
    'auto_switch': False,                    # Автоматическое переключение (экспериментально)
    'sound_enabled': True,                   # Звуковой сигнал при переключении
    'show_notification': True,               # Показывать уведомление
}

# ═══════════════════════════════════════════════════════════════════════════════
# РАСКЛАДКИ КЛАВИАТУРЫ
# ═══════════════════════════════════════════════════════════════════════════════

# Русская раскладка (Windows)
RU_LAYOUT = {
    'q': 'й', 'w': 'ц', 'e': 'у', 'r': 'к', 't': 'е', 'y': 'н', 'u': 'г',
    'i': 'ш', 'o': 'щ', 'p': 'з', '[': 'х', ']': 'ъ', 'a': 'ф', 's': 'ы',
    'd': 'в', 'f': 'а', 'g': 'п', 'h': 'р', 'j': 'о', 'k': 'л', 'l': 'д',
    ';': 'ж', "'": 'э', 'z': 'я', 'x': 'ч', 'c': 'с', 'v': 'м', 'b': 'и',
    'n': 'т', 'm': 'ь', ',': 'б', '.': 'ю', '/': '.', '`': 'ё', 'Q': 'Й',
    'W': 'Ц', 'E': 'У', 'R': 'К', 'T': 'Е', 'Y': 'Н', 'U': 'Г', 'I': 'Ш',
    'O': 'Щ', 'P': 'З', '{': 'Х', '}': 'Ъ', 'A': 'Ф', 'S': 'Ы', 'D': 'В',
    'F': 'А', 'G': 'П', 'H': 'Р', 'J': 'О', 'K': 'Л', 'L': 'Д', ':': 'Ж',
    '"': 'Э', 'Z': 'Я', 'X': 'Ч', 'C': 'С', 'V': 'М', 'B': 'И', 'N': 'Т',
    'M': 'Ь', '<': 'Б', '>': 'Ю', '?': ',', '~': 'Ё', '@': '"', '#': '№',
    '$': ';', '^': ':', '&': '?', '|': '/', '*': '(', '(': ')', ')': '(',
    '_': '_', '+': '+', '-': '-', '=': '=', '\': '\',
}

# Английская раскладка (обратное отображение)
EN_LAYOUT = {v: k for k, v in RU_LAYOUT.items()}

# Объединенная таблица для переключения
SWITCH_TABLE = {**RU_LAYOUT, **EN_LAYOUT}

# ═══════════════════════════════════════════════════════════════════════════════
# КЛАСС PUNTO SWITCHER
# ═══════════════════════════════════════════════════════════════════════════════

class PInput:
    def __init__(self):
        self.controller = Controller()
        self.typed_buffer = deque(maxlen=100)  # Буфер набранных символов
        self.current_word = []
        self.listener = None
        self.running = False
        self.shift_pressed = False
        self.caps_lock = False

    def _play_sound(self):
        """Воспроизвести звук переключения"""
        if CONFIG['sound_enabled']:
            try:
                import winsound
                winsound.MessageBeep(winsound.MB_OK)
            except ImportError:
                # Linux/Mac - используем print bell
                print('\a', end='')

    def _show_notification(self, text):
        """Показать уведомление о переключении"""
        if CONFIG['show_notification']:
            print(f"[Punto Switcher] Переключено: {text}")

    def _is_russian_char(self, char):
        """Проверить, является ли символ русским"""
        if not char:
            return False
        return '\u0400' <= char <= '\u04FF' or char in 'ёЁ'

    def _is_english_char(self, char):
        """Проверить, является ли символ английским"""
        if not char:
            return False
        return char.isascii() and char.isalpha()

    def _detect_layout(self, text):
        """Определить раскладку текста"""
        ru_count = sum(1 for c in text if self._is_russian_char(c))
        en_count = sum(1 for c in text if self._is_english_char(c))

        if ru_count > en_count:
            return 'ru'
        elif en_count > ru_count:
            return 'en'
        return 'unknown'

    def _switch_text(self, text):
        """Переключить раскладку текста"""
        result = []
        for char in text:
            if char in SWITCH_TABLE:
                result.append(SWITCH_TABLE[char])
            else:
                result.append(char)
        return ''.join(result)

    def _get_last_word(self):
        """Получить последнее набранное слово из буфера"""
        if not self.current_word:
            return ''
        return ''.join(self.current_word)

    def _clear_current_word(self):
        """Очистить текущее слово"""
        self.current_word = []

    def _delete_word(self, word):
        """Удалить слово (имитация нажатий Backspace)"""
        for _ in range(len(word)):
            self.controller.press(Key.backspace)
            self.controller.release(Key.backspace)
            time.sleep(0.01)

    def _type_text(self, text):
        """Набрать текст"""
        for char in text:
            self.controller.type(char)
            time.sleep(0.01)

    def switch_last_word(self):
        """Переключить раскладку последнего слова"""
        word = self._get_last_word()
        if not word:
            self._show_notification("Нет слова для переключения")
            return

        switched = self._switch_text(word)
        if switched == word:
            self._show_notification("Текст уже в правильной раскладке")
            return

        # Удаляем старое слово и вводим новое
        self._delete_word(word)
        self._type_text(switched)

        self._clear_current_word()
        self._show_notification(f"{word} -> {switched}")
        self._play_sound()

    def switch_selected_text(self):
        """Переключить раскладку выделенного текста"""
        # Копируем выделенный текст
        self.controller.press(Key.ctrl)
        self.controller.press('c')
        self.controller.release('c')
        self.controller.release(Key.ctrl)
        time.sleep(0.1)

        text = pyperclip.paste()
        if not text:
            self._show_notification("Нет выделенного текста")
            return

        switched = self._switch_text(text)
        if switched == text:
            self._show_notification("Текст уже в правильной раскладке")
            return

        # Вставляем переключенный текст
        pyperclip.copy(switched)
        time.sleep(0.05)

        self.controller.press(Key.ctrl)
        self.controller.press('v')
        self.controller.release('v')
        self.controller.release(Key.ctrl)

        # Восстанавливаем оригинальный буфер
        time.sleep(0.1)
        pyperclip.copy(text)

        self._show_notification(f"Выделенный текст переключен")
        self._play_sound()

    def switch_clipboard(self):
        """Переключить раскладку текста в буфере обмена"""
        text = pyperclip.paste()
        if not text:
            self._show_notification("Буфер обмена пуст")
            return

        switched = self._switch_text(text)
        if switched == text:
            self._show_notification("Текст уже в правильной раскладке")
            return

        pyperclip.copy(switched)
        self._show_notification(f"Буфер обмена переключен")
        self._play_sound()

    def on_press(self, key):
        """Обработчик нажатия клавиши"""
        try:
            # Проверяем горячие клавиши
            if key == Key.pause:
                self.switch_last_word()
                return False  # Предотвращаем дальнейшую обработку

            # Обработка обычных клавиш для буфера
            if hasattr(key, 'char') and key.char:
                char = key.char

                # Если нажат Shift, меняем регистр
                if self.shift_pressed:
                    char = char.upper() if char.islower() else char.lower()

                self.current_word.append(char)
                self.typed_buffer.append(char)

            elif key == Key.space or key == Key.enter:
                # Конец слова - сохраняем в историю и начинаем новое
                self.current_word = []

            elif key == Key.backspace:
                # Удаление - убираем последний символ
                if self.current_word:
                    self.current_word.pop()

            elif key == Key.shift or key == Key.shift_r:
                self.shift_pressed = True

        except Exception as e:
            print(f"Ошибка: {e}")

    def on_release(self, key):
        """Обработчик отпускания клавиши"""
        if key == Key.shift or key == Key.shift_r:
            self.shift_pressed = False

        # Выход по Escape
        if key == Key.esc:
            self.stop()
            return False

    def start(self):
        """Запустить Punto Switcher"""
        self.running = True
        print("╔══════════════════════════════════════════════════════════════╗")
        print("║                    Punto Switcher v1.0                        ║")
        print("╠══════════════════════════════════════════════════════════════╣")
        print("║  Pause/Break    - Переключить последнее слово               ║")
        print("║  Ctrl+Shift+U   - Переключить выделенный текст              ║")
        print("║  Ctrl+Shift+P   - Переключить текст в буфере обмена         ║")
        print("║  Escape         - Выход                                     ║")
        print("╚══════════════════════════════════════════════════════════════╝")
        print("\nPunto Switcher запущен. Нажмите Pause для переключения раскладки.")

        # Запускаем глобальный слушатель клавиш
        with Listener(on_press=self.on_press, on_release=self.on_release) as listener:
            self.listener = listener
            listener.join()

    def stop(self):
        """Остановить Punto Switcher"""
        self.running = False
        print("\nPunto Switcher остановлен.")

# ═══════════════════════════════════════════════════════════════════════════════
# АЛЬТЕРНАТИВНАЯ РЕАЛИЗАЦИЯ С ИСПОЛЬЗОВАНИЕМ KEYBOARD (более надежная)
# ═══════════════════════════════════════════════════════════════════════════════

class PInputKeyboard:
    """Альтернативная реализация с использованием библиотеки keyboard"""

    def __init__(self):
        self.current_word = []
        self.controller = Controller()

    def _switch_text(self, text):
        """Переключить раскладку текста"""
        result = []
        for char in text:
            if char in SWITCH_TABLE:
                result.append(SWITCH_TABLE[char])
            else:
                result.append(char)
        return ''.join(result)

    def _delete_and_type(self, old_text, new_text):
        """Удалить старый текст и набрать новый"""
        import keyboard as kb

        # Удаляем старый текст
        kb.send('backspace', do_press=True, do_release=True)
        for _ in range(len(old_text)):
            kb.send('backspace')
            time.sleep(0.01)

        # Набираем новый текст
        kb.write(new_text, delay=0.01)

    def switch_last_word(self):
        """Переключить последнее слово"""
        if not self.current_word:
            print("[Punto] Нет слова для переключения")
            return

        word = ''.join(self.current_word)
        switched = self._switch_text(word)

        if switched == word:
            print("[Punto] Текст уже в правильной раскладке")
            return

        self._delete_and_type(word, switched)
        self.current_word = list(switched)

        print(f"[Punto] {word} -> {switched}")

    def on_key_event(self, event):
        """Обработчик событий клавиатуры"""
        if event.event_type == 'down':
            if event.name == 'pause':
                self.switch_last_word()
                return False

            # Добавляем символ в текущее слово
            if len(event.name) == 1 and event.name.isprintable():
                self.current_word.append(event.name)
            elif event.name == 'space' or event.name == 'enter':
                self.current_word = []
            elif event.name == 'backspace' and self.current_word:
                self.current_word.pop()

    def start(self):
        """Запустить с использованием keyboard"""
        import keyboard as kb

        print("╔══════════════════════════════════════════════════════════════╗")
        print("║              Punto Switcher (Keyboard API) v1.0             ║")
        print("╠══════════════════════════════════════════════════════════════╣")
        print("║  Pause/Break    - Переключить последнее слово               ║")
        print("║  Ctrl+Shift+U   - Переключить выделенный текст              ║")
        print("║  Ctrl+Shift+P   - Переключить текст в буфере обмена         ║")
        print("║  Ctrl+C         - Остановить программу                      ║")
        print("╚══════════════════════════════════════════════════════════════╝")

        # Регистрируем горячие клавиши
        kb.add_hotkey('pause', self.switch_last_word)
        kb.add_hotkey('ctrl+shift+u', self._switch_selected)
        kb.add_hotkey('ctrl+shift+p', self._switch_clipboard)

        # Отслеживаем нажатия для буфера слов
        kb.hook(self.on_key_event)

        print("\nPunto Switcher запущен. Нажмите Ctrl+C для выхода.")
        kb.wait('ctrl+c')

    def _switch_selected(self):
        """Переключить выделенный текст"""
        import keyboard as kb

        # Копируем выделенное
        kb.send('ctrl+c')
        time.sleep(0.1)

        text = pyperclip.paste()
        if not text:
            print("[Punto] Нет выделенного текста")
            return

        switched = self._switch_text(text)
        pyperclip.copy(switched)

        time.sleep(0.05)
        kb.send('ctrl+v')

        # Восстанавливаем буфер
        time.sleep(0.1)
        pyperclip.copy(text)

        print(f"[Punto] Выделенный текст переключен")

    def _switch_clipboard(self):
        """Переключить буфер обмена"""
        text = pyperclip.paste()
        if not text:
            print("[Punto] Буфер обмена пуст")
            return

        switched = self._switch_text(text)
        pyperclip.copy(switched)

        print(f"[Punto] Буфер обмена переключен: {text[:50]}...")

# ═══════════════════════════════════════════════════════════════════════════════
# ТОЧКА ВХОДА
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    """Главная функция"""
    try:
        import keyboard
        # Используем расширенную версию с keyboard
        switcher = PInputKeyboard()
    except ImportError:
        print("Библиотека 'keyboard' не установлена. Используем базовую версию (pynput).")
        print("Для полной функциональности установите: pip install keyboard")
        switcher = PInput()

    switcher.start()

if __name__ == '__main__':
    main()
