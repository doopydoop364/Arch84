//! An emulated TI-84 Evo behind a serial port: evo_usb.py and all tools use it as the real one (EVO_USB_SERIAL=LINK).
//! evoemu FLASH LINK CTL [SPEED] [STATE]: FLASH as evo-cli provision writes it; LINK: a link to the port is made there;
//! CTL: a socket that takes one line and answers one: save FLASH STATE | load FLASH STATE | key NAME 0|1 | usb 0|1 | info | quit.
//! SPEED: at most so many times faster than the real one (default 4). Memory only: FLASH changes only by `save`.
use evo_core::{CPU_HZ, Key, Machine, NvState, StopReason, UsbError};
use evo_image::Layout;
use port::Port;
use std::collections::VecDeque;
use std::io::{BufRead, BufReader, Write};
use std::os::fd::AsRawFd;
use std::os::unix::net::UnixListener;
use std::path::Path;
use std::time::{Duration, Instant};

mod port;

const MS: u64 = CPU_HZ / 1000;
type Res<T> = Result<T, String>;

struct Usb {
    input: u8,
    output: u8,
}

fn step(m: &mut Machine, cycles: u64) -> Res<()> {
    match m.run(cycles) {
        StopReason::CycleLimit | StopReason::Idle => Ok(()),
        s => Err(format!("stopped: {s:?}")),
    }
}

fn retry<T>(m: &mut Machine, tries: u32, mut f: impl FnMut(&mut Machine) -> Result<T, UsbError>) -> Res<T> {
    for _ in 0..tries {
        match f(m) {
            Err(UsbError::Nak) => step(m, MS)?,
            r => {
                step(m, MS)?;
                return r.map_err(|e| e.to_string());
            }
        }
    }
    Err("no answer".into())
}

fn control(m: &mut Machine, setup: [u8; 8], data: &[u8]) -> Res<Vec<u8>> {
    m.usb_setup(setup).map_err(|e| e.to_string())?;
    step(m, MS)?;
    let mut out = Vec::new();
    if setup[0] & 0x80 != 0 {
        let n = u16::from_le_bytes([setup[6], setup[7]]) as usize;
        while out.len() < n {
            let p = retry(m, 300, |m| m.usb_in(0))?;
            let short = p.len() < 64;
            out.extend(p);
            if short {
                break;
            }
        }
        retry(m, 300, |m| m.usb_out(0, &[]))?;
    } else {
        for p in data.chunks(64) {
            retry(m, 300, |m| m.usb_out(0, p))?;
        }
        retry(m, 300, |m| m.usb_in(0))?;
    }
    Ok(out)
}

/// What a computer does when the cable goes in: ask who is there, take the serial port.
fn plug(m: &mut Machine) -> Res<Usb> {
    m.usb_attach(true);
    step(m, CPU_HZ / 4)?;
    m.usb_bus_reset().map_err(|e| e.to_string())?;
    step(m, 10 * MS)?;
    control(m, [0x80, 6, 0, 1, 0, 0, 18, 0], &[])?;
    control(m, [0, 5, 1, 0, 0, 0, 0, 0], &[])?;
    let c = control(m, [0x80, 6, 0, 2, 0, 0, 255, 0], &[])?;
    let (mut class, mut cdc, mut u, mut i) = (0, 0, Usb { input: 0, output: 0 }, 0);
    while i + 2 <= c.len() && c[i] >= 2 && i + c[i] as usize <= c.len() {
        let d = &c[i..i + c[i] as usize];
        if d[1] == 4 && d.len() >= 9 {
            class = d[5];
            if class == 2 {
                cdc = d[2];
            }
        }
        if d[1] == 5 && d.len() >= 7 && class == 10 && d[3] & 3 == 2 {
            if d[2] & 0x80 != 0 { u.input = d[2] & 15 } else { u.output = d[2] & 15 }
        }
        i += d.len();
    }
    if u.input == 0 || u.output == 0 {
        return Err("no serial port".into());
    }
    control(m, [0, 9, c[5], 0, 0, 0, 0, 0], &[])?;
    control(m, [0x21, 0x20, 0, 0, cdc, 0, 7, 0], &[0, 0xc2, 1, 0, 0, 0, 8])?;
    control(m, [0x21, 0x22, 3, 0, cdc, 0, 0, 0], &[])?;
    Ok(u)
}

