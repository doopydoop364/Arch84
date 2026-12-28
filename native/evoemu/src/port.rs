//! The serial port the tools open: a pseudo terminal, and who has it open.
//! A real port is not there while the calculator is off the USB, so nothing can be sent then. This one is always there. What a tool sent and
//! then gave up on must not reach the calculator later: its answer would come while the next tool waits for its own, which then is one
//! answer behind, leaves too early, and the calculator waits for the end of that transfer and refuses all others (until it is left alone
//! for some seconds).
use std::fs::File;
use std::io::{Error, Read, Result};
use std::os::fd::{FromRawFd, OwnedFd};

pub struct Port {
    pub file: File,
    pub name: String,
    _other: OwnedFd,        // the other side stays open here too, or reading fails while no tool has it open
    watch: File,
    tools: i32,
}

impl Port {
    pub fn new() -> Result<Port> {
        let (mut master, mut slave) = (0, 0);
        let mut name = [0 as libc::c_char; 128];
        unsafe {
            let mut t: libc::termios = std::mem::zeroed();
            libc::cfmakeraw(&mut t);
            if libc::openpty(&mut master, &mut slave, name.as_mut_ptr(), &t, std::ptr::null()) != 0 {
                return Err(Error::last_os_error());
            }
            let (file, other) = (File::from_raw_fd(master), OwnedFd::from_raw_fd(slave));
            libc::fcntl(master, libc::F_SETFL, libc::O_NONBLOCK);
            let w = libc::inotify_init1(libc::IN_NONBLOCK | libc::IN_CLOEXEC);
            if w < 0 {
                return Err(Error::last_os_error());
            }
            let watch = File::from_raw_fd(w);
            if libc::inotify_add_watch(w, name.as_ptr(), libc::IN_OPEN | libc::IN_CLOSE) < 0 {
                return Err(Error::last_os_error());
            }
            let name = std::ffi::CStr::from_ptr(name.as_ptr()).to_string_lossy().into_owned();
            Ok(Port { file, name, _other: other, watch, tools: 0 })
        }
    }

    /// Does a tool have the port open?
    fn in_use(&mut self) -> bool {
        const EVENT: usize = 16;            // struct inotify_event: wd, mask, cookie, len (0: a file has no name in it)
        let mut b = [0u8; 64 * EVENT];
        while let Ok(n) = self.watch.read(&mut b) {
            for e in b[..n].chunks_exact(EVENT) {
                let mask = u32::from_ne_bytes([e[4], e[5], e[6], e[7]]);
                if mask & libc::IN_OPEN != 0 {
                    self.tools += 1;
                } else if mask & libc::IN_CLOSE != 0 {
                    self.tools -= 1;
                }
            }
        }
        self.tools > 0
    }

    /// What the tools sent. Off the USB nothing is taken: it waits as long as its tool does (the next one empties the port when it
    /// opens it), and is thrown away when that has gone.
    pub fn take(&mut self, plugged: bool, buf: &mut [u8]) -> usize {
        if plugged {
            return self.file.read(buf).unwrap_or(0);
        }
        if !self.in_use() {
            while matches!(self.file.read(buf), Ok(n) if n > 0) {}
        }
        0
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    fn tool(p: &Port) -> File {
        File::options().read(true).write(true).open(&p.name).unwrap()
    }

    fn take(p: &mut Port, plugged: bool) -> Vec<u8> {
        let mut b = [0; 4096];
        let n = p.take(plugged, &mut b);
        b[..n].to_vec()
    }

    #[test]
    fn a_request_of_a_tool_that_gave_up_never_arrives() {
        let mut p = Port::new().unwrap();
        for _ in 0..3 {
            let mut t = tool(&p);
            t.write_all(b"early").unwrap();
            assert_eq!(take(&mut p, false), b"");
            drop(t);
            assert_eq!(take(&mut p, false), b"");
        }
        assert_eq!(take(&mut p, true), b"");
        let mut t = tool(&p);
        t.write_all(b"now").unwrap();
        assert_eq!(take(&mut p, true), b"now");
    }

    #[test]
    fn a_request_waits_for_the_calculator_as_long_as_its_tool_does() {
        let mut p = Port::new().unwrap();
        let mut t = tool(&p);
        t.write_all(b"early").unwrap();
        assert_eq!(take(&mut p, false), b"");
        assert_eq!(take(&mut p, true), b"early");
    }

    #[test]
    fn the_last_words_of_a_tool_arrive() {
        let mut p = Port::new().unwrap();
        let mut t = tool(&p);
        t.write_all(b"bye").unwrap();
        drop(t);
        assert_eq!(take(&mut p, true), b"bye");
    }
}
