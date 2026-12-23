# A84MN: `man` - the manual pages (Arch84 module, lazily loaded; unloads itself after use).
# GENERATED from docs/manpages.txt by tools/genman.py - edit that file, not this one.
# One line per page: name TAB usage TAB description.
from A84CD import COMMANDS, all_commands, unload

PAGES = (
    (
        '.\t. FILE [ARG...]\tsame as source\n'
        ':\t:\tdo nothing, successfully\n'
        '[\t[ EXPR ]\tsame as test; the last argument must be ]\n'
        'alias\talias [NAME[=VALUE]...]\tlist or define aliases (first word of a command)\n'
        'archive\tarchive create NAME PATH... | extract [-k] NAME | list | check [NAME] | delete NAME\tpack files into compressed calculator lists and take them out of RAM; extract brings them back (-k keeps the archive). Needs ~25 KB free heap.\n'
        "awk\tawk [-F SEP] [-v NAME=VALUE] 'PROGRAM' | -f FILE [FILE...]\tfor each line: '{print $2}' prints the 2nd word. PATTERN {ACTION}, BEGIN {} END {}, $1 $NF NR NF FS OFS RS, if while do for (k in a), a[k], functions, printf, sub gsub match split substr length index toupper, getline, > file, | command. As in gawk.\n"
    ),
    (
        'basename\tbasename PATH [SUFFIX]\tlast part of a path, minus SUFFIX\n'
        'bc\tbc [-l] [FILE...]\ta calculator with any number of digits: scale=20; 1/3. + - * / % ^ sqrt(), names, a[i], if while for, define f(x) {return x^2}, ibase obase, last or . is the result before. -l: s c a l e (sine, cosine, atan, ln, e^x). quit or CLEAR leaves\n'
        'break\tbreak [N]\tleave the loop (N: that many loops)\n'
        'cat\tcat [FILE...]\tprint files, or the input. cat > FILE writes what you type; CLEAR on an empty line ends it\n'
        'cd\tcd [DIR | -]\tchange directory (default: home; -: the one before)\n'
        'chmod\tchmod [-R] MODE FILE...\tchange modes: 644, u+x, go-w, a=r; -R for all below. They count once there are users (man useradd)\n'
        'chown\tchown [-R] USER FILE...\tchange the owner (evo or root); -R for all below\n'
    ),
    (
        'clear\tclear\tclear the screen and the scrollback\n'
        'command\tcommand [-v] NAME [ARG...]\trun NAME, not a function of that name; -v tells what NAME is\n'
        'continue\tcontinue [N]\tgo on with the next round of the loop\n'
        'cp\tcp [-r] SRC... DEST\tcopy files; -r copies directories (files share their text, so copies are cheap)\n'
        'curl\tcurl [-s] URL\tprint a web page through the PC bridge\n'
        'cut\tcut -d C -f LIST | -c LIST [FILE...]\tprint chosen fields (-f) or characters (-c); LIST is like 1,3-5,7-\n'
        "date\tdate [-s 'YYYY-MM-DD HH:MM[:SS]']\tshow or set the date; the calculator has no clock, so it is kept from the moment you set it\n"
        'df\tdf\traw and stored size of the filesystem and how many lists it uses\n'
        'dirname\tdirname PATH\teverything but the last part of a path\n'
    ),
    (
        'dirs\tdirs [-c]\tthe remembered directories; -c forgets them\n'
        'du\tdu [-s] [PATH...]\tcharacters used by files; -s only totals\n'
        'echo\techo [-n] [-e] [WORD...]\tprint the words; -n no new line, -e knows \\n and \\t\n'
        'edit\tedit FILE\tfull-screen editor. CLEAR = command line: w save, q quit, qq quit without saving, wq, N go to line, /text find, n next, d y p cut/copy/paste a line, u undo (again = redo), s/a/b/ and %s/a/b/ replace\n'
        'egrep\tegrep PATTERN [FILE...]\tgrep -E\n'
        'env\tenv [NAME=VALUE...] [COMMAND]\trun COMMAND with those variables, or list them all (system-wide ones come from /etc/environment: USER HOME PATH SHELL HISTSIZE HISTFILE HOSTNAME)\n'
        'eval\teval WORD...\trun the words as a command line\n'
        'exit\texit\tsave and leave Arch84\n'
    ),
    (
        'export\texport [NAME[=VALUE]...]\tset environment variables (no arguments: list them)\n'
        'expr\texpr A OP B\tinteger arithmetic: + - * / %\n'
        'false\tfalse\tdo nothing, unsuccessfully\n'
        'fgrep\tfgrep TEXT [FILE...]\tgrep -F: plain text\n'
        'find\tfind [PATH...] [-name|-iname|-path PATTERN] [-type f|d|l] [-size [+-]N[ckM]] [-mtime|-mmin [+-]N] [-newer FILE] [-perm MODE] [-empty] [-maxdepth N] [-mindepth N] [-depth] [-prune] [-delete] [-exec CMD {} \\;|+] [-quit]\tlist files below PATH that fit; join tests with -a -o ! \\( \\). +N is more than N, -N less\n'
        'free\tfree\theap memory: total, used, free\n'
        'fsck\tfsck [-r]\tcheck the saved filesystem, archives, packages and system files; -r repairs what is safe\n'
        'getopts\tgetopts OPTIONS NAME [ARG...]\tthe next option of a script or function into NAME, its value into $OPTARG: while getopts ab: o; do case $o in ... esac; done; shift $((OPTIND-1)). b: takes a value, a leading : is quiet\n'
    ),
    (
        'grep\tgrep [-EFivwxncloqrhHs] [-m N] [-A N] [-B N] [-C N] [-e] PATTERN [FILE...]\tprint lines that match. Patterns: . [a-z] * ^ $ \\(a\\|b\\); -E: + ? {2,3} ( | ) without \\. -i any case, -v others, -w words, -c count, -o only the match, -r folders, -C 2 lines around\n'
        'groups\tgroups [USER]\tthe groups of a user\n'
        'head\thead [-n N] [-c N] [FILE...]\tfirst N lines (default 10); -n -N: all but the last N\n'
        'help\thelp [COMMAND]\tlist all commands, or show the page of one\n'
        'history\thistory [-c]\tnumbered command history; -c clears it\n'
        'hostname\thostname\tshow the host name (from /etc/hostname)\n'
        'id\tid [-u | -un] [USER]\tthe number, name and groups of a user\n'
        'journalctl\tjournalctl [-b] [-r] [-n N] [-u UNIT]\tthe journal: what services printed and what logger wrote. -b: the messages of this boot, -n: the last N, -r: newest first, --vacuum-size=0: empty it\n'
    ),
    (
        'keys\tkeys\thow to type symbols on the calculator keys\n'
        'less\tless FILE... | COMMAND | less\tlook through a text. Arrows and ENTER: lines; 2nd+up/down, space, b: pages; g G: start, end; /text: search (patterns as in grep -E), n N: next, previous; left right: other file; q or CLEAR: quit\n'
        'let\tlet EXPR...\twhole-number maths: let n=n+1. Same as ((n=n+1))\n'
        'ln\tln -s [-fnv] TARGET... [LINK | DIR]\tmake a link: a name that stands for another file or directory; -f replaces what is there, -n replaces a link to a directory. rm removes the link, not what it points to\n'
        'local\tlocal NAME[=VALUE]...\tvariables of this function only\n'
        'logger\tlogger [-t NAME] [TEXT...]\twrite a line in the journal (or the input)\n'
        'ls\tls [-alhtSr1dRF] [PATH...]\tlist a directory; -a shows dot files, -l mode, size and date, -h sizes in K, -t newest first, -S largest first, -r the other way round, -1 one per line, -d the directory itself, -R all below\n'
    ),
    (
        'makepkg\tmakepkg [-d DEP]... DIR NAME VERSION [DESCRIPTION]\tpack the tree in DIR (laid out like /) into /var/cache/pacman/pkg/NAME-VERSION.ar84\n'
        'man\tman [COMMAND | -k WORD]\tmanual page of a command; -k lists pages mentioning WORD\n'
        'mkdir\tmkdir [-p] DIR...\tmake directories; -p makes parents too and accepts existing ones\n'
        'more\tmore FILE...\tthe same as less\n'
        'mount\tmount\tshow the root filesystem and where it is stored\n'
        'mv\tmv SRC... DEST\tmove or rename\n'
        'neofetch\tneofetch\tshow the Arch84 logo and system facts (the login greeting; create ~/.hushlogin to turn that off)\n'
        'net\tnet\tshow the PC bridge: whether it answers, its version, uptime and the hosts it may fetch from\n'
        'nl\tnl [FILE...]\tnumber lines\n'
        "ntpdate\tntpdate\tset the clock (date) from the computer's time through the PC bridge\n"
    ),
    (
        "pacman\tpacman -U FILE | -S[yu] [NAME] | -R[s] NAME | -Sc[c] | -Sl|-Ss W|-Si N | -Q[ilkopuedt] [ARG]\t.ar84 packages. -U file, -S repo (+deps), -Sy sync (+mirror), -Su upgrade, -Sc[c] clean, -R remove, -Rs also unneeded deps, -Q lists (-Qe explicit -Qd deps -Qdt orphans) -Qi -Ql -Qk -Qo -Qp -Qu. -F COMMAND: which package has it. --noconfirm Quote 'a>=1'\n"
        'ping\tping [-c COUNT]\ttest the PC bridge and show the round-trip time\n'
        'popd\tpopd\tback to the directory pushd remembered\n'
        'poweroff\tpoweroff\tsave and leave Arch84\n'
        'printenv\tprintenv [NAME...]\tprint all environment variables, or the values of NAME\n'
        'printf\tprintf FORMAT [ARG...]\tformatted text: %s text, %d number, %5s and %05d widths, %.2f, %x, %c, \\n new line, \\t tab. Repeats while words are left\n'
    ),
    (
        'pushd\tpushd [DIR]\tgo to DIR and remember this one; alone: swap with the last remembered one\n'
        'pwd\tpwd\tprint the current directory\n'
        'python\tpython [FILE [ARG...] | -c CODE]\trun Python: a file, some code, or a >>> prompt (CLEAR on an empty line leaves). A script starting with #!/usr/bin/python is a command\n'
        'read\tread [-r] [-p PROMPT] [NAME...]\tread a line into variables (typed, from a pipe or a file)\n'
        'readlink\treadlink [-f] FILE...\twhere a link points; -f the full path with no links in it\n'
        'reboot\treboot\tsave and restart Arch84\n'
        'return\treturn [N]\tleave a function with status N\n'
        'rev\trev [FILE...]\treverse each line\n'
        'rm\trm [-rf] PATH...\tremove files; -r directories too, -f ignores missing names\n'
        'rmdir\trmdir DIR...\tremove empty directories\n'
    ),
    (
        "sed\tsed [-nEi] SCRIPT [FILE...]\tedit lines: 's/old/new/g' '2,5d' '/a/,/b/p' '$!d' '3q' '2a text' 'y/abc/xyz/' = n h H g G x. & and \\1 in new. -n prints only with p, -E as in grep, -i changes the file\n"
        'selftest\tselftest\trun the built-in tests in a sandbox (needs free memory; reboot first)\n'
        'seq\tseq [FIRST [STEP]] LAST\tprint numbers (at most 2000)\n'
        'set\tset [-eux] [--] [ARG...]\t-e stop a script at the first error, -u unknown variables are errors, -x show commands (+e turns off); ARGs become $1 $2...\n'
        'setenv\tsetenv NAME=VALUE...\tset variables system-wide: updates /etc/environment (read at every startup) and this session\n'
        'sh\tsh [-eux] FILE [ARG...] | -c COMMANDS | -n FILE\trun a script; -n only checks it. Scripts know if for while until case functions $(...) $((1+2)) ${X:-y} << * ? [a-z] {a,b}. Hold CLEAR to stop one\n'
    ),
    (
        'shift\tshift [N]\tdrop the first N arguments\n'
        'sleep\tsleep SECONDS\twait (1.5, 2m); hold CLEAR to stop\n'
        'sort\tsort [-rnu] [FILE...]\tsort lines; -r reverse, -n numeric, -u drop duplicates\n'
        "source\tsource FILE [ARG...]\trun FILE's lines in this shell, e.g. source ~/.ashrc\n"
        'startx\tstartx\tthe desktop. Arrows, a letter or 1-8 choose, ENTER opens, CLEAR leaves. In Console, exit goes back. Programs: NAME.desktop in /usr/share/applications (Name= Exec= Icon=)\n'
        'stat\tstat FILE...\tsize, mode, owner and date of files\n'
        'su\tsu [-] [-c COMMAND] [USER]\tbecome USER (or root); exit goes back. -: also go to their home. No passwords here\n'
        'sudo\tsudo [-u USER] COMMAND | -i\trun COMMAND as root, or as USER. -i: a root shell, exit goes back. Users in the group wheel may (man useradd)\n'
    ),
    (
        'sync\tsync [-f]\tsave the filesystem now; -f overwrites a save that failed to load\n'
        'systemctl\tsystemctl [--now] VERB [UNIT...]\tservices: commands that run at boot. Write /etc/systemd/system/NAME.service with ExecStart=COMMAND and WantedBy=multi-user.target, then enable, start, stop, status, disable. Also list-units, --failed, cat, is-active\n'
        'tail\ttail [-n N] [-c N] [FILE...]\tlast N lines (default 10); -n +N: from line N on\n'
        'tee\ttee [-a] FILE...\tcopy standard input to the output and to the files; -a appends\n'
        'test\ttest EXPR   or   [ EXPR ]\tconditions for scripts: -e -f -d -L -s -r -w -x PATH, -z -n STRING, A = B, A != B, A -eq|-ne|-lt|-le|-gt|-ge B, A -nt|-ot B (newer, older file), ! EXPR, X -a Y, X -o Y. Status 0 = true\n'
    ),
    (
        'time\ttime COMMAND\thow long COMMAND takes\n'
        "touch\ttouch [-c] [-d 'YYYY-MM-DD HH:MM' | -r FILE] FILE...\tcreate empty files, or set the date of files to now, to -d or to that of -r; -c creates nothing\n"
        'tr\ttr SET1 SET2   or   tr -d SET\ttranslate or delete characters read from standard input; sets may use ranges a-z and \\n\n'
        'true\ttrue\tdo nothing, successfully\n'
        'type\ttype NAME...\twhat a name is: builtin, function, alias or file\n'
        'umount\tumount PATH\tonly reports that / is busy: nothing else can be mounted\n'
        'unalias\tunalias NAME...\tremove aliases\n'
        'uname\tuname [-a|-s|-n|-r]\tsystem name, host, version\n'
        'uniq\tuniq [-cd] [FILE]\tcollapse repeated neighbouring lines; -c counts, -d only repeated ones\n'
        'unset\tunset NAME...\tremove variables from this session only\n'
    ),
    (
        'unsetenv\tunsetenv NAME...\tremove variables from /etc/environment and this session\n'
        'uptime\tuptime\ttime since Arch84 started and the calculator tick counter\n'
        'useradd\tuseradd [-G wheel] NAME\tadd a user and /home/NAME. From the first one on modes and owners count: system files need sudo. -G wheel: may use sudo\n'
        'userdel\tuserdel [-r] NAME\tremove a user; -r: their home too. Without other users, modes stop to count\n'
        'watch\twatch [-n SECONDS] COMMAND\trun COMMAND again and again; hold CLEAR to stop\n'
        'wc\twc [-lwc] [FILE...]\tlines, words, characters\n'
        'wget\twget [-q] [-O FILE] URL\tdownload a web page or file through the PC bridge (see net); -O names the file, -q is quiet\n'
        'which\twhich NAME...\twhat a command name refers to (alias, built-in, or a file on PATH)\n'
    ),
    (
        'who\twho\twho is logged in\n'
        'whoami\twhoami\tshow the user name\n'
        'xargs\txargs [-n COUNT] [-I MARK] [COMMAND...]\trun COMMAND with the words read from the input\n'
        'yes\tyes [WORD...]\tprint a line for ever; hold CLEAR to stop\n'
    ),
)


