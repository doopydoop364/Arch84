# A84NM: room for more names (Arch84 module, loaded once in a session, from the prompt).
# MicroPython 1.13 keeps every name it has met. At 1,260 its table doubles: 5,136 bytes in one piece, or no program
# loads any more, with 40 KB free. So once a session has used some different programs, the table is made to grow
# here, at the prompt, where everything else can go first. (The next time is at 2,500 names)
import gc


def grow(k):
    # -> the length of the list of programs from which to try again (A84SH.run)
    if not hasattr(gc, "mem_free"):
        return 9999
    if k.reclaim is not None:
        k.reclaim()
    k.release_spare()
    free = gc.mem_free()
    try:
        for i in range(600):
            getattr(k, "~" + chr(33 + i % 90) + chr(33 + i // 90), None)
            if i % 16 == 15:
                gc.collect()
                if gc.mem_free() < free - 5000:
                    k.grown = True
                    break
    except MemoryError:
        pass
    k.hold_spare()
    return 9999 if k.grown else len(_seen[0]) + 3
