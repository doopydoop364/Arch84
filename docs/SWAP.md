# A84VM: paged swap (virtual memory)

> **About the older build, measured on OS 7.0. Native, nothing needs a swap so far.**

`A84VM.py` is a pager: pages of `page` bytes are resident in RAM (at most `window`) or in a backend.
Page table dicts: `loc[pid]` (backend location, -1 never stored, -2 all-zero), `res`, and `use`
(last-use tick plus dirty bit). `pins` contains only pinned resident pages.
LRU eviction by linear scan (no `sorted()`), write-back only of dirty pages, `gc.collect()` after each
eviction, optional eviction while `gc.mem_free() < low`.

## What the calculator can actually store (measured, OS 7.0.0.3996)
* `open()` is a stub (returns None for every mode), there is no `os`, Python cannot write the Archive:
  **binary AppVar swap files do not exist** on this firmware. `FileBackend` (r+b files, fixed slots,
  slot reuse, kept-open handle, zero-page elision, segment files of <= 32 KB) works on the emulator and on
  any firmware that implements `open()`.
* Lists are the only persistent store. Measured on the device:
  * real element, 40 bits (5 bytes): exact; write 1.6 ms/element, read 4 ms + 1.1 ms/element
  * 43+ bit values lose the .5 (14-digit mantissa): 46 bits wrong in 126/150
  * complex elements (10 bytes): 4% wrong, 5.9 ms write / 3.3 ms read per element: rejected
  * time follows the element count, not the list count
* So `ListBackend` stores 5 bytes/element, one list per 495-byte chunk, only up to the last non-zero byte
  (element 0 = head + length), all-zero pages not at all; freed slots are shrunk to one element and reused.
  New slots are checked before writing so a foreign `V` list is skipped. A replacement is written to a new
  slot before the old one is dropped. A failed write leaves the old slot authoritative and the resident page dirty.
* Measured with it: 990-byte pages (400 used) fault in ~207 ms, flush 6 pages in 258 ms. Use small pages
  (128-256 B => ~35-60 ms per fault); 30-80 ms for 1-2 KB is not reachable with lists.
* Lists live in user RAM, which shrinks the Python heap (~0.31 per KB): swapping only pays off for data that
  is large and cold. Net heap gain per KB moved is ~0.44 KB.

Tests: `python3 test_vm.py`, `python3 test_vm_reliability.py`, and small-heap MicroPython
`MICROPYPATH=.:emu <micropython> -X heapsize=292000 test_vm_pressure.py`.

## Where the time goes (device, 495-byte page, 99 elements)
* `recall_list` ~111 ms (TI float conversion), `unpack5` 12 ms, `lz_decompress` 12 ms, `lz_compress` 48 ms.
* So Python overhead is ~10%; the OS list conversion is the floor. Bigger batches only remove the ~4 ms call cost.
* `ListBackend(comp=, decomp=)` compresses a chunk when that saves >= 30% (stored in the head element).
  Short text chunks (495 B, independent windows) compress only ~25% on average (10 source pages: 1000 -> 747
  elements), so it is off by default: it pays for text read far more often than written.
* Not usable: `ti_image` (`new_image` raises "Unsupported operation" here; `set_pixel/get_pixel` draw on the
  screen), there is no string store in `ti_system`, complex elements are inexact, 43+ bit reals lose the .5.
* A 6-byte/element encoding using the decimal exponent (sign + 13-digit mantissa + 16 exponents = 48 bits)
  is possible on paper (+20%), but decoding needs a threshold search per element and would cost more than it saves.

## Automatic eviction under memory pressure
`Pager` evicts by itself, no caller bookkeeping needed:
* free heap < `low` (default 3072 bytes) before a page is allocated -> LRU pages go to the backend first;
* any allocation the pager makes (page buffer, its own dict growth) is wrapped in `guard()`: on
  `MemoryError` one least-recently-used page is written out (if dirty), `gc.collect()` runs, retry;
* `pager.guard(f, *args)` does the same for any other code, `pager.make_room(n)` frees n bytes up front.
When nothing resident is left to evict the `MemoryError` is raised (the swap cannot help any more).
`pin_page`/`unpin_page` keep a page resident; allocating beyond a fully pinned window fails with a controlled
`MemoryError`. `pressure_level()` reports normal/elevated/critical from configured thresholds. Optional
`release` and `unload` callbacks are each called at most once in a guarded recovery attempt; nested recovery
does not recurse. `stats()` reports resident/dirty/pinned pages, faults, evictions, backend I/O and failures.
These controls apply when a caller uses the pager; Arch84 does not instantiate a resident pager at boot.
`test_vm_pressure.py` (small-heap MicroPython): 385 KB of pages through a 292 KB heap, all read back,
and a 73 KB request satisfied by eviction. Bookkeeping per page is one `loc` entry plus, while resident,
one `res` and one `use` entry (tick*2+dirty bit).
