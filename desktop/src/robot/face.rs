//! The robot's look and motion (amrit/robot/face.py is the Qt twin: same poses, springs, timings).
//! A head floating over the desktop, one hand, and behind them a disc with a ring that shows how
//! busy it is. Who it is (Touge, Akshaya or Thor) is a `Look`: plates, colours and hand from
//! helmet.rs, written by scripts/make_helmet.py. Only what it throws is drawn per character here
//! (`throw`). Drawn in a 120x128 box, scaled to fit.

use super::gfx::*;
use super::helmet::{Look, Shape, Shot, GLASS, LOOKS};
use std::sync::atomic::{AtomicUsize, Ordering};

static WHO: AtomicUsize = AtomicUsize::new(0);

/// The character on show.
pub fn look() -> &'static Look {
    &LOOKS[WHO.load(Ordering::Relaxed)]
}

/// The one the robot's menu offers.
pub fn next_look() -> &'static Look {
    &LOOKS[(WHO.load(Ordering::Relaxed) + 1) % LOOKS.len()]
}

/// Switch to another character. True when it changed.
pub fn set_look(id: &str) -> bool {
    match LOOKS.iter().position(|l| l.id == id) {
        Some(i) => WHO.swap(i, Ordering::Relaxed) != i,
        None => false,
    }
}

const STRIKE_S: f32 = 1.1;
const SHIELD_S: f32 = 1.4;

fn glow(m: &str) -> &'static str {
    const MOODS: [&str; 8] = ["idle", "listening", "thinking", "working", "needs_you", "happy", "worried", "asleep"];
    look().glow[MOODS.iter().position(|&x| x == m).unwrap_or(0)]
}

/// eye openness, eye width, look x, look y, tilt
fn pose(m: &str) -> [f32; 5] {
    match m {
        "listening" => [1.15, 1.05, 0.0, -0.2, 0.0],
        "thinking" => [0.55, 1.10, -0.5, -0.6, 0.0],
        "working" => [0.60, 1.10, 0.0, 0.3, 0.0],
        "needs_you" => [1.05, 1.00, 0.0, 0.0, 0.0],
        "worried" => [0.85, 0.95, 0.0, 0.3, 14.0],
        "asleep" => [0.00, 1.00, 0.0, 0.4, 0.0],
        _ => [1.00, 1.00, 0.0, 0.0, 0.0],
    }
}

/// the hand: wrist x, wrist y, hand x, hand y
fn arm(m: &str) -> [f32; 4] {
    match m {
        "listening" => [108.0, 92.0, 103.0, 80.0],
        "thinking" => [94.0, 118.0, 84.0, 108.0],
        "working" => [104.0, 110.0, 94.0, 104.0],
        "needs_you" => [104.0, 98.0, 106.0, 84.0],
        "happy" => [102.0, 96.0, 107.0, 82.0],
        "worried" => [98.0, 114.0, 90.0, 104.0],
        "asleep" => [96.0, 118.0, 88.0, 117.0],
        _ => [103.0, 113.0, 101.0, 101.0],
    }
}

fn busy_mood(m: &str) -> bool {
    m == "thinking" || m == "working"
}

#[derive(Clone, Copy)]
pub struct Spring {
    pub value: f32,
    pub target: f32,
    pub vel: f32,
    k: f32,
    d: f32,
}

impl Spring {
    fn new(v: f32, k: f32, d: f32) -> Self {
        Spring { value: v, target: v, vel: 0.0, k, d }
    }
    fn step(&mut self, dt: f32) {
        let a = self.k * (self.target - self.value) - self.d * self.vel;
        self.vel += a * dt;
        self.value += self.vel * dt;
    }
    fn settled(&self) -> bool {
        (self.target - self.value).abs() < 0.002 && self.vel.abs() < 0.01
    }
}

/// Tiny xorshift: random timings, and seeded splats.
pub struct Rng(u64);
impl Rng {
    pub fn new(seed: u64) -> Self {
        Rng(seed.max(1))
    }
    pub fn next(&mut self) -> f32 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 >> 40) as f32 / (1u64 << 24) as f32
    }
    pub fn range(&mut self, a: f32, b: f32) -> f32 {
        a + self.next() * (b - a)
    }
}

pub struct Springs {
    eye: Spring,
    eye_w: Spring,
    look_x: Spring,
    look_y: Spring,
    tilt: Spring,
    bob: Spring,
    busy: Spring,
    squash: Spring,
    guard: Spring,
    orb: Spring,
    hraise: Spring,
    hrest: Spring,
    hx: Spring,
    hy: Spring,
    ex: Spring,
    ey: Spring,
    wave: Spring,
}

