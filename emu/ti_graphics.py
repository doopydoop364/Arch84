"""The built-in module under ti_draw (measured on the calculator 2026-12-23): colours as one tuple, the text first,
y from the top of the screen (the status bar is 30 high; ti_draw adds 30, for texts 13)."""
import ti_draw as D


def setColor(c):
    D.set_color(c[0], c[1], c[2])


def fillRect(x, y, w, h):
    if y < 30:
        raise ValueError("Arch84 draws over the status bar")
    D.fill_rect(x, y - 30, max(w, 2), max(h, 2))


def drawString(text, x, y):
    D.draw_text(x, y - 13, text)


def drawLine(x, y, x2, y2):
    D.draw_line(x, y - 30, x2, y2 - 30)
