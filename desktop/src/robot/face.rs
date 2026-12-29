//! Touge's look and motion (amrit/robot/face.py is the Qt twin: same poses, springs, timings).
//! A rider's full-face helmet floating over the desktop: midnight shell, the emblem on the brow,
//! racing-red chin, two headlight eyes behind the visor, a red scarf in the wind and one glove.
//! Eyes and edge light follow the mood colour. Drawn in a 120x128 box, scaled to fit.

use super::gfx::*;
use tiny_skia::{LineCap, Shader, StrokeDash};

pub const GOLD: &str = "#F5B82E";
pub const RED: &str = "#D7141A";
pub const WHITE: &str = "#F1ECE2";
const LAMP: &str = "#FFE7BE";
const INK: Rgb = [6.0, 7.0, 9.0];
const STRIKE_S: f32 = 1.1;
const SHIELD_S: f32 = 1.4;

/// The Touge emblem (1000 x 880 box), simplified for small sizes: the mountain and the T road.
const MOUNTAIN: &[&[P]] = &[
    &[(507.0, 52.0), (498.0, 49.0), (355.0, 284.0), (645.0, 284.0)],
    &[(8.0, 867.0), (8.0, 875.0), (15.0, 880.0), (253.0, 880.0), (261.0, 818.0), (288.0, 763.0), (331.0, 720.0), (383.0, 694.0), (551.0, 639.0), (555.0, 628.0), (494.0, 591.0), (454.0, 540.0), (439.0, 488.0), (439.0, 400.0), (286.0, 400.0)],
    &[(984.0, 880.0), (992.0, 875.0), (992.0, 866.0), (714.0, 400.0), (561.0, 400.0), (567.0, 484.0), (643.0, 529.0), (681.0, 584.0), (689.0, 622.0), (687.0, 662.0), (674.0, 699.0), (652.0, 732.0), (606.0, 766.0), (425.0, 835.0), (409.0, 853.0), (407.0, 880.0)],
];
const ROAD: &[&[P]] = &[
    &[(701.0, 300.0), (299.0, 300.0), (249.0, 384.0), (456.0, 384.0), (454.0, 481.0), (466.0, 529.0), (497.0, 572.0), (562.0, 611.0), (572.0, 632.0), (558.0, 653.0), (381.0, 711.0), (340.0, 733.0), (293.0, 784.0), (271.0, 850.0), (269.0, 880.0), (391.0, 880.0), (394.0, 847.0), (415.0, 823.0), (599.0, 751.0), (647.0, 713.0), (672.0, 659.0), (669.0, 599.0), (657.0, 571.0), (636.0, 544.0), (608.0, 523.0), (569.0, 507.0), (552.0, 490.0), (546.0, 469.0), (544.0, 384.0), (751.0, 384.0)],
];

fn glow(m: &str) -> &'static str {
    match m {
        "listening" => "#FF7A6B",
        "thinking" => "#CFE0EA",
        "needs_you" => GOLD,
        "happy" => "#FFFFFF",
        "worried" => "#FF9A3D",
        "asleep" => "#6A6E74",
        "working" => "#FF5A48",
        _ => LAMP,
    }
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