impl Springs {
    fn all(&mut self) -> [&mut Spring; 17] {
        [
            &mut self.eye, &mut self.eye_w, &mut self.look_x, &mut self.look_y, &mut self.tilt, &mut self.bob,
            &mut self.busy, &mut self.squash, &mut self.guard, &mut self.orb, &mut self.hraise,
            &mut self.hrest, &mut self.hx, &mut self.hy, &mut self.ex, &mut self.ey, &mut self.wave,
        ]
    }
}

pub struct Face {
    pub mood: &'static str,
    pub badge: u32,
    pub timer_text: String,
    pub privacy: bool,
    pub offline: bool,
    pub hover: bool,
    pub reduced: bool,
    pub t: f32,
    sp: Springs,
    blink: f32,
    blink_at: f32,
    blink_start: f32,
    glance_at: f32,
    glance: (f32, f32),
    glance_until: f32,
    nudge_at: f32,
    spark_at: f32,
    spark_until: f32,
    strike_t: f32,
    shield_t: f32,
    flare_t: f32,
    glow: Rgb,
    rng: Rng,
}

impl Face {
    pub fn new(reduced: bool, seed: u64) -> Self {
        let s = |v| Spring::new(v, 170.0, 26.0);
        Face {
            mood: "idle", badge: 0, timer_text: String::new(), privacy: false, offline: false, hover: false, reduced,
            t: 0.0,
            sp: Springs {
                eye: s(1.0), eye_w: s(1.0), look_x: Spring::new(0.0, 120.0, 22.0), look_y: Spring::new(0.0, 120.0, 22.0),
                tilt: s(0.0), bob: Spring::new(0.0, 260.0, 16.0), busy: Spring::new(0.0, 90.0, 19.0),
                squash: Spring::new(0.0, 300.0, 18.0),
                guard: Spring::new(0.0, 200.0, 22.0), orb: Spring::new(0.0, 140.0, 20.0),
                hraise: Spring::new(0.0, 160.0, 15.0), hrest: Spring::new(0.0, 120.0, 20.0),
                hx: Spring::new(101.0, 140.0, 20.0), hy: Spring::new(101.0, 140.0, 20.0),
                ex: Spring::new(103.0, 140.0, 20.0), ey: Spring::new(113.0, 140.0, 20.0), wave: Spring::new(0.0, 120.0, 18.0),
            },
            blink: 0.0, blink_at: 2.5, blink_start: -9.0, glance_at: 9.0, glance: (0.0, 0.0), glance_until: 0.0,
            nudge_at: 0.0, spark_at: 3.0, spark_until: -9.0, strike_t: -9.0, shield_t: -9.0, flare_t: -9.0,
            glow: hex(glow("idle")), rng: Rng::new(seed),
        }
    }

    pub fn set_mood(&mut self, m: &'static str) {
        if m == self.mood {
            return;
        }
        self.mood = m;
        if m == "happy" && !self.reduced {
            self.sp.bob.vel = -300.0;
            self.sp.squash.vel = 6.0;
        }
        if m == "needs_you" {
            self.nudge_at = self.t + 0.2;
        }
    }

    /// A task just finished: the hand points up and a road of light runs out from it.
    pub fn strike(&mut self) {
        self.flare_t = self.t;
        if self.reduced {
            return;
        }
        self.strike_t = self.t;
        self.sp.squash.vel = -5.0;
        self.sp.hraise.vel = 16.0;
    }

    /// Guarding: asked before acting, or a No was kept.
    pub fn shield(&mut self) {
        self.shield_t = self.t;
    }

