# The first thing to run on a calculator whose archive writes are untested: packed as "ARCH84", alone (see README.md).
# It touches only the list ZTST. First run: writes it. After a reboot, the second run: finds it and deletes it.
import ti_system as t


def get():
    try:
        return t.recall_list("ZTST")
    except ValueError:
        return None


t.disp_clr()          # white, or the text cannot be seen
a = [0.5, 1.5, 1099511627775.5] + [i * 1234567.0 + 0.5 for i in range(97)]
print("free", t.archive_free())
v = get()
if v is None:
    print("ZTST is not there: writing")
    t.store_list("ZTST", [84.5])
    print("small ok", get() == [84.5], t.archive_free())
    t.store_list("ZTST", a)
    print("full ok", get() == a, t.archive_free())
    print("reboot and run this again")
else:
    print("ZTST found, whole:", v == a)
    t.del_list("ZTST")
    print("deleted:", get() is None, t.archive_free())
