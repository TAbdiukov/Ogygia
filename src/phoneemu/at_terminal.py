"""Interactive AT endpoint in a second SDL window, including frozen builds.

The editor adds CR only when Enter submits a command. Device output remains
bytes until presentation; this module never interprets an AT command.
"""
from collections import deque


class ATTerminal:
    INPUT_LIMIT = 65536
    LINE_LIMIT = 4096
    OUTPUT_LIMIT = 262144

    def __init__(self, channel, on_close):
        import pygame
        self.pg = pygame
        self._raw_serial = getattr(channel, 'protocol', 'at') == 'raw'
        self.on_close = on_close
        self.connected = False
        self.last_error = None
        self.status = ""
        self.pending = bytearray()
        self.output = bytearray()
        self.line = ""
        self.cursor = 0
        self.history = deque(maxlen=100)
        self.history_index = None
        self.scroll = 0
        self.dirty = True
        if not pygame.display.get_init() or pygame.display.get_surface() is None:
            raise ValueError("AT consoles need an available graphical phone window; use a socket headlessly.")
        pygame.font.init()
        from .host_font import HostFont
        self.font = HostFont(pygame, pygame.font.match_font("consolas,couriernew,monospace"), 18)
        self.small = HostFont(pygame, None, 20)
        self.window = None
        try:
            kind = 'Serial' if self._raw_serial else 'AT'
            self.window = pygame.Window(f"{kind} console · {channel.label}", size=(720, 460), resizable=True)
            self.window.minimum_size = (440, 260)
            self.window_id = self.window.id
            self.connected = True
            self.focus()
            self.present()
        except (pygame.error, OSError) as error:
            if self.window is not None:
                self.window.destroy()
            self.connected = False
            raise OSError(f"Cannot open AT console: {error}") from error

    def focus(self):
        if self.connected:
            try:
                self.window.show()
                self.window.restore()
                self.window.focus()
                self.pg.key.start_text_input()
            except self.pg.error as error:
                raise OSError(f"Cannot focus AT console: {error}") from error

    @property
    def focused(self):
        try:
            return self.connected and self.window.focused
        except self.pg.error:
            return False

    def _belongs(self, event):
        window = getattr(event, "window", None)
        try:
            identifier = getattr(window, "id", window)
        except self.pg.error:
            return False  # A queued event can outlive a different SDL window.
        return identifier == self.window_id

    def handle_event(self, event):
        if not self._belongs(event):
            return False
        pg = self.pg
        if not self.connected:
            return True
        if event.type == pg.WINDOWCLOSE:
            self.close()
            self.on_close()
        elif event.type == pg.WINDOWFOCUSGAINED:
            pg.key.start_text_input()
            self.dirty = True
        elif event.type in (pg.WINDOWEXPOSED, pg.WINDOWRESIZED, pg.WINDOWSIZECHANGED):
            self.dirty = True
        elif event.type == pg.MOUSEWHEEL:
            self.scroll = max(0, self.scroll + event.y * 3)
            self.dirty = True
        elif event.type == pg.TEXTINPUT:
            self._insert(event.text)
        elif event.type == pg.KEYDOWN:
            self._key(event)
        return True

    def _insert(self, text):
        # SDL text events are editor input. Newlines and control characters are
        # not command terminators; Enter deliberately submits exactly one CR.
        text = "".join(c for c in text if c >= " " and c != "\x7f")
        try:
            text.encode("latin1")
        except UnicodeEncodeError:
            self.last_error = "AT input accepts byte characters (Latin-1)."
            self.dirty = True
            return
        available = self.LINE_LIMIT - len(self.line)
        if len(text) > available:
            self.last_error = f"Command limit is {self.LINE_LIMIT} bytes; excess input was discarded."
        text = text[:available]
        self.line = self.line[:self.cursor] + text + self.line[self.cursor:]
        self.cursor += len(text)
        self.history_index = None
        self.dirty = True

    def _key(self, event):
        pg, key = self.pg, event.key
        if key in (pg.K_RETURN, pg.K_KP_ENTER):
            payload = self.line.encode("latin1") + b"\r"
            if len(self.pending) + len(payload) > self.INPUT_LIMIT:
                self.last_error = "Input queue is full; wait for the phone to read it."
            else:
                self.pending.extend(payload)
                if self.line:
                    self.history.append(self.line)
                self.line, self.cursor, self.history_index = "", 0, None
                self.last_error = None
                self.scroll = 0
        elif key == pg.K_BACKSPACE and self.cursor:
            self.line = self.line[:self.cursor - 1] + self.line[self.cursor:]
            self.cursor -= 1
        elif key == pg.K_DELETE:
            self.line = self.line[:self.cursor] + self.line[self.cursor + 1:]
        elif key == pg.K_LEFT:
            self.cursor = max(0, self.cursor - 1)
        elif key == pg.K_RIGHT:
            self.cursor = min(len(self.line), self.cursor + 1)
        elif key == pg.K_HOME:
            self.cursor = 0
        elif key == pg.K_END:
            self.cursor = len(self.line)
        elif key in (pg.K_UP, pg.K_DOWN) and self.history:
            index = len(self.history) if self.history_index is None else self.history_index
            index = max(0, min(len(self.history), index + (-1 if key == pg.K_UP else 1)))
            self.history_index = index
            self.line = self.history[index] if index < len(self.history) else ""
            self.cursor = len(self.line)
        elif key == pg.K_l and getattr(event, "mod", 0) & pg.KMOD_CTRL:
            self.output.clear()
            self.scroll = 0
        self.dirty = True

    def poll(self, port):
        if not self.connected:
            return
        if self.pending:
            data = bytes(self.pending[:4096])
            accepted = port.receive(data)
            if type(accepted) is not int or not 0 <= accepted <= len(data):
                raise ValueError('AT adapter receive returned an invalid accepted byte count')
            del self.pending[:accepted]
        data = port.drain_tx(16384)
        if data:
            self.output.extend(data)
            if len(self.output) > self.OUTPUT_LIMIT:
                del self.output[:-self.OUTPUT_LIMIT]
            self.dirty = True
        guest_status = getattr(port, "console_status", None)
        status = (guest_status() if guest_status else None) or (
            "Sending queued input…" if self.pending else "Connected to original firmware")
        if self.status != status:
            self.status = status
            self.dirty = True
        try:
            self.present()
        except self.pg.error as error:
            raise OSError(f"AT console display failed: {error}") from error

    def _lines(self):
        # Normalize line breaks and display AT NUL padding as blank columns.
        # Raw serial keeps the hex escape so each byte remains visible.
        decoded = self.output.decode("latin1").replace("\r\n", "\n").replace("\r", "\n")
        if not self._raw_serial:
            decoded = decoded.replace("\0", " ")
        return "".join(c if c >= " " and c != "\x7f" or c in "\n\t" else
                       f"\\x{ord(c):02x}" for c in decoded)

    def present(self):
        if not self.connected or not self.dirty:
            return
        self.dirty = False
        pg, screen = self.pg, self.window.get_surface()
        width, height = screen.get_size()
        screen.fill((19, 25, 33))
        screen.blit(self.small.render("Enter sends CR · Up/Down: history · Ctrl+L: clear view", True,
                                      (177, 187, 201)), (14, 12))
        line_height = self.font.get_linesize()
        columns = max(1, (width - 28) // max(1, self.font.size("M")[0]))
        rows = max(1, (height - 120) // line_height)
        lines = [part for line in self._lines().expandtabs(4).split("\n")
                 for part in ([line[i:i + columns] for i in range(0, len(line), columns)] or [""])]
        self.scroll = min(self.scroll, max(0, len(lines) - rows))
        end = len(lines) - self.scroll
        for index, line in enumerate(lines[max(0, end - rows):end]):
            screen.blit(self.font.render(line, True, (225, 235, 239)), (14, 42 + index * line_height))
        rect = pg.Rect(12, height - 68, width - 24, 36)
        pg.draw.rect(screen, (38, 48, 61), rect, border_radius=4)
        start = max(0, self.cursor - columns + 4)
        visible = "> " + self.line[start:start + columns - 2]
        screen.blit(self.font.render(visible, True, (242, 244, 248)), (rect.left + 8, rect.top + 7))
        cursor_x = rect.left + 8 + self.font.size("> " + self.line[start:self.cursor])[0]
        pg.draw.line(screen, (102, 203, 191), (cursor_x, rect.top + 6), (cursor_x, rect.bottom - 6), 2)
        status = self.last_error or self.status
        screen.blit(self.small.render(status, True, (255, 183, 143) if self.last_error else (177, 187, 201)),
                    (14, height - 24))
        self.window.flip()

    def close(self):
        if self.connected:
            self.connected = False
            self.pending.clear()
            try:
                self.window.destroy()
            except self.pg.error:
                pass  # SDL can already have retired a failed window.