    /// Advance time. True while something visibly moves (the caller picks the frame rate).
    pub fn step(&mut self, dt: f32) -> bool {
        let dt = dt.min(0.05);
        self.t += dt;
        let t = self.t;
        let rm = self.reduced;
        let [e, w, mut lx, mut ly, tilt] = pose(self.mood);
        if (self.mood == "idle" || self.mood == "needs_you") && !rm {
            if t >= self.glance_at {
                let choices = [-0.8, 0.8, -0.5, 0.6];
                let i = (self.rng.next() * 4.0) as usize % 4;
                self.glance = (choices[i], self.rng.range(-0.3, 0.3));
                self.glance_until = t + self.rng.range(0.9, 1.6);
                self.glance_at = t + self.rng.range(9.0, 16.0);
            }
            if t < self.glance_until {
                (lx, ly) = self.glance;
            }
        }
        if busy_mood(self.mood) && !rm {
            lx = 0.75 * (t * 2.4).sin();
        }
        if self.mood != "asleep" {
            if t >= self.blink_at {
                self.blink_at = t + self.rng.range(3.0, 7.0);
                self.blink_start = t;
            }
            let bt = t - self.blink_start;
            self.blink = if bt < 0.07 { bt / 0.07 } else if bt < 0.19 { (1.0 - (bt - 0.07) / 0.12).max(0.0) } else { 0.0 };
        }
        if matches!(self.mood, "idle" | "listening" | "needs_you") && !rm && !self.offline && t >= self.spark_at {
            self.spark_until = t + 0.22;
            self.spark_at = t + self.rng.range(2.5, 5.5);
        }
        if self.mood == "needs_you" && !rm && t >= self.nudge_at {
            self.sp.bob.vel = -150.0;
            self.nudge_at = t + 6.0;
        }
        let guarding = t - self.shield_t < SHIELD_S;
        let sp = &mut self.sp;
        sp.eye.target = e * if guarding && self.mood != "asleep" { 0.55 } else { 1.0 };
        sp.eye_w.target = w * if guarding { 1.15 } else { 1.0 };
        sp.tilt.target = tilt;
        sp.look_x.target = lx;
        sp.look_y.target = ly;
        sp.busy.target = if busy_mood(self.mood) && !self.offline { 1.0 } else { 0.0 };
        sp.guard.target = if guarding { 1.0 } else { 0.0 };
        sp.orb.target = if self.hover && !rm && !self.offline { 1.0 } else { 0.0 };
        sp.bob.target = 0.0;
        sp.squash.target = 0.0;
        sp.hraise.target = 0.0;
        sp.hrest.target = if self.mood == "asleep" || self.offline { 1.0 } else { 0.0 };
        let a = arm(if self.offline { "asleep" } else { self.mood });
        sp.ex.target = a[0];
        sp.ey.target = a[1];
        sp.hx.target = a[2];
        sp.hy.target = a[3];
        let waving = (self.mood == "happy" || (self.mood == "needs_you" && (t - self.nudge_at).rem_euclid(6.0) > 4.4)) && !rm;
        sp.wave.target = if waving && !self.offline { 1.0 } else { 0.0 };
        let mut settled = true;
        for s in sp.all() {
            s.step(dt);
            settled &= s.settled();
        }
        let target = hex(glow(if self.offline { "asleep" } else { self.mood }));
        self.glow = mix(self.glow, target, (dt * 8.0).min(1.0));

        !settled
            || self.blink > 0.0
            || busy_mood(self.mood)
            || self.mood == "listening"
            || t < self.glance_until + 0.5
            || t < self.spark_until
            || t - self.strike_t < STRIKE_S
            || guarding
            || t - self.flare_t < 0.6
            || self.sp.orb.value > 0.01
            || self.sp.wave.value > 0.02
    }

    /// Where the finished-task road starts: the hand, in the 120x128 box.
    pub fn hand(&self) -> P {
        self.free_hand().1
    }

    pub fn paint(&self, c: &mut Cv, w: f32, h: f32) {
        let s = (w / 120.0).min(h / 128.0);
        c.save();
        c.translate((w - 120.0 * s) / 2.0, (h - 128.0 * s) / 2.0);
        c.scale(s, s);
        let rm = self.reduced;
        let breathe = if rm {
            0.0
        } else {
            let (amp, per) = if self.mood == "asleep" { (1.0, 6.0) } else { (1.5, 4.0) };
            amp * (self.t * std::f32::consts::TAU / per).sin()
        };
        let bob = self.sp.bob.value * 0.1;
        let (cx, cy) = (60.0, 64.0 + bob + breathe);
        let since = self.t - self.strike_t;

        if (0.0..0.5).contains(&since) {
            let fa = 1.0 - since / 0.5;
            let g = radial(cx, cy - 10.0, 70.0, &[(0.0, col(hex(look().light), 0.45 * fa)), (0.5, col(hex(look().accent), 0.2 * fa)), (1.0, col(hex(look().accent), 0.0))]);
            c.fill_shader(ell(cx, cy - 10.0, 70.0, 66.0), g);
        }
        let ga = if self.mood != "asleep" { 0.24 } else { 0.08 };
        let g = radial(cx, cy, 56.0, &[(0.0, col(self.glow, ga)), (1.0, col(self.glow, 0.0))]);
        c.fill_shader(ell(cx, cy, 56.0, 52.0), g);

        let busy = self.sp.busy.value.clamp(0.0, 1.0);
        let orb = self.sp.orb.value.clamp(0.0, 1.0);
        let rest = self.sp.hrest.value.clamp(0.0, 1.0);
        self.ring(c, cx, cy, busy);
        if orb > 0.01 {
            self.orb(c, cx, cy, orb, true);
        }
        self.pilot(c, bob + breathe, rest);
        if orb > 0.01 {
            self.orb(c, cx, cy, orb, false);
        }
        if (0.0..STRIKE_S).contains(&since) {
            self.strike_shot(c, since);
        }
        if self.t - self.shield_t < SHIELD_S {
            self.shield_sign(c, cx, cy, (self.t - self.shield_t) / SHIELD_S);
        }
        if self.privacy {
            c.fill(ell(16.0, 118.0, 2.6, 2.6), col(hex(look().warm), 1.0)); // local-only mode
        }
        if self.mood == "asleep" {
            self.zzz(c, cx, cy);
        }
        if self.badge > 0 {
            self.badge_dot(c);
        }
        if !self.timer_text.is_empty() {
            self.pill(c);
        }
        c.restore();
    }

