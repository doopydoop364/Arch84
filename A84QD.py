# A84QD: encrypted storage (Arch84 module, lazily loaded; docs/BIG_PLAN.md, F13). The C part writes each list encrypted once it has the key
# (ti_system.crypt, native/mpflash/port/arch84_store.c); here is what is around it. The key is random; the passphrase only opens the list
#   A84K  [8487, rounds, salt 12 bytes, key XOR kdf(passphrase, salt, rounds) 32, kdf(key, salt, 1) 32], one byte per number
# The real meta list is A84E, encrypted. A84 is [8484, 3, ...] then: an older Arch84 stops there and saves nothing.
# A84C exists while lists are still to be converted: both kinds can be read, so the next start goes on.
import time
from A84CD import COMMANDS
from A84FS import TI, StorageError, ms_since, now_ms
from A84ST import META_NAME, STORE_MAGIC

HEAD = "A84K"
REAL = "A84E"
TODO = "A84C"
MAGIC = 8487


def clear(st, name, nums):
    # written so that it can be read without the key
    TI.crypt(False)
    try:
        st._put(name, [x + 0.5 for x in nums])
    finally:
        TI.crypt(True)              # (does nothing without a key)


def xor(a, b):
    return bytes([a[i] ^ b[i] for i in range(32)])


def rounds(word):
    # as many as take half a second: whoever copied the Archive needs that long for each guess
    t = now_ms()
    time.kdf(word, b"salt", 1000)
    return min(max(500000 // max(ms_since(t), 1), 2000), 200000)


def header(st, word, key):
    salt = time.urandom(12)
    n = rounds(word)
    clear(st, HEAD, [MAGIC, n] + list(salt) + list(xor(key, time.kdf(word, salt, n))) + list(time.kdf(key, salt, 1)))
    if key_of(st, word) != key:
        raise StorageError("the header was not written")


def key_of(st, word):
    # the key, or None: not this passphrase
    e = st._recall(HEAD)
    if e is None or len(e) != 78 or int(e[0]) != MAGIC:
        raise StorageError("the header of the encryption (A84K) is damaged")
    b = bytes([int(x) for x in e[2:]])
    key = xor(b[12:44], time.kdf(word, b[:12], int(e[1])))
    return key if time.kdf(key, b[:12], 1) == b[44:] else None


def on(st):
    m = st._recall(META_NAME)
    return m is not None and len(m) == 6 and int(m[0]) == STORE_MAGIC and int(m[1]) == 3


def convert(st):
    # each list as crypt() is set now. C writes only what is not like that yet
    at = 0
    while True:
        # every one there is, of deleted files and old saves too. Those that this writes come again at the end and are right then
        e = TI.lists(at)
        if e is None:
            break
        name, at = e
        e = None if name in (META_NAME, HEAD, REAL, TODO) else st._recall(name)
        if e is not None:
            st._put(name, e)
            st.progress and st.progress()
    if not TI.crypt(1):             # (the keys of the network, which Python cannot see)
        raise StorageError("the keys of the network were not written")
    TI.del_list(TODO)


def ask_new(sh):
    from A84LO import ask
    word = ask(sh, "Enter new passphrase: ")
    if not word or len(word.encode()) > 64:
        raise StorageError("a passphrase has 1 to 64 characters")
    if ask(sh, "Verify passphrase: ") != word:
        raise StorageError("Passphrases do not match.")
    return word.encode()


def ask_key(sh, st):
    from A84LO import ask
    word = ask(sh, "Enter passphrase: ")
    key = key_of(st, word.encode()) if word and len(word.encode()) <= 64 else None
    if key is None:
        raise StorageError("No key available with this passphrase.")
    return key


def encrypt(st, word):
    key = time.urandom(32)
    if len(key) != 32 or len(set(key)) < 8:
        raise StorageError("no random numbers")
    m = st._recall(META_NAME)
    if m is None:
        raise StorageError("nothing is saved yet: sync")
    TI.del_list(REAL)               # (of a try that did not get to the end: another key)
    header(st, word, key)
    clear(st, TODO, [MAGIC])
    TI.crypt(key)
    st._put(REAL, m)
    if st._recall(REAL) != m:
        raise StorageError("the copy was not written")
    clear(st, META_NAME, [STORE_MAGIC, 3, 0, 0, 0, 0])      # from here on it counts
    st.meta = REAL
    convert(st)


def decrypt(st):
    TI.crypt(False)
    st._put(TODO, [MAGIC + 0.5])
    convert(st)
    st._put(META_NAME, st._recall(REAL))                    # from here on it does not
    st.meta = META_NAME
    TI.del_list(REAL)
    TI.del_list(HEAD)
    TI.crypt(None)


class Early:
    # before there is a shell: what A84LO.ask needs of one
    def __init__(self, term):
        self.term = term

    def flush_out(self):
        pass


def unlock(st, term):
    # at the start, before anything is read (A84KN.boot_once)
    if not hasattr(TI, "crypt") or not on(st):
        return
    off = getattr(term, "power", None)
    sh = Early(term)
    while True:
        try:
            TI.crypt(ask_key(sh, st))
            break
        except StorageError as e:
            if off is not None and off() or "header" in str(e):
                term.post(str(e) + "\n")
                return              # (nothing can be read, nor saved)
            term.post(str(e) + "\n")
    st.meta = REAL
    if st._recall(TODO) is not None:
        term.post("Encrypting what is left...\n")
        try:
            convert(st)
        except StorageError as e:
            term.post(str(e) + "\n")


def cmd_cryptsetup(sh, args):
    do = args[0] if len(args) == 1 else ""
    if do not in ("status", "encrypt", "decrypt", "passwd"):
        sh.err("usage: cryptsetup status|encrypt|decrypt|passwd")
        return 2
    if not hasattr(TI, "crypt"):
        sh.err("cryptsetup: only in the flash build of Arch84")
        return 1
    st = sh.k.storage
    have = on(st)
    if do == "status":
        sh.out("The files are " + ("encrypted (ChaCha20, HMAC-SHA256)" if have else "not encrypted") + ".\n")
        return 0
    if sh.vfs.uid:
        sh.err("cryptsetup: Permission denied.")
        return 1
    if have == (do == "encrypt"):
        sh.err("cryptsetup: the files are " + ("already" if have else "not") + " encrypted")
        return 1
    if not sh.k.sync_ok or sh.call(["sync"]):
        return 1
    try:
        if do == "passwd":
            key = ask_key(sh, st)
            header(st, ask_new(sh), key)
            sh.out("The old passphrase opens copies made before. reboot erases the one in the Archive.\n")
            return 0
        if do == "encrypt":
            sh.out("WARNING: without the passphrase all files are lost. Nobody can reset it.\n")
            word = ask_new(sh)
        else:
            ask_key(sh, st)
        if TI.archive_free() < 100000:
            raise StorageError("not enough room in the Archive: reboot can free some")
        sh.out("This takes a while...\n")
        sh.flush_out()
        if do == "encrypt":
            encrypt(st, word)
        else:
            decrypt(st)
    except StorageError as e:
        TI.crypt(on(st))                # (stopped halfway through decrypt: still encrypted)
        sh.err("cryptsetup: " + str(e))
        return 1
    sh.out("Done." + (" Readable old copies are still in the Archive: reboot erases them." if do == "encrypt" else "") + "\n")
    return 0


COMMANDS["cryptsetup"] = cmd_cryptsetup