def find(name):
    for chunk in PAGES:
        i = chunk.find(name + "\t")
        while i >= 0:
            if i == 0 or chunk[i - 1] == "\n":
                j = chunk.find("\n", i)
                return chunk[i:j].split("\t")
            i = chunk.find(name + "\t", i + 1)
    return None


def cmd_man(sh, args):
    try:
        return run(sh, args)
    finally:
        unload("man", "A84MN")


def run(sh, args):
    if not args or args[0][:1] == "-" and args[0] != "-k" or args[0] == "-k" and len(args) != 2:
        sh.err("usage: man COMMAND | man -k WORD")
        return 1
    if args[0] == "-k":
        word = args[1]
        hit = False
        for chunk in PAGES:
            for line in chunk.split("\n"):
                if line != "" and word in line:
                    f = line.split("\t")
                    sh.out(f[0] + " - " + f[2][:40] + "\n")
                    hit = True
        if not hit:
            sh.err("man: nothing appropriate: " + word)
            return 1
        return 0
    st = 0
    for name in args:
        page = find(name)
        if page is None:
            if name in all_commands():
                sh.err("man: no manual page for " + name)
            else:
                sh.err("man: no such command: " + name)
            st = 1
            continue
        sh.out(page[0] + " - " + page[2] + "\nusage: " + page[1] + "\n")
    return st


COMMANDS["man"] = cmd_man