    /// The ring behind it: two arcs that turn faster the busier it is. Thinking runs a wave of
    /// ticks round it, working sends a light round the rim.
    fn ring(&self, c: &mut Cv, cx: f32, cy: f32, busy: f32) {
        let d = self.lit();
        let t = if self.reduced { 0.0 } else { self.t };
        let arc = |r: f32, from: f32, sweep: f32| {
            let n = (sweep.abs() / 8.0).ceil() as usize;
            let pts: Vec<P> = (0..=n).map(|i| {
                let a = (from + sweep * i as f32 / n as f32).to_radians();
                (cx + r * a.cos(), cy + r * a.sin())
            }).collect();
            poly(&pts, false)
        };
        c.fill(ell(cx, cy, 44.0, 44.0), col(hex(look().slate), 0.62));
        c.stroke_butt(ell(cx, cy, 44.0, 44.0), col(hex(look().steel), 0.6 * d), 0.8);
        c.save();
        c.translate(cx, cy);
        for &(tone, width, pts) in look().back {
            let tone = col(hex(tone), 0.7 * d * if width > 0.0 { 0.6 } else { 1.0 });
            if width > 0.0 {
                c.stroke_butt(poly(pts, false), tone, width);
            } else {
                c.fill(poly(pts, true), tone);
            }
        }
        c.restore();
        let turn = t * (10.0 + 80.0 * busy);
        for k in [0.0f32, 180.0] {
            c.stroke_butt(arc(47.5, turn + k + 200.0, 50.0 + 30.0 * busy), col(self.glow, (0.55 + 0.4 * busy) * d), 1.8);
        }
        if busy < 0.01 {
            return;
        }
        if self.mood == "thinking" {
            for i in 0..36 {
                let a = i as f32 * 10.0;
                let wave = 0.5 + 0.5 * (a.to_radians() * 3.0 - t * 5.0).sin();
                let (s, k) = a.to_radians().sin_cos();
                let r1 = 51.0 + 4.0 * wave;
                c.stroke_butt(line((cx + 50.5 * k, cy + 50.5 * s), (cx + r1 * k, cy + r1 * s)), col(self.glow, busy * (0.2 + 0.7 * wave)), 1.3);
            }
        } else {
            let head = if self.reduced { 35.0 } else { self.t * 300.0 };
            for i in 0..8 {
                c.stroke_butt(arc(52.5, head - i as f32 * 12.0, -12.5), col(hex(look().warm), busy * (1.0 - i as f32 / 8.0)), 2.4);
            }
            let a = head.to_radians();
            c.fill(ell(cx + 52.5 * a.cos(), cy + 52.5 * a.sin(), 2.4, 2.4), col([255.0; 3], busy));
        }
    }

    fn sway(&self) -> f32 {
        if self.reduced {
            0.0
        } else if self.mood == "working" {
            9.0 * (self.t * 1.9).sin() // leaning into one corner after the next
        } else if self.mood == "asleep" || self.offline {
            5.0 + 1.2 * (self.t * 0.8).sin()
        } else {
            2.0 * (self.t * 1.25).sin() + 2.5 * self.sp.orb.value * (self.t * 2.6).sin()
        }
    }

    fn free_hand(&self) -> (P, P) {
        let sp = &self.sp;
        let mut e = (sp.ex.value, sp.ey.value);
        let mut h = (sp.hx.value, sp.hy.value);
        let w = sp.wave.value.clamp(0.0, 1.0);
        if w > 0.01 {
            let ang = (-88.0 + 26.0 * (self.t * 9.0).sin()).to_radians();
            let wh = (e.0 + 14.0 * ang.cos(), e.1 + 14.0 * ang.sin());
            h = (h.0 + (wh.0 - h.0) * w, h.1 + (wh.1 - h.1) * w);
        }
        let r = sp.hraise.value.clamp(0.0, 1.0);
        if r > 0.01 {
            e = (e.0 + (102.0 - e.0) * r, e.1 + (72.0 - e.1) * r);
            h = (h.0 + (108.0 - h.0) * r, h.1 + (58.0 - h.1) * r);
        }
        (e, h)
    }

    /// 1 awake, dimmer when the daemon is away.
    fn lit(&self) -> f32 {
        if self.offline { 0.55 } else { 1.0 }
    }

    fn shade(&self, c: &str) -> tiny_skia::Color {
        let d = self.lit();
        let [r, g, b] = hex(c);
        col([r * d, g * d, b * d], 1.0)
    }