/// the glove: wrist x, wrist y, hand x, hand y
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
    wing: Spring,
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
    fn all(&mut self) -> [&mut Spring; 18] {
        [
            &mut self.eye, &mut self.eye_w, &mut self.look_x, &mut self.look_y, &mut self.tilt, &mut self.bob,
            &mut self.busy, &mut self.squash, &mut self.wing, &mut self.guard, &mut self.orb, &mut self.hraise,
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
                squash: Spring::new(0.0, 300.0, 18.0), wing: Spring::new(0.0, 220.0, 14.0),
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
            self.sp.wing.vel = 9.0;
        }
        if m == "needs_you" {
            self.nudge_at = self.t + 0.2;
        }
    }

    /// A task just finished: the glove points up and a road runs out from it.
    pub fn strike(&mut self) {
        self.flare_t = self.t;
        if self.reduced {
            return;
        }
        self.strike_t = self.t;
        self.sp.wing.vel = 12.0;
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
        sp.wing.target = if self.mood == "happy" { 0.8 } else { 0.0 };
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

    /// Where the finished-task road starts: the glove, in the 120x128 box.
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
            let g = radial(cx, cy - 10.0, 70.0, &[(0.0, col(hex(LAMP), 0.5 * fa)), (0.5, col(hex(RED), 0.2 * fa)), (1.0, col(hex(RED), 0.0))]);
            c.fill_shader(ell(cx, cy - 10.0, 70.0, 66.0), g);
        }
        let ga = if self.mood != "asleep" { 0.24 } else { 0.08 };
        let g = radial(cx, cy, 56.0, &[(0.0, col(self.glow, ga)), (1.0, col(self.glow, 0.0))]);
        c.fill_shader(ell(cx, cy, 56.0, 52.0), g);

        let busy = self.sp.busy.value.clamp(0.0, 1.0);
        let orb = self.sp.orb.value.clamp(0.0, 1.0);
        let rest = self.sp.hrest.value.clamp(0.0, 1.0);
        self.contours(c, cx, cy, busy);
        if busy > 0.01 {
            self.road_ring(c, cx, cy, busy, true);
        }
        if orb > 0.01 {
            self.orb(c, cx, cy, orb, true);
        }
        self.rider(c, bob + breathe, rest);
        if busy > 0.01 {
            self.road_ring(c, cx, cy, busy, false);
            if self.mood == "thinking" && !rm {
                self.lights(c, cx, cy, busy);
            }
        }
        if orb > 0.01 {
            self.orb(c, cx, cy, orb, false);
        }
        if (0.0..STRIKE_S).contains(&since) {
            self.strike_road(c, since);
        }
        if self.t - self.shield_t < SHIELD_S {
            self.shield_sign(c, cx, cy, (self.t - self.shield_t) / SHIELD_S);
        }
        if self.privacy {
            c.fill(ell(16.0, 118.0, 2.6, 2.6), col(hex(GOLD), 1.0)); // local-only mode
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

    /// How far contour line `q` lies from the centre at angle `a`.
    fn contour(&self, q: usize, a: f32) -> f32 {
        let turn = if self.reduced { 0.0 } else { self.t * 0.12 };
        let k = q as f32;
        (30.0 + k * 6.5) * (1.0 + (0.03 + 0.012 * k) * (a * 3.0 + turn + k * 0.4).sin() + 0.014 * k * (a * 2.0 - turn + 1.3).sin())
    }

    /// The mountain behind it, as on a survey map.
    fn contours(&self, c: &mut Cv, cx: f32, cy: f32, busy: f32) {
        let a = if self.offline { 0.10 } else { 0.20 + 0.08 * busy };
        for q in 1..5 {
            let pts: Vec<P> = (0..36).map(|i| {
                let g = i as f32 * std::f32::consts::TAU / 36.0;
                let r = self.contour(q, g);
                (cx + r * g.cos(), cy + r * g.sin())
            }).collect();
            let heavy = q == 2;
            c.stroke_butt(poly(&pts, true), col(hex(WHITE), if heavy { a * 1.5 } else { a }), if heavy { 1.0 } else { 0.7 });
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

    fn rider(&self, c: &mut Cv, oy: f32, rest: f32) {
        let sq = self.sp.squash.value * 0.03;
        c.save();
        c.translate(60.0, 98.0 + oy + 3.0 * rest);
        c.rotate(self.sway());
        c.scale(1.0 + sq, 1.0 - sq);
        c.translate(0.0, -36.0);
        self.scarf(c, rest);
        self.helmet(c);
        c.restore();
        c.save();
        c.translate(0.0, oy);
        self.glove(c);
        c.restore();
    }

    /// Two tails of a red scarf: they stream back when it is busy and hang when it sleeps.
    fn scarf(&self, c: &mut Cv, rest: f32) {
        let wind = if self.reduced { 0.3 } else { 0.35 + 0.65 * self.sp.busy.value.clamp(0.0, 1.0) + 0.4 * self.sp.wing.value.max(0.0) } * (1.0 - 0.8 * rest);
        let ink = col(INK, 1.0);
        for (k, len, w, tone) in [(1.0f32, 34.0f32, 7.5f32, "#8F0C11"), (0.0, 40.0, 8.5, RED)] {
            let (dx, dy) = (-(0.35 + 0.65 * wind), 0.75 - 0.6 * wind + k * 0.16);
            let n = (dx * dx + dy * dy).sqrt();
            let (dx, dy) = (dx / n, dy / n);
            let (mut up, mut low) = (Vec::new(), Vec::new());
            for i in 0..=8 {
                let u = i as f32 / 8.0;
                let wave = if self.reduced { 0.0 } else { (u * 5.0 - self.t * (4.0 + 7.0 * wind) + k * 1.7).sin() * 4.5 * u };
                let (x, y) = (-12.0 + dx * len * u - dy * wave, 33.0 + dy * len * u + dx * wave);
                let half = w * (0.42 + 0.2 * u);
                up.push((x + dy * half, y - dx * half));
                low.push((x - dy * half, y + dx * half));
            }
            low.reverse();
            up.extend(low);
            c.stroke(poly(&up, true), ink, 2.4);
            c.fill(poly(&up, true), self.shade(tone));
        }
        let wrap = round_rect(-23.0, 27.0, 46.0, 13.0, 6.5);
        c.stroke(wrap.clone(), ink, 2.6);
        c.fill(wrap, self.shade(RED));
        c.stroke(quad((-17.0, 36.0), (2.0, 39.5), (18.0, 34.5)), self.shade("#8F0C11"), 1.4);
    }

    fn helmet(&self, c: &mut Cv) {
        let ink = col(INK, 1.0);
        let d = self.lit();
        let (lx, ly) = (self.sp.look_x.value, self.sp.look_y.value);
        let shell = || {
            let mut pb = tiny_skia::PathBuilder::new();
            pb.move_to(0.0, -37.0);
            pb.cubic_to(23.0, -37.0, 37.0, -22.0, 37.0, 0.0);
            pb.cubic_to(37.0, 14.0, 34.0, 24.0, 24.0, 31.0);
            pb.quad_to(14.0, 36.0, 0.0, 36.0);
            pb.quad_to(-14.0, 36.0, -24.0, 31.0);
            pb.cubic_to(-34.0, 24.0, -37.0, 14.0, -37.0, 0.0);
            pb.cubic_to(-37.0, -22.0, -23.0, -37.0, 0.0, -37.0);
            pb.close();
            pb.finish()
        };
        c.stroke(shell(), col(mix(hex(WHITE), self.glow, 0.45), 0.55 * d), 5.0); // edge light, so black reads on black
        c.stroke(shell(), ink, 3.2);
        let k = |v: [f32; 3]| col([v[0] * d, v[1] * d, v[2] * d], 1.0);
        c.fill_shader(shell(), radial(-13.0 + lx * 3.0, -24.0, 72.0, &[(0.0, k([92.0, 98.0, 106.0])), (0.3, k([44.0, 48.0, 54.0])), (1.0, k([14.0, 16.0, 19.0]))]));
        c.save();
        c.clip(shell());
        // racing-red jaw, with a white pinstripe over it
        for s in [-1.0f32, 1.0] {
            c.fill(poly(&[(s * 40.0, 4.0), (s * 27.0, 17.0), (s * 11.0, 21.0), (s * 7.0, 38.0), (s * 40.0, 38.0)], true), self.shade(RED));
            c.stroke(poly(&[(s * 40.0, 1.0), (s * 27.0, 14.5), (s * 9.0, 18.8)], false), self.shade(WHITE), 1.3);
        }
        for y in [25.0, 29.0] {
            c.stroke(line((-4.5, y), (4.5, y)), ink, 1.9); // chin vents
        }
        c.restore();
        // the emblem on the brow, sliding a little as it looks round
        c.save();
        c.translate(lx * 2.4, -26.0 + ly);
        emblem(c, 19.0, self.shade(WHITE), self.shade(RED));
        c.restore();
        let visor = || {
            let mut pb = tiny_skia::PathBuilder::new();
            pb.move_to(-28.0, -12.0);
            pb.quad_to(0.0, -18.0, 28.0, -12.0);
            pb.cubic_to(33.0, -6.0, 33.0, 4.0, 28.0, 10.0);
            pb.quad_to(17.0, 15.0, 0.0, 15.0);
            pb.quad_to(-17.0, 15.0, -28.0, 10.0);
            pb.cubic_to(-33.0, 4.0, -33.0, -6.0, -28.0, -12.0);
            pb.close();
            pb.finish()
        };
        c.stroke(visor(), self.shade("#5A5F66"), 3.0);
        c.fill_shader(visor(), linear((0.0, -16.0), (0.0, 15.0), &[(0.0, col([24.0, 27.0, 32.0], 1.0)), (0.5, col([7.0, 8.0, 10.0], 1.0)), (1.0, col([30.0, 10.0, 12.0], 1.0))]));
        c.save();
        c.clip(visor());
        c.fill(poly(&[(-27.0, -20.0), (-15.0, -20.0), (-25.0, 18.0), (-37.0, 18.0)], true), col([255.0; 3], 0.06));
        c.fill(poly(&[(-11.0, -20.0), (-8.0, -20.0), (-18.0, 18.0), (-21.0, 18.0)], true), col([255.0; 3], 0.05));
        self.eyes(c, lx * 6.0, -1.0 + ly * 3.0);
        c.restore();
        for s in [-1.0f32, 1.0] {
            c.fill(ell(s * 33.5, -1.0, 2.6, 2.6), self.shade("#7D838B")); // visor pivots
            c.stroke(ell(s * 33.5, -1.0, 2.6, 2.6), ink, 0.9);
        }
    }

    /// Two headlights: tall when awake, narrowed when busy, arcs when happy, a line when asleep.
    fn eyes(&self, c: &mut Cv, cx: f32, cy: f32) {
        let sp = &self.sp;
        let open = (sp.eye.value * (1.0 - self.blink)).max(0.0);
        let ew = 8.6 * sp.eye_w.value;
        let flare = self.t - self.flare_t < 0.6;
        let colr = if self.offline { [120.0, 124.0, 130.0] } else if flare { [255.0; 3] } else { self.glow };
        let glint = self.t < self.spark_until;
        for side in [-1.0f32, 1.0] {
            c.save();
            c.translate(cx + side * 11.5, cy);
            c.rotate(side * (sp.tilt.value + 12.0 * sp.guard.value + 9.0 * sp.busy.value));
            if self.mood == "happy" {
                c.stroke(quad((-5.5, 3.0), (0.0, -6.5), (5.5, 3.0)), col(colr, 0.35), 6.0);
                c.stroke(quad((-5.5, 3.0), (0.0, -6.5), (5.5, 3.0)), col(colr, 1.0), 3.0);
            } else if open < 0.12 {
                c.stroke(line((-5.0, 2.0), (5.0, 2.0)), col(colr, 0.85), 2.0);
            } else {
                let h = 15.0 * open;
                c.fill_shader(ell(0.0, 0.0, ew * 1.5, h * 0.95), radial(0.0, 0.0, ew * 1.5, &[(0.0, col(colr, 0.45)), (1.0, col(colr, 0.0))]));
                let g = linear((0.0, -h / 2.0), (0.0, h / 2.0), &[(0.0, col([255.0; 3], 1.0)), (1.0, col(colr, 1.0))]);
                c.fill_shader(round_rect(-ew / 2.0, -h / 2.0, ew, h, 4.0), g);
            }
            if glint && side > 0.0 {
                let k = 1.0 - ((self.spark_until - self.t) / 0.22 * 2.0 - 1.0).abs();
                let (gx, gy) = (ew / 2.0 - 1.0, -5.0);
                let w = col([255.0; 3], k);
                c.stroke(line((gx - 4.0 * k, gy), (gx + 4.0 * k, gy)), w, 1.0);
                c.stroke(line((gx, gy - 4.0 * k), (gx, gy + 4.0 * k)), w, 1.0);
            }
            c.restore();
        }
    }

    fn glove(&self, c: &mut Cv) {
        let ink = col(INK, 1.0);
        let (e, h) = self.free_hand();
        let (dx, dy) = (h.0 - e.0, h.1 - e.1);
        c.save();
        c.translate(h.0, h.1);
        c.rotate(dy.atan2(dx).to_degrees() + 90.0); // from here on the fingers point up
        let rim = col(mix(hex(WHITE), self.glow, 0.45), 0.5 * self.lit());
        let point = self.sp.hraise.value > 0.35;
        let fingers: Vec<(P, P)> = [-4.2f32, -1.4, 1.4, 4.2].iter().enumerate().map(|(i, &x)| {
            let up = if point && i > 1 { 3.5 } else { [8.0, 9.6, 9.2, 7.4][i] };
            ((x, -1.0), (x * 1.25, -up))
        }).chain([((-4.0, 3.0), (-8.6, -0.6))]).collect();
        let palm = || round_rect(-6.2, -3.5, 12.4, 11.5, 4.5);
        for &(a, b) in &fingers {
            c.stroke(line(a, b), rim, 6.0);
        }
        c.stroke(palm(), rim, 3.4);
        for &(a, b) in &fingers {
            c.stroke(line(a, b), ink, 4.4);
        }
        c.stroke(palm(), ink, 1.8);
        for &(a, b) in &fingers {
            c.stroke(line(a, b), self.shade("#343940"), 2.9);
        }
        c.fill(palm(), self.shade("#343940"));
        c.fill(round_rect(-4.0, -1.8, 8.0, 3.4, 1.6), self.shade(WHITE)); // knuckle guard
        let cuff = round_rect(-7.0, 7.0, 14.0, 6.0, 2.2);
        c.stroke(cuff.clone(), ink, 1.8);
        c.fill(cuff, self.shade(RED));
        c.restore();
    }

    /// Busy: a mountain road running round it (far side behind the helmet, near side in front).
    /// The tail light's fade is drawn as short segments (tiny-skia has no sweep gradient).
    fn road_ring(&self, c: &mut Cv, cx: f32, cy: f32, busy: f32, back: bool) {
        let (rx, ry) = (54.0f32, 15.0f32);
        let speed = if self.mood == "working" { 300.0 } else { 160.0 };
        let ang = if self.reduced { 35.0 } else { (self.t * speed) % 360.0 };
        c.save();
        c.translate(cx, cy + 22.0);
        c.rotate(-8.0);
        c.scale(1.0, if back { -1.0 } else { 1.0 });
        // half an ellipse as a line: the other half is drawn by the other call
        let half: Vec<P> = (0..=24).map(|i| { let a = (i as f32 * 7.5).to_radians(); (rx * a.cos(), ry * a.sin()) }).collect();
        c.stroke_butt(poly(&half, false), col([44.0, 48.0, 53.0], 0.95 * busy), 6.4);
        let run = if self.reduced { 0.0 } else { self.t * 40.0 * if back { -1.0 } else { 1.0 } };
        c.stroke_full(poly(&half, false), Shader::SolidColor(col(hex(WHITE), 0.7 * busy)), 0.9, LineCap::Butt, StrokeDash::new(vec![5.0, 4.0], run.rem_euclid(9.0)));
        c.scale(1.0, if back { -1.0 } else { 1.0 });
        let at = |deg: f32| { let a = deg.to_radians(); (rx * a.cos(), ry * a.sin()) };
        for i in 0..22 {
            let (d0, d1) = (ang - i as f32 * 6.0, ang - (i + 1) as f32 * 6.0);
            let (p, q) = (at(d0), at(d1));
            if (p.1 + q.1 < 0.0) == back {
                c.stroke(line(p, q), col(hex("#FF2A26"), busy * (1.0 - i as f32 / 22.0)), 2.6);
            }
        }
        let hp = at(ang);
        if (hp.1 < 0.0) == back {
            c.fill(ell(hp.0, hp.1, 6.5, 6.5), col(hex(LAMP), 0.35 * busy));
            c.fill(ell(hp.0, hp.1, 2.6, 2.6), col([255.0; 3], busy));
        }
        c.restore();
    }

    /// Thinking: headlights running along the contour lines, each with its tail light.
    fn lights(&self, c: &mut Cv, cx: f32, cy: f32, busy: f32) {
        for q in 1..5usize {
            let dir = if q % 2 == 1 { 1.0 } else { -1.0 };
            let head = dir * self.t * (2.0 - q as f32 * 0.2) + q as f32 * 2.1;
            let at = |a: f32| { let r = self.contour(q, a); (cx + r * a.cos(), cy + r * a.sin()) };
            for i in 0..7 {
                let a = head - dir * i as f32 * 0.07;
                c.stroke(line(at(a), at(a - dir * 0.07)), col(hex(RED), busy * (1.0 - i as f32 / 7.0)), 1.8);
            }
            let p = at(head);
            c.fill(ell(p.0, p.1, 1.9, 1.9), col(hex(LAMP), busy));
        }
    }

    /// Pointed at: one headlight circles it.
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
                c.fill(ell(px, py, 7.0, 7.0), col(hex(LAMP), 0.3 * orb));
                c.fill(ell(px, py, 2.6, 2.6), col([255.0; 3], orb));
            } else {
                let r = 2.2 - i as f32 * 0.22;
                c.fill(ell(px, py, r, r), col(hex("#FF2A26"), (1.0 - i as f32 / 7.0) * orb));
            }
        }
    }

    fn strike_road(&self, c: &mut Cv, since: f32) {
        let start = self.hand();
        let end = (112.0, 14.0);
        let grow = (since / 0.22).min(1.0);
        let fade = if since < 0.7 { 1.0 } else { (1.0 - (since - 0.7) / (STRIKE_S - 0.7)).max(0.0) };
        draw_road(c, start, end, grow, fade, 5.0, 6.0);
        road_sign(c, end, 11.0 * ((since - 0.2) / 0.16).clamp(0.0, 1.0), fade);
    }

    /// A warning sign opens round it: it asked first, or kept a No.
    fn shield_sign(&self, c: &mut Cv, cx: f32, cy: f32, f: f32) {
        let (r, a) = if self.reduced { (58.0, 0.6 * (1.0 - f)) } else { let e = 1.0 - (1.0 - f).powi(3); (46.0 + 16.0 * e, (1.0 - f).powf(1.5)) };
        let sign = |k: f32| poly(&[(cx, cy - r * k), (cx + r * k, cy), (cx, cy + r * k), (cx - r * k, cy)], true);
        c.fill(sign(1.0), col(hex(GOLD), 0.10 * a));
        c.stroke(sign(1.0), col(hex(GOLD), 0.95 * a), 3.0);
        c.stroke(sign(0.9), col(hex(GOLD), 0.5 * a), 1.0);
    }

    fn zzz(&self, c: &mut Cv, cx: f32, cy: f32) {
        for i in 0..3 {
            let ph = (self.t * if self.reduced { 0.0 } else { 0.3 } + i as f32 / 3.0) % 1.0;
            let px = ((7.0 + 4.0 * ph) as i32) as f32 * 1.333;
            c.text("z", cx + 32.0 + 10.0 * ph, cy - 32.0 - 22.0 * ph - px * 0.3, px, col([176.0, 172.0, 163.0], 0.9 * (1.0 - ph)), Font::Semi, Align::Left, 0.0);
        }
    }

    fn badge_dot(&self, c: &mut Cv) {
        let txt = if self.badge < 100 { self.badge.to_string() } else { "99".into() };
        let wd = if txt.len() == 1 { 18.0 } else { 24.0 };
        c.fill(round_rect(98.0 - wd / 2.0, 18.0, wd, 18.0, 9.0), col(hex(GOLD), 1.0));
        c.stroke(round_rect(98.0 - wd / 2.0, 18.0, wd, 18.0, 9.0), col([18.0, 20.0, 23.0], 1.0), 2.0);
        c.text(&txt, 98.0, 27.0, 10.7, col([40.0, 26.0, 0.0], 1.0), Font::Semi, Align::Center, 0.0);
    }

    fn pill(&self, c: &mut Cv) {
        c.fill(round_rect(2.0, 108.0, 42.0, 18.0, 9.0), col([18.0, 20.0, 23.0], 0.94));
        c.stroke(round_rect(2.0, 108.0, 42.0, 18.0, 9.0), col(hex(WHITE), 0.25), 1.0);
        c.text(&self.timer_text, 23.0, 117.0, 10.7, col(hex(WHITE), 1.0), Font::Semi, Align::Center, 0.0);
    }
}

