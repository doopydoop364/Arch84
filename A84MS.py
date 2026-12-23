# A84MS: storage without a calculator: tests, the self-test (Arch84 module)
from A84ST import BLOCK_ELEMS, ListStore


class MemStorage(ListStore):
    # same packing/meta code, but the lists live in a dict: used off the
    # calculator, in tests and by the on-device self test
    def __init__(self):
        self.d = {}
        ListStore.__init__(self, self._mput, self._mget, "memory")

    def _mput(self, name, elems):
        if len(elems) > BLOCK_ELEMS:
            raise ValueError("List length > 100.")
        self.d[name] = list(elems)

    def _mget(self, name):
        return list(self.d[name])