    fn pilot(&self, c: &mut Cv, oy: f32, rest: f32) {
        let sq = self.sp.squash.value * 0.03;
        c.save();
        c.translate(60.0, 98.0 + oy + 3.0 * rest);
        c.rotate(self.sway());
        c.scale(1.0 + sq, 1.0 - sq);
        c.translate(0.0, -35.0);
        self.helmet(c);
        c.restore();
        c.save();
        c.translate(0.0, oy);
        self.gauntlet(c);
        c.restore();
    }

    fn plates(&self, c: &mut Cv, from: u8, to: u8) {
        for &(part, colour, width, pts) in look().plates {
            if part < from || part > to {
                continue;
            }
            if width > 0.0 {
                c.stroke_butt(poly(pts, false), self.shade(colour), width);
            } else {
                c.fill(poly(pts, true), self.shade(colour));
            }
        }
    }

    fn shapes(&self, c: &mut Cv, shapes: &[Shape]) {
        for &(tone, width, pts) in shapes {
            let tone = if tone == "glow" { col(self.glow, self.lit()) } else { self.shade(tone) };
            if width > 0.0 {
                c.stroke_butt(poly(pts, false), tone, width);
            } else {
                c.fill(poly(pts, true), tone);
            }
        }
    }

    fn helmet(&self, c: &mut Cv) {
        let d = self.lit();
        let (lx, ly) = (self.sp.look_x.value, self.sp.look_y.value);
        c.stroke(poly(look().plates.iter().find(|p| p.0 == 0).unwrap().3, true), col(mix(hex(look().light), self.glow, 0.5), 0.5 * d), 3.0); // edge light
        self.plates(c, 0, GLASS - 1);
        let glass = look().glass;
        c.fill_shader(poly(look().visor, true), linear((0.0, -5.0), (0.0, 13.0), &[(0.0, col(hex(glass[0]), 1.0)), (1.0, self.shade(glass[1]))]));
        self.eyes(c, lx * 2.4, ly * 1.6);
        self.plates(c, GLASS + 1, u8::MAX);
    }

    /// Two lit eyes: wide when awake, narrowed when busy, arcs when happy, a
    /// line when asleep.
    fn eyes(&self, c: &mut Cv, dx: f32, dy: f32) {
        let sp = &self.sp;
        let open = (sp.eye.value * (1.0 - self.blink)).max(0.0);
        let flare = self.t - self.flare_t < 0.6;
        let colr = if self.offline { [120.0, 130.0, 137.0] } else if flare { [255.0; 3] } else { self.glow };
        let awake = !self.offline && self.mood != "asleep";
        let glint = self.t < self.spark_until;
        let l = look();
        let (ex, ey) = l.eye_at;
        for side in [-1.0f32, 1.0] {
            c.save();
            c.scale(-side, 1.0); // the shapes are drawn for the left eye
            let (pen, width) = l.hud_pen;
            c.stroke_butt(poly(l.hud, false), col(hex(if awake { pen } else { l.steel }), if awake { 0.95 } else { 0.35 }), width);
            c.translate(ex - side * dx, ey + dy);
            c.rotate(-sp.tilt.value + 6.0 * sp.guard.value);
            if self.mood == "happy" {
                let smile = || poly(&[(-5.0, 2.2), (0.0, -2.8), (5.0, 2.2)], false);
                c.stroke(smile(), col(colr, 0.35), 5.0);
                c.stroke(smile(), col(colr, 1.0), 2.4);
            } else if open < 0.12 {
                c.stroke(line((-4.6, 0.0), (4.6, 1.6)), col(colr, 0.85), 1.5);
            } else {
                c.fill_shader(ell(0.0, 0.0, 9.0, 6.5), radial(0.0, 0.0, 9.0, &[(0.0, col(colr, 0.55)), (1.0, col(colr, 0.0))]));
                let shape = |k: f32| -> Vec<P> { l.eye.iter().map(|&(x, y)| ((x - ex) * k * sp.eye_w.value, (y - ey) * k * open * 1.12)).collect() };
                c.fill(poly(&shape(1.0), true), col(colr, 1.0));
                c.fill(poly(&shape(0.55), true), col(mix(colr, [255.0; 3], 0.75), 1.0));
            }
            if glint && side > 0.0 {
                let k = 1.0 - ((self.spark_until - self.t) / 0.22 * 2.0 - 1.0).abs();
                let w = col([255.0; 3], k);
                c.stroke(line((-4.0 - 4.0 * k, -2.0), (-4.0 + 4.0 * k, -2.0)), w, 0.9);
                c.stroke(line((-4.0, -2.0 - 4.0 * k), (-4.0, -2.0 + 4.0 * k)), w, 0.9);
            }
            c.restore();
        }
    }

