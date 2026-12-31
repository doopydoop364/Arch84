From BearSSL (https://www.bearssl.org/git/BearSSL, commit 7bea48e5e850ab4cafbe68d3765cdaba13a86d6f, 2026-04-06), by Thomas Pornin, MIT license (`LICENSE.txt`). Not changed: only the files that the check
of certificates needs (39 of about 280), and all of `inc/`. Newer than version 0.6 because of RSA-PSS, which came later, with a repair of its own (6a691e6).

Build it with `-DBR_USE_UNIX_TIME=0`: the time comes from `tls_time()`, never from the system.
