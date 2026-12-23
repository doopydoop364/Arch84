# A84PT: the terminal with print() and input() (Arch84 module). Works anywhere, no editing. On the calculator only when
# the others fail (A84GX.make_term, A84SH.run), so it is not kept in memory.
from A84UI import strip


class PlainTerm:
    plain = True

    def write(self, text):
        text = strip(text)
        if text != "" and not text.endswith("\n"):
            text += "\n"
        print(text, end="")

    def echo(self, text):
        pass

    def post(self, text, pending=False):
        if not pending:
            self.write(text)

    def busy(self):
        pass

    def safe_key(self, tick=None):
        return False

    def readline(self, prompt, ed):
        return input(prompt)

    def clear(self):
        print("\n" * 12)

    def close(self):
        pass