    /// The hand: fingers, a plate over the back, a lit cuff, and what it holds.
    fn gauntlet(&self, c: &mut Cv) {
        let ink = col(hex(look().ink), 1.0);
        let (e, h) = self.free_hand();
        let (dx, dy) = (h.0 - e.0, h.1 - e.1);
        c.save();
        c.translate(h.0, h.1);
        c.rotate(dy.atan2(dx).to_degrees() + 90.0); // from here on the fingers point up
        let rim = col(mix(hex(look().light), self.glow, 0.5), 0.5 * self.lit());
        let point = self.sp.hraise.value > 0.35;
        let fingers: Vec<(P, P)> = [-4.2f32, -1.4, 1.4, 4.2].iter().enumerate().map(|(i, &x)| {
            let up = if point && i > 1 { 3.5 } else { look().fingers[i] };
            ((x, -1.0), (x * 1.25, -up))
        }).chain([((-4.0, 3.0), (-8.6, -0.6))]).collect();
        self.shapes(c, look().behind);
        let palm = || poly(&[(-6.4, -3.0), (6.4, -3.0), (6.8, 3.6), (4.2, 8.0), (-4.2, 8.0), (-6.8, 3.6)], true);
        for (tone, wide, edge) in [(rim, 5.8, 3.2), (ink, 4.4, 1.9), (self.shade(look().finger), 2.8, 0.0)] {
            for &(a, b) in &fingers {
                c.stroke(line(a, b), tone, wide);
            }
            if edge > 0.0 {
                c.stroke(palm(), tone, edge);
            }
        }
        self.shapes(c, look().hand);
        c.restore();
    }

    /// Pointed at: one light circles it.
    fn orb(&self, c: &mut Cv, cx: f32, cy: f32, orb: f32, back: bool) {
        let (rx, ry) = (50.0f32, 12.0f32);
        for i in (0..7).rev() {
            let a = self.t * 5.0 - i as f32 * 0.14;
            let (x, y) = (rx * a.cos(), ry * a.sin());
            if (y < 0.0) != back {
                continue;
            }
            let (px, py) = (cx + x, cy + 24.0 + y);
            if i == 0 {
                c.fill(ell(px, py, 7.0, 7.0), col(hex(look().accent), 0.35 * orb));
                c.fill(ell(px, py, 2.6, 2.6), col([255.0; 3], orb));
            } else {
                let r = 2.2 - i as f32 * 0.22;
                c.fill(ell(px, py, r, r), col(hex(look().accent), (1.0 - i as f32 / 7.0) * orb));
            }
        }
    }

    /// A task finished: a road, a thread or lightning runs out of the hand and plants a sign.
    fn strike_shot(&self, c: &mut Cv, since: f32) {
        let start = self.hand();
        let end = (112.0, 14.0);
        let grow = (since / 0.22).min(1.0);
        let fade = if since < 0.7 { 1.0 } else { (1.0 - (since - 0.7) / (STRIKE_S - 0.7)).max(0.0) };
        throw(c, start, end, grow, fade, 5.0, 6.0, since);
        sign(c, end, 11.0 * ((since - 0.2) / 0.16).clamp(0.0, 1.0), fade);
    }

    /// A warning sign opens round it: it asked first, or kept a No.
    fn shield_sign(&self, c: &mut Cv, cx: f32, cy: f32, f: f32) {
        let (r, a) = if self.reduced { (58.0, 0.6 * (1.0 - f)) } else { let e = 1.0 - (1.0 - f).powi(3); (46.0 + 16.0 * e, (1.0 - f).powf(1.5)) };
        let sign = |k: f32| poly(&look().sign.iter().map(|&(x, y)| (cx + r * k * x, cy + r * k * y)).collect::<Vec<P>>(), true);
        c.fill(sign(1.0), col(hex(look().warm), 0.10 * a));
        c.stroke(sign(1.0), col(hex(look().warm), 0.95 * a), 3.0);
        c.stroke(sign(0.9), col(hex(look().warm), 0.5 * a), 1.0);
    }

    fn zzz(&self, c: &mut Cv, cx: f32, cy: f32) {
        for i in 0..3 {
            let ph = (self.t * if self.reduced { 0.0 } else { 0.3 } + i as f32 / 3.0) % 1.0;
            let px = ((7.0 + 4.0 * ph) as i32) as f32 * 1.333;
            c.text("z", cx + 32.0 + 10.0 * ph, cy - 32.0 - 22.0 * ph - px * 0.3, px, col([170.0, 184.0, 192.0], 0.9 * (1.0 - ph)), Font::Semi, Align::Left, 0.0);
        }
    }

    fn badge_dot(&self, c: &mut Cv) {
        let txt = if self.badge < 100 { self.badge.to_string() } else { "99".into() };
        let wd = if txt.len() == 1 { 18.0 } else { 24.0 };
        c.fill(round_rect(98.0 - wd / 2.0, 18.0, wd, 18.0, 9.0), col(hex(look().warm), 1.0));
        c.stroke(round_rect(98.0 - wd / 2.0, 18.0, wd, 18.0, 9.0), col([20.0, 28.0, 34.0], 1.0), 2.0);
        c.text(&txt, 98.0, 27.0, 10.7, col([40.0, 26.0, 0.0], 1.0), Font::Semi, Align::Center, 0.0);
    }