/// The emblem, `size` wide, centred on 0,0.
pub fn emblem(c: &mut Cv, size: f32, mountain: tiny_skia::Color, road: tiny_skia::Color) {
    c.save();
    let k = size / 1000.0;
    c.scale(k, k);
    c.translate(-500.0, -465.0);
    for (shape, colour) in MOUNTAIN.iter().map(|s| (s, mountain)).chain(ROAD.iter().map(|s| (s, road))) {
        c.fill(poly(shape, true), colour);
    }
    c.restore();
}

/// A red mountain road with a dashed centre line, winding from `a` towards `b` (`grow` 0..1 of
/// the way). `bend` is how far it swings to each side; keep that much room around the line.
pub fn draw_road(c: &mut Cv, a: P, b: P, grow: f32, alpha: f32, width: f32, bend: f32) {
    if alpha <= 0.0 || grow <= 0.0 {
        return;
    }
    let (dx, dy) = (b.0 - a.0, b.1 - a.1);
    let n = (dx * dx + dy * dy).sqrt().max(1.0);
    let pts: Vec<P> = (0..=48).map(|i| {
        let u = i as f32 / 48.0 * grow.min(1.0);
        let off = bend * (u * std::f32::consts::TAU * 1.5).sin() * (1.0 - (2.0 * u - 1.0).powi(4));
        (a.0 + dx * u - dy / n * off, a.1 + dy * u + dx / n * off)
    }).collect();
    c.stroke(poly(&pts, false), col(INK, 0.55 * alpha), width * 1.35);
    c.stroke(poly(&pts, false), col(hex(RED), alpha), width);
    c.stroke_dash(poly(&pts, false), col(hex(WHITE), 0.9 * alpha), width * 0.12, &[width, width * 0.8]);
}

/// The route sign planted at the end of that road.
pub fn road_sign(c: &mut Cv, ctr: P, r: f32, alpha: f32) {
    if alpha <= 0.0 || r <= 0.0 {
        return;
    }
    let ink = col(INK, alpha);
    c.save();
    c.translate(ctr.0, ctr.1);
    let sign = |k: f32| poly(&[(0.0, -r * k), (r * k, 0.0), (0.0, r * k), (-r * k, 0.0)], true);
    c.stroke(sign(1.0), ink, r * 0.22);
    c.fill(sign(1.0), col(hex(GOLD), alpha));
    c.stroke(sign(0.84), ink, r * 0.05);
    emblem(c, r * 0.95, ink, ink);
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
        time("contours", &|f, c| f.contours(c, 60.0, 64.0, 0.0));
        time("rider", &|f, c| f.rider(c, 0.0, 0.0));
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