fn open_flash(p: &str) -> Res<Machine> {
    let nv = NvState::read_file(Path::new(p)).map_err(|e| format!("{p}: {e}"))?;
    let mut m = Machine::from_nv(nv, &Layout::EVO_7_1).map_err(|e| format!("{p}: {e}"))?;
    m.set_gpio_input(9, Some(false));
    Ok(m)
}

fn load(flash: &str, state: &str) -> Res<Machine> {
    let mut m = open_flash(flash)?;
    let b = std::fs::read(state).map_err(|e| format!("{state}: {e}"))?;
    m.load_state(&b).map_err(|e| format!("{state}: {e}"))?;
    m.set_gpio_input(9, Some(false)); // the cable gives power (`charger 0`: from the battery; then Arch84 switches off by itself)
    Ok(m)
}

fn main() {
    if let Err(e) = run() {
        eprintln!("evoemu: {e}");
        std::process::exit(1);
    }
}

fn run() -> Res<()> {
    let a: Vec<String> = std::env::args().collect();
    if a.len() < 4 {
        return Err("usage: evoemu FLASH LINK CTL [SPEED] [STATE]".into());
    }
    let speed: f64 = a.get(4).and_then(|s| s.parse().ok()).unwrap_or(4.0);
    let mut m = match a.get(5) {
        Some(s) => load(&a[1], s)?,
        None => open_flash(&a[1])?,
    };
    let mut port = Port::new().map_err(|e| format!("no pseudo terminal: {e}"))?;
    let tty = port.name.clone();
    let _ = std::fs::remove_file(&a[2]);
    std::os::unix::fs::symlink(&tty, &a[2]).map_err(|e| e.to_string())?;
    let _ = std::fs::remove_file(&a[3]);
    let ctl = UnixListener::bind(&a[3]).map_err(|e| e.to_string())?;
    ctl.set_nonblocking(true).map_err(|e| e.to_string())?;

    let mut usb: Option<Usb> = None;
    let (mut out, mut back): (VecDeque<u8>, VecDeque<u8>) = Default::default();
    let mut buf = [0u8; 4096];
    let (mut t0, mut c0) = (Instant::now(), m.sched.now);
    let mut wait = c0 + if a.len() > 5 { 0 } else { 5 * CPU_HZ };
    let mut unplugged = false;
    let mut errors = 0;
    let mut resets = m.resets;
    let mut dead: Option<String> = None;
    println!("ready {tty}");
    loop {
        if let Ok((s, _)) = ctl.accept() {
            let _ = s.set_nonblocking(false);
            let mut line = String::new();
            let mut r = BufReader::new(&s);
            let _ = r.read_line(&mut line);
            let w: Vec<&str> = line.split_whitespace().collect();
            let ans = match w.as_slice() {
                ["save", f, st] => m.nv_state().write_file(Path::new(f)).map_err(|e| e.to_string())
                    .and_then(|_| std::fs::write(st, m.save_state()).map_err(|e| e.to_string())).map(|_| "saved".into()),
                ["load", f, st] => load(f, st).map(|n| {
                    m = n;
                    (usb, dead, errors) = (None, None, 0);
                    resets = m.resets;
                    out.clear();
                    back.clear();
                    (t0, c0, wait) = (Instant::now(), m.sched.now, m.sched.now);
                    "loaded".into()
                }),
                ["key", n, d] => Key::from_name(n).ok_or("no such key".into()).map(|k| {
                    m.set_key(k, *d == "1");
                    String::new()
                }),
                // battery 0 (empty) to 8 (full); charger 1: the cable gives power (as it does at the start)
                ["battery", n] => n.parse().map_err(|_| "0 to 8".to_string()).map(|n: u8| {
                    m.set_battery_cutoff(Some(n));
                    String::new()
                }),
                ["charger", d] => {
                    m.set_gpio_input(9, Some(*d != "1"));
                    Ok(String::new())
                }
                ["info"] => Ok(format!("seconds {:.2} usb {} screen {} {}", m.sched.now as f64 / CPU_HZ as f64, usb.is_some(), if m.screen().is_some() { "on" } else { "off" },
                    dead.as_deref().unwrap_or("running"))),
                // the USB cable: usb 0 pulls it out (no tool reaches the calculator then), usb 1 puts it in
                ["usb", d] => {
                    if *d != "1" {
                        m.usb_attach(false);
                        (usb, errors) = (None, 0);
                        out.clear();
                    }
                    unplugged = *d != "1";
                    wait = m.sched.now;
                    Ok(String::new())
                }
                ["quit"] => {
                    let _ = (&s).write_all(b"ok\n");
                    let _ = std::fs::remove_file(&a[2]);
                    let _ = std::fs::remove_file(&a[3]);
                    return Ok(());
                }
                _ => Err("what?".into()),
            };
            let _ = (&s).write_all(match ans { Ok(t) => format!("ok {t}\n"), Err(e) => format!("error {e}\n") }.as_bytes());
        }
        if dead.is_some() {
            std::thread::sleep(Duration::from_millis(20));
            continue;
        }
        if out.len() < 65536 {
            let n = port.take(usb.is_some(), &mut buf);
            out.extend(&buf[..n]);
        }
        while !back.is_empty() {
            let n = back.make_contiguous();
            match port.file.write(n) {
                Ok(k) if k > 0 => drop(back.drain(..k)),
                _ => break,
            }
        }
        let mut busy = !out.is_empty();
        let mut res = Ok(());
        if let Some(u) = &usb {
            let mut bad = None;
            if !out.is_empty() {
                let p: Vec<u8> = out.iter().take(64).copied().collect();
                match m.usb_out(u.output, &p) {
                    Ok(()) => drop(out.drain(..p.len())),
                    Err(UsbError::Nak) => {}
                    Err(e) => bad = Some(e),
                }
            }
            // (only when the last bytes are taken, as with a real cable: a tool that starts must not read what was meant for the one before)
            match if back.is_empty() { m.usb_in(u.input) } else { Err(UsbError::Nak) } {
                Ok(p) => {
                    busy = busy || !p.is_empty();
                    back.extend(p);
                }
                Err(UsbError::Nak) => {}
                Err(e) => bad = Some(e),
            }
            errors = if bad.is_some() { errors + 1 } else { 0 };
            if errors > 50 {
                eprintln!("evoemu: the calculator left the USB ({bad:?})");       // it restarted
                usb = None;
                errors = 0;
                out.clear();
                wait = m.sched.now + CPU_HZ;
            }
        } else if !unplugged && m.sched.now >= wait {
            match plug(&mut m) {
                Ok(u) => {
                    port.take(false, &mut buf);         // (a tool may have given up meanwhile)
                    usb = Some(u);
                }
                Err(e) if e.starts_with("stopped") => res = Err(e),
                Err(_) => {
                    m.usb_attach(false);
                    wait = m.sched.now + CPU_HZ;
                }
            }
        }
        if res.is_ok() {
            res = step(&mut m, if busy { MS / 8 } else { MS });
        }
        if m.resets != resets {
            resets = m.resets;              // it restarted: the cable is seen anew when it is up again
            m.usb_attach(false);
            (usb, errors) = (None, 0);
            out.clear();
            wait = m.sched.now + 2 * CPU_HZ;
        }
        if let Err(e) = res {
            eprintln!("evoemu: {e}");
            dead = Some(e);
        }
        let _ = m.take_uart_tx(evo_core::UartPort::Uart0);
        let real = t0.elapsed().as_secs_f64();
        let guest = (m.sched.now - c0) as f64 / CPU_HZ as f64 / speed;
        if guest > real + 0.002 {
            let mut p = libc::pollfd { fd: port.file.as_raw_fd(), events: libc::POLLIN, revents: 0 };
            unsafe { libc::poll(&mut p, 1, ((guest - real) * 1000.0).min(20.0) as i32) };
        } else if real > guest + 0.5 {
            (t0, c0) = (Instant::now(), m.sched.now);       // (it was busier than the PC could follow: no catching up)
        }
    }
}