    fn pill(&self, c: &mut Cv) {
        c.fill(round_rect(2.0, 108.0, 42.0, 18.0, 9.0), col([20.0, 28.0, 34.0], 0.94));
        c.stroke(round_rect(2.0, 108.0, 42.0, 18.0, 9.0), col(hex(look().light), 0.25), 1.0);
        c.text(&self.timer_text, 23.0, 117.0, 10.7, col(hex(look().light), 1.0), Font::Semi, Align::Center, 0.0);
    }
}

/// The character's mark (峠, a spider, a rune), `size` wide, centred on 0,0.
fn mark(c: &mut Cv, size: f32, colour: tiny_skia::Color) {
    c.save();
    let k = size / 1000.0;
    c.scale(k, k);
    c.translate(-500.0, -500.0);
    for shape in look().mark {
        c.fill(poly(shape, true), colour);
    }
    c.restore();
}

/// What the character sends out when something is finished, from `a` towards `b` (`grow` 0..1 of the
/// way). It may swing `bend` to each side: keep that much room around the line. `t` moves lightning.
#[allow(clippy::too_many_arguments)]
pub fn throw(c: &mut Cv, a: P, b: P, grow: f32, alpha: f32, width: f32, bend: f32, t: f32) {
    if alpha <= 0.0 || grow <= 0.0 {
        return;
    }
    let l = look();
    let (dx, dy) = (b.0 - a.0, b.1 - a.1);
    let n = (dx * dx + dy * dy).sqrt().max(1.0);
    let grow = grow.min(1.0);
    // a point `u` of the way along, `off` to the side
    let at = |u: f32, off: f32| (a.0 + dx * u - dy / n * off, a.1 + dy * u + dx / n * off);
    let ink = hex(l.ink);
    match l.shot {
        // a mountain road at night: slate between two lit edges, with a dashed centre line
        Shot::Road => {
            let pts: Vec<P> = (0..=48).map(|i| {
                let u = i as f32 / 48.0 * grow;
                at(u, bend * (u * std::f32::consts::TAU * 1.5).sin() * (1.0 - (2.0 * u - 1.0).powi(4)))
            }).collect();
            c.stroke(poly(&pts, false), col(ink, 0.55 * alpha), width * 1.35);
            c.stroke(poly(&pts, false), col(hex(l.accent), alpha), width);
            c.stroke(poly(&pts, false), col(hex("#1B262D"), alpha), width * 0.7);
            c.stroke_dash(poly(&pts, false), col(hex(l.light), 0.9 * alpha), width * 0.12, &[width, width * 0.8]);
        }
        // a thread that snaps tight, two finer ones wound round it
        Shot::Web => {
            let sag = bend * (1.0 - grow);
            let strand = |amp: f32, turns: f32| -> Vec<P> {
                (0..=32).map(|i| {
                    let u = i as f32 / 32.0;
                    at(u * grow, sag * (u * std::f32::consts::PI).sin() + amp * (u * std::f32::consts::PI * turns).sin())
                }).collect()
            };
            c.stroke(poly(&strand(0.0, 1.0), false), col(ink, 0.4 * alpha), width * 0.75);
            c.stroke(poly(&strand(0.0, 1.0), false), col(hex(l.accent), 0.55 * alpha), width * 0.5);
            c.stroke(poly(&strand(0.0, 1.0), false), col(hex(l.light), alpha), width * 0.24);
            for side in [-1.0, 1.0] {
                c.stroke(poly(&strand(side * width * 0.42, 9.0), false), col(hex(l.light), 0.75 * alpha), width * 0.1);
            }
        }
        // lightning: a new crooked path a few times a second, with two forks
        Shot::Bolt => {
            let mut rng = Rng::new(((t * 9.0) as u64 + 3).wrapping_mul(2_654_435_761));
            let (steps, mut pts) = (9, vec![a]);
            for i in 1..=steps {
                let u = i as f32 / steps as f32;
                if u > grow + 0.001 {
                    break;
                }
                pts.push(if i == steps { b } else { at(u, rng.range(-0.55, 0.55) * bend) });
            }
            let mut forks = Vec::new();
            for k in [3usize, 6] {
                if k + 1 < pts.len() {
                    let side = if rng.next() < 0.5 { -1.0 } else { 1.0 };
                    let u = k as f32 / steps as f32;
                    forks.push([pts[k], at(u + 0.08, side * bend * 0.6), at(u + 0.13, side * bend * 0.95)]);
                }
            }
            for (tone, a_, k) in [(ink, 0.35, 1.0), (hex(l.accent), 0.45, 0.72), (hex(l.accent), 1.0, 0.36), ([255.0; 3], 1.0, 0.16)] {
                c.stroke(poly(&pts, false), col(tone, a_ * alpha), width * k);
                for f in &forks {
                    c.stroke(poly(f, false), col(tone, a_ * alpha), width * k * 0.55);
                }
            }
        }
    }
}

