"""Dependency-free, stderr-only terminal presentation; never changes output files."""
import os
import shutil
import sys
import time


def safe_text(value):
    """Keep paths and filenames from injecting terminal control sequences."""
    return ''.join(c if c.isprintable() else '?' for c in str(value))


def enable_ansi(stream):
    if os.name != 'nt':
        return True
    try:
        import ctypes
        import msvcrt
        handle = msvcrt.get_osfhandle(stream.fileno())
        mode = ctypes.c_ulong()
        kernel = ctypes.windll.kernel32
        if not kernel.GetConsoleMode(ctypes.c_void_p(handle), ctypes.byref(mode)):
            return False
        return bool(kernel.SetConsoleMode(ctypes.c_void_p(handle), mode.value | 4))
    except (AttributeError, OSError, ValueError):
        return False


class TerminalUI:
    def __init__(self, no_banner=False, no_colour=False, stream=None, environ=None):
        self.stream = stream if stream is not None else sys.stderr
        env = os.environ if environ is None else environ
        self.tty = bool(getattr(self.stream, 'isatty', lambda: False)())
        self.live = self.tty and env.get('TERM') != 'dumb'
        self.colour = self.live and not no_colour and not env.get('NO_COLOR') and enable_ansi(self.stream)
        self.banner_enabled = self.tty and not no_banner
        self.phase = None
        self.last_draw = 0.0
        self.started = time.monotonic()
        self.line_width = 0

    def paint(self, text, code):
        return f'\x1b[{code}m{text}\x1b[0m' if self.colour else text

    def banner(self, version):
        if not self.banner_enabled:
            return
        width = shutil.get_terminal_size().columns
        lines = [
            '       0A  FF',
            '      .======.   pot of gold  v' + safe_text(version),
            '     /  >_    \\  Clean potfiles. Keep the bytes.',
            '     \\________/   Find the gold.',
        ] if width >= 64 else ['pot of gold  v' + safe_text(version)]
        self.stream.write('\n' + '\n'.join(self.paint(line, '33;1') for line in lines) + '\n\n')
        self.stream.flush()

    def finish_line(self):
        if self.line_width:
            self.stream.write('\n')
            self.line_width = 0

    def update(self, event):
        phase = event['phase']
        changed = phase != self.phase
        now = time.monotonic()
        completed, total = event.get('completed', 0), event.get('total')
        final = total is not None and completed >= total
        label = safe_text(event.get('label', phase.capitalize()))
        if changed:
            self.finish_line()
            self.phase = phase
        if not self.live:
            if changed:
                self.stream.write(f'[.] {label}\n')
                self.stream.flush()
            return
        if not changed and not final and now - self.last_draw < 0.1:
            return
        if total is not None:
            fraction = min(1.0, completed / total) if total else 1.0
            filled = int(fraction * 16)
            text = f'[{"#" * filled}{"-" * (16 - filled)}] {fraction:5.1%}  {label}'
        else:
            text = f'[.] {label}'
        if 'records' in event:
            text += f' | {event["records"]:,} lines'
        text += f' | {now - self.started:.1f}s'
        # CR and space padding work without ANSI, including --no-colour terminals.
        available = max(1, shutil.get_terminal_size().columns - 1)
        text = text[:available]
        padding = max(0, min(self.line_width, available) - len(text))
        self.stream.write('\r' + self.paint(text, '36') + ' ' * padding)
        self.line_width = len(text)
        self.last_draw = now
        self.stream.flush()

    def done(self, message):
        self.finish_line()
        self.stream.write(self.paint('[+] ', '32;1') + safe_text(message) + '\n')
        self.stream.flush()

    def error(self, message):
        self.finish_line()
        self.stream.write(self.paint('[!] ', '31;1') + 'potofgold: ' + safe_text(message) + '\n')
        self.stream.flush()