/// The sign planted at the end of it, with the character's mark.
pub fn sign(c: &mut Cv, ctr: P, r: f32, alpha: f32) {
    if alpha <= 0.0 || r <= 0.0 {
        return;
    }
    let l = look();
    let ink = col(hex(l.ink), alpha);
    c.save();
    c.translate(ctr.0, ctr.1);
    let shape = |k: f32| poly(&l.sign.iter().map(|&(x, y)| (x * r * k, y * r * k)).collect::<Vec<P>>(), true);
    c.stroke(shape(1.0), ink, r * 0.22);
    c.fill(shape(1.0), col(hex(if l.shot == Shot::Web { l.light } else { l.warm }), alpha));
    c.stroke(shape(0.84), ink, r * 0.05);
    mark(c, r * if l.sign.len() == 4 { 0.95 } else { 1.15 }, ink);
    c.restore();
}

#[cfg(test)]
mod bench {
    use super::*;
    use std::time::Instant;

    #[test]
    #[ignore]
    fn parts_cost() {
        let fonts = Fonts::load();
        let mut face = Face::new(false, 7);
        face.badge = 35;
        face.step(0.03);
        let mut pm = tiny_skia::Pixmap::new(210, 210).unwrap();
        let n = 200;
        let mut time = |name: &str, f: &dyn Fn(&Face, &mut Cv)| {
            let t = Instant::now();
            for _ in 0..n {
                let mut c = Cv::new(&mut pm, &fonts);
                c.scale(1.5 * 1.09, 1.5 * 1.09);
                f(&face, &mut c);
            }
            println!("{name}: {:.3} ms", t.elapsed().as_secs_f64() * 1000.0 / n as f64);
        };
        time("glow", &|f, c| { let g = radial(60.0, 64.0, 56.0, &[(0.0, col(f.glow, 0.24)), (1.0, col(f.glow, 0.0))]); c.fill_shader(ell(60.0, 64.0, 56.0, 52.0), g); });
        time("ring", &|f, c| f.ring(c, 60.0, 64.0, 0.0));
        time("pilot", &|f, c| f.pilot(c, 0.0, 0.0));
        time("helmet", &|f, c| f.helmet(c));
        time("badge", &|f, c| f.badge_dot(c));
        time("one stroke line", &|_, c| c.stroke(line((10.0, 10.0), (100.0, 80.0)), col([255.0; 3], 1.0), 2.0));
        time("one fill ellipse", &|_, c| c.fill(ell(60.0, 60.0, 4.0, 4.0), col([255.0; 3], 1.0)));
        time("one clip", &|_, c| { c.save(); c.clip(ell(60.0, 60.0, 14.0, 14.0)); c.restore(); });
    }

    /// Every mood side by side, to look at: `FACE_SHEET=sheet.ppm cargo test face_sheet -- --ignored`.
    #[test]
    #[ignore]
    fn face_sheet() {
        let fonts = Fonts::load();
        set_look(&std::env::var("CHARACTER").unwrap_or_default());
        let mut sheet = tiny_skia::Pixmap::new(1200, 900).unwrap();
        sheet.fill(tiny_skia::Color::from_rgba8(18, 22, 27, 255));
        let mut c = Cv::new(&mut sheet, &fonts);
        for (i, mood) in ["idle", "listening", "thinking", "working", "needs_you", "happy", "worried", "asleep", "offline", "strike", "shield", "still"].into_iter().enumerate() {
            let mut face = Face::new(mood == "still", 7);
            match mood {
                "offline" => face.offline = true,
                "strike" | "shield" => {}
                "still" => face.set_mood("working"),
                m => face.set_mood(m),
            }
            face.hover = mood == "listening";
            face.badge = if mood == "needs_you" { 3 } else { 0 };
            for _ in 0..170 {
                face.step(1.0 / 60.0);
            }
            match mood {
                "strike" => face.strike(),
                "shield" => face.shield(),
                _ => {}
            }
            for _ in 0..27 {
                face.step(1.0 / 60.0);
            }
            c.save();
            c.translate((i % 4) as f32 * 300.0, (i / 4) as f32 * 300.0);
            face.paint(&mut c, 290.0, 290.0);
            c.restore();
        }
        drop(c);
        let mut ppm = b"P6 1200 900 255\n".to_vec(); // no png feature in the build; any image tool reads this
        ppm.extend(sheet.data().chunks(4).flat_map(|p| [p[0], p[1], p[2]]));
        std::fs::write(std::env::var("FACE_SHEET").expect("set FACE_SHEET to a file name"), ppm).unwrap();
    }
}
