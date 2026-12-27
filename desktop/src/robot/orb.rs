//! The assistant animation: what appears low in the middle of the screen while Akshaya listens,
//! thinks and speaks. A faceted crystal burns in the middle of an angular lattice, in Akshaya's
//! red and black: its facets open with the user's voice, close and spin while she thinks, and
//! pulse while she talks. Only drawing and motion live here; `mod.rs` owns the window.

use super::face::SILK;
use super::gfx::*;
use std::f32::consts::TAU;
use std::cell::RefCell;
use tiny_skia::{PathBuilder, Pixmap};

pub const W: f32 = 460.0;
pub const H: f32 = 392.0;
const C: P = (W / 2.0, 158.0);
const RED: Rgb = [255.0, 46.0, 77.0];
const HOT: Rgb = [255.0, 150.0, 164.0];
const DEEP: Rgb = [122.0, 8.0, 30.0];
const INK: Rgb = [9.0, 5.0, 10.0];
const NODES: usize = 9;
const RINGS: [f32; 4] = [50.0, 65.0, 81.0, 97.0];
const BARS: usize = 72;
const TEXT_W: f32 = 400.0;

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Mode {
    Listening,
    Thinking,
    Speaking,
}

pub struct Orb {
    mode: Mode,
    /// how much of each mode is showing (they cross-fade)
    mix: [f32; 3],
    /// 0 hidden .. 1 fully open
    open: f32,
    leaving: bool,
    t: f32,
    turn: f32,
    spin: f32,
    gem: Vec<[V; 3]>,
    level: f32,
    heard: f32,
    words: String,
    title: Option<&'static str>,
    reduced: bool,
    /// the dark glass, drawn once: its soft edge is the dearest part of a frame
    glass: RefCell<Option<Pixmap>>,
}

fn at(r: f32, a: f32) -> P {
    (C.0 + r * a.cos(), C.1 + r * a.sin())
}

fn arc(pb: &mut PathBuilder, r: f32, from: f32, sweep: f32) {
    let n = (sweep.abs() / 0.12).ceil().max(2.0) as usize;
    for i in 0..=n {
        let p = at(r, from + sweep * i as f32 / n as f32);
        if i == 0 {
            pb.move_to(p.0, p.1)
        } else {
            pb.line_to(p.0, p.1)
        }
    }
}

type V = [f32; 3];

fn dot(a: V, b: V) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

/// The 20 facets of an icosahedron with corners at distance 1.
fn gem() -> Vec<[V; 3]> {
    let (a, b) = (0.525_731_1_f32, 0.850_650_8_f32);
    let mut v: Vec<V> = Vec::new();
    for (x, y) in [(a, b), (a, -b), (-a, b), (-a, -b)] {
        v.extend([[0.0, x, y], [x, y, 0.0], [y, 0.0, x]]);
    }
    let near = |p: V, q: V| dot(p, q) > 0.4; // neighbours: cos 63 degrees = 0.447
    let mut out = Vec::new();
    for i in 0..12 {
        for j in i + 1..12 {
            for k in j + 1..12 {
                if near(v[i], v[j]) && near(v[j], v[k]) && near(v[i], v[k]) {
                    out.push([v[i], v[j], v[k]]);
                }
            }
        }
    }
    out
}

impl Orb {
    pub fn new(reduced: bool) -> Self {
        Orb {
            mode: Mode::Listening,
            mix: [1.0, 0.0, 0.0],
            open: 0.0,
            leaving: false,
            t: 0.0,
            turn: 0.0,
            spin: 0.6,
            gem: gem(),
            level: 0.0,
            heard: 0.0,
            words: String::new(),
            title: None,
            reduced,
            glass: RefCell::new(None),
        }
    }

    pub fn set(&mut self, mode: Mode) {
        self.leaving = false;
        self.mode = mode;
        self.title = None;
    }

    pub fn leave(&mut self) {
        self.leaving = true;
    }

    /// Loudness of the last bit of the user's voice, 0..1.
    pub fn hear(&mut self, level: f32) {
        self.heard = self.heard.max(level.clamp(0.0, 1.0));
    }

    pub fn say(&mut self, words: &str) {
        self.words = words.split_whitespace().collect::<Vec<_>>().join(" ");
    }

    /// A last message under its own title, until the next `set`. It shows from its beginning.
    pub fn note(&mut self, title: &'static str, words: &str) {
        self.title = Some(title);
        self.say(words);
    }

    /// One step of motion; false once it has gone.
    pub fn step(&mut self, dt: f32) -> bool {
        let dt = dt.clamp(0.0, 0.1);
        self.t += dt;
        let speed = if self.leaving { -4.5 } else { 3.2 };
        self.open = (self.open + speed * dt).clamp(0.0, 1.0);
        for (i, m) in [Mode::Listening, Mode::Thinking, Mode::Speaking].iter().enumerate() {
            let to = if *m == self.mode { 1.0 } else { 0.0 };
            self.mix[i] += (to - self.mix[i]) * (1.0 - (-7.0 * dt).exp());
        }
        self.heard *= (-3.5 * dt).exp();
        // Windows doesn't tell how loud its voice is, so her speech gets a talking rhythm
        let t = self.t;
        let talk = (0.35 + 0.4 * (t * 9.7).sin().abs() + 0.25 * (t * 15.1 + 1.0).sin().abs()) * (0.6 + 0.4 * (t * 2.3).sin());
        let to = self.mix[0] * self.heard + self.mix[2] * talk.max(0.08);
        let k = if to > self.level { 22.0 } else { 8.0 };
        self.level += (to - self.level) * (1.0 - (-k * dt).exp());
        if !self.reduced {
            self.spin += dt * (0.55 + 3.2 * self.mix[1] + 0.35 * self.mix[2]);
            self.turn += dt * (0.10 + 1.15 * self.mix[1] + 0.12 * self.mix[2]);
        }
        !(self.leaving && self.open <= 0.0)
    }

    pub fn paint(&self, c: &mut Cv) {
        let o = 1.0 - (1.0 - self.open).powi(3);
        c.save();
        c.alpha = o;
        let think = self.mix[1];
        let lv = self.level;
        self.glass(c, o);
        // it all unfolds from the core and settles
        let grow = if self.reduced { 1.0 } else { 1.0 + 0.10 * (o * std::f32::consts::PI).sin() - (1.0 - o) * 0.75 };
        c.save();
        c.translate(C.0 * (1.0 - grow), C.1 * (1.0 - grow));
        c.scale(grow, grow);
        self.halo(c, lv, think);
        self.lattice(c, lv, think);
        self.core(c, lv, think);
        c.restore();
        self.text(c);
        c.restore();
    }

    /// Dark glass under everything, so it reads on a white window too. The canvas is still empty.
    fn glass(&self, c: &mut Cv, o: f32) {
        let mut kept = self.glass.borrow_mut();
        if kept.as_ref().is_none_or(|g| g.width() != c.pm.width() || g.height() != c.pm.height()) {
            *kept = Pixmap::new(c.pm.width(), c.pm.height()).map(|mut pm| {
                let mut g = Cv::new(&mut pm, c.fonts);
                g.ts = c.ts;
                let s = radial(C.0, C.1, 156.0, &[(0.0, col(INK, 0.95)), (0.9, col(INK, 0.9)), (0.93, col(INK, 0.5)), (1.0, col(INK, 0.0))]);
                g.fill_shader(ell(C.0, C.1, 156.0, 156.0), s);
                pm
            });
        }
        let Some(g) = kept.as_ref() else { return };
        if o >= 0.999 {
            c.pm.data_mut().copy_from_slice(g.data());
        } else {
            let k = (o * 256.0) as u32;
            for (to, from) in c.pm.data_mut().iter_mut().zip(g.data()) {
                *to = ((*from as u32 * k) >> 8) as u8; // premultiplied: every channel alike
            }
        }
    }

    /// Voice bars and the turning outer frame.
    fn halo(&self, c: &mut Cv, lv: f32, think: f32) {
        let mut quiet = PathBuilder::new();
        let mut loud = PathBuilder::new();
        for i in 0..BARS {
            let f = i as f32 / BARS as f32;
            // mirrored left and right, so it reads as one voice
            let m = (f * 2.0 - 1.0).abs();
            let wave = (0.5 + 0.5 * (m * 17.0 - self.t * 7.0).sin()) * (0.55 + 0.45 * (m * 41.0 + self.t * 11.0).sin());
            let len = 2.0 + lv * (7.0 + 25.0 * wave.abs()) * (1.0 - 0.8 * think);
            let a = f * TAU + TAU / 4.0;
            let (p, q) = (at(104.0, a), at(104.0 + len, a));
            let pb = if len > 13.0 { &mut loud } else { &mut quiet };
            pb.move_to(p.0, p.1);
            pb.line_to(q.0, q.1);
        }
        c.stroke(quiet.finish(), col(RED, 0.75), 2.2);
        c.stroke(loud.finish(), col(HOT, 0.95), 2.2);
        let mut thin = PathBuilder::new();
        let mut thick = PathBuilder::new();
        for i in 0..3 {
            let a = -self.turn * 0.8 + i as f32 * TAU / 3.0;
            arc(&mut thin, 140.0, a, 1.35);
            arc(&mut thick, 140.0, a + 1.5, 0.22 + 0.25 * think);
        }
        c.stroke(thin.finish(), col(RED, 0.35), 1.0);
        c.stroke(thick.finish(), col(RED, 0.9), 3.0);
        if think > 0.02 {
            // two comets chase each other while she thinks
            for i in 0..2 {
                let head = self.turn * 2.6 + i as f32 * TAU / 2.0;
                for s in 0..6 {
                    let mut pb = PathBuilder::new();
                    arc(&mut pb, 122.0, head - 0.17 * (s + 1) as f32, 0.17);
                    c.stroke_butt(pb.finish(), col(mix(HOT, RED, s as f32 / 5.0), think * (1.0 - s as f32 / 6.0)), 3.4 - 0.4 * s as f32);
                }
                let p = at(122.0, head);
                c.fill(ell(p.0, p.1, 3.6, 3.6), col(SILK_RGB, think));
            }
        }
    }

    /// Nested polygons braced into triangles. Voice shakes it, thinking pulls it in, speech
    /// runs outward through it.
    fn lattice(&self, c: &mut Cv, lv: f32, think: f32) {
        let still = self.reduced;
        let node = |k: usize, i: usize| {
            let step = TAU / NODES as f32;
            let a = self.turn * 0.35 + (i as f32 + 0.5 * k as f32) * step;
            let i = (i % NODES) as f32;
            let wave = if still { 0.0 } else { (k as f32 * 1.7 - self.t * 9.0 + i * 0.7).sin() };
            let pull = 0.10 * think * (0.6 + 0.4 * (self.t * 3.0 + i).sin());
            at(RINGS[k] * (1.0 - pull) + lv * 5.0 * wave, a)
        };
        let mut braces = PathBuilder::new();
        for k in 0..RINGS.len() - 1 {
            for i in 0..NODES {
                let p = node(k, i);
                // the next ring is turned by half a step: node i + 0 is ahead, i - 1 behind
                for q in [node(k + 1, i), node(k + 1, i + NODES - 1)] {
                    braces.move_to(p.0, p.1);
                    braces.line_to(q.0, q.1);
                }
            }
        }
        c.stroke(braces.finish(), col(RED, 0.30 + 0.25 * lv), 0.9);
        for k in 0..RINGS.len() {
            let pts: Vec<P> = (0..NODES).map(|i| node(k, i)).collect();
            // a bright band runs outward while there is a voice, inward while she thinks
            let run = if think > 0.5 { self.t * 1.3 } else { -self.t * 1.6 };
            let band = if still { 0.5 } else { 0.5 + 0.5 * (k as f32 * 1.4 + run * 3.0).sin() };
            let glow = 0.38 + 0.6 * band * (0.25 + lv.max(think * 0.8));
            c.stroke(poly(&pts, true), col(mix(RED, HOT, band * lv.max(think * 0.6)), glow), 1.2 + 0.7 * band);
        }
        let mut lights = PathBuilder::new();
        for i in (0..NODES).step_by(3) {
            for k in [1, 3] {
                let p = node(k, i + k);
                lights.push_circle(p.0, p.1, 1.8 + 1.2 * lv);
            }
        }
        c.fill(lights.finish(), col(SILK_RGB, 0.85));
    }

    /// The crystal. Its facets part to let the light out, and shut tight while she thinks.
    fn core(&self, c: &mut Cv, lv: f32, think: f32) {
        let beat = if self.reduced { 0.5 } else { 0.5 + 0.5 * (self.t * (2.0 + 2.5 * think)).sin() };
        let glow = 0.42 + 0.35 * lv + 0.12 * beat;
        let g = radial(C.0, C.1, 68.0, &[(0.0, col(RED, glow)), (0.55, col(RED, glow * 0.45)), (1.0, col(RED, 0.0))]);
        c.fill_shader(ell(C.0, C.1, 68.0, 68.0), g);
        let r = 31.0 - 4.0 * think + 1.0 * beat + 5.0 * lv * self.mix[2];
        let apart = (0.07 + 0.42 * lv * self.mix[0] + 0.16 * lv * self.mix[2]) * (1.0 - think);
        // the fire inside
        let f = r * (0.80 + 0.35 * apart);
        let g = radial(C.0, C.1, f, &[(0.0, col(SILK_RGB, 1.0)), (0.5, col(HOT, 0.95)), (1.0, col(RED, 0.5))]);
        c.fill_shader(ell(C.0, C.1, f, f), g);
        let (sy, cy) = self.spin.sin_cos();
        let (sx, cx) = (0.45 + 0.35 * (self.spin * 0.61).sin()).sin_cos();
        let turned = |v: V| {
            let (x, z) = (v[0] * cy + v[2] * sy, v[2] * cy - v[0] * sy);
            [x, v[1] * cx - z * sx, v[1] * sx + z * cx]
        };
        for face in &self.gem {
            let p = face.map(turned);
            let n = [0, 1, 2].map(|i| (p[0][i] + p[1][i] + p[2][i]) / 3.0 / 0.795); // unit normal
            if n[2] < 0.03 {
                continue; // looking away
            }
            let pts = p.map(|q| (C.0 + r * (q[0] + n[0] * apart), C.1 + r * (q[1] + n[1] * apart)));
            let light = dot(n, [-0.42, -0.62, 0.66]).max(0.0);
            let tone = if light < 0.7 { mix(DEEP, RED, light / 0.7) } else { mix(RED, HOT, (light - 0.7) / 0.3 * 0.8) };
            c.fill(poly(&pts, true), col(tone, 0.92 - 0.25 * lv));
            c.stroke(poly(&pts, true), col(HOT, 0.55 + 0.4 * n[2]), 1.0);
        }
    }

    fn text(&self, c: &mut Cv) {
        let label = self.title.unwrap_or(match self.mode {
            Mode::Listening => "LISTENING",
            Mode::Thinking => "THINKING",
            Mode::Speaking => "AKSHAYA",
        });
        let lines = self.lines(c);
        let wide = lines.iter().map(|l| c.measure(l, 15.0, Font::Ui, 0.0)).fold(c.measure(label, 11.0, Font::Semi, 3.0), f32::max);
        let (w, h) = (wide + 40.0, 30.0 + 20.0 * lines.len() as f32);
        let y = 312.0;
        let r = round_rect(C.0 - w / 2.0, y, w, h, 15.0);
        c.fill(r.clone(), col(INK, 0.86));
        c.stroke(r, col(RED, 0.5), 1.0);
        c.text(label, C.0, y + 15.0, 11.0, col(HOT, 1.0), Font::Semi, Align::Center, 3.0);
        for (i, l) in lines.iter().enumerate() {
            c.text(l, C.0, y + 34.0 + 20.0 * i as f32, 15.0, col(hex(SILK), 1.0), Font::Ui, Align::Center, 0.0);
        }
    }

    /// At most two lines: the newest words while the user talks, the first ones of her answer.
    fn lines(&self, c: &Cv) -> Vec<String> {
        let start = self.mode == Mode::Speaking || self.title.is_some();
        let mut all: Vec<String> = Vec::new();
        for w in self.words.split(' ').filter(|w| !w.is_empty()) {
            // a word longer than a line (a link, say) is cut
            let w: String = w.chars().take(38).collect();
            match all.last_mut() {
                Some(l) if c.measure(&format!("{l} {w}"), 15.0, Font::Ui, 0.0) <= TEXT_W => {
                    l.push(' ');
                    l.push_str(&w);
                }
                _ => all.push(w),
            }
            if start && all.len() > 2 {
                break;
            }
        }
        if all.len() <= 2 {
            return all;
        }
        if start {
            all.truncate(2);
            all[1].push('…');
            return all;
        }
        let mut last = all.split_off(all.len() - 2);
        last[0].insert(0, '…');
        last
    }
}

const SILK_RGB: Rgb = [244.0, 246.0, 255.0];

#[cfg(test)]
mod tests {
    use super::*;

    fn frame(o: &Orb, fonts: &Fonts, s: f32) -> tiny_skia::Pixmap {
        let mut pm = tiny_skia::Pixmap::new((W * s) as u32, (H * s) as u32).unwrap();
        let mut c = Cv::new(&mut pm, fonts);
        c.scale(s, s);
        o.paint(&mut c);
        pm
    }

    fn run(o: &mut Orb, secs: f32) -> bool {
        (0..(secs * 30.0) as usize).fold(true, |_, _| o.step(1.0 / 30.0))
    }

    #[test]
    fn opens_stays_and_goes_away() {
        let fonts = Fonts::load();
        let mut o = Orb::new(false);
        assert!(frame(&o, &fonts, 1.0).pixels().iter().all(|p| p.alpha() == 0));
        assert!(run(&mut o, 5.0) && o.open == 1.0);
        assert!(frame(&o, &fonts, 1.0).pixels().iter().any(|p| p.alpha() > 200));
        o.leave();
        assert!(!run(&mut o, 1.0));
        o.set(Mode::Listening); // called again
        assert!(run(&mut o, 1.0) && o.open == 1.0);
    }

    #[test]
    fn the_crystal_is_closed() {
        let g = gem();
        assert_eq!(g.len(), 20);
        // every facet has its opposite: nothing is missing
        let sum: f32 = g.iter().flatten().flatten().sum();
        assert!(sum.abs() < 1e-3);
    }

    #[test]
    fn a_louder_voice_shows() {
        let (mut a, mut b) = (Orb::new(false), Orb::new(false));
        for _ in 0..30 {
            b.hear(0.9);
            a.step(1.0 / 30.0);
            b.step(1.0 / 30.0);
        }
        assert!(a.level < 0.05 && b.level > 0.5);
    }

    #[test]
    fn nothing_touches_the_window_edge() {
        let fonts = Fonts::load();
        for mode in [Mode::Listening, Mode::Thinking, Mode::Speaking] {
            let mut o = Orb::new(false);
            o.set(mode);
            o.say(&"a rather long sentence with many words in it ".repeat(9));
            for _ in 0..90 {
                o.hear(1.0);
                o.step(1.0 / 30.0);
                let pm = frame(&o, &fonts, 1.0);
                let (w, h) = (pm.width() as usize, pm.height() as usize);
                let px = pm.pixels();
                assert!((0..w).all(|x| px[x].alpha() == 0 && px[(h - 1) * w + x].alpha() == 0));
                assert!((0..h).all(|y| px[y * w].alpha() == 0 && px[y * w + w - 1].alpha() == 0));
            }
        }
    }

    #[test]
    fn long_text_keeps_the_newest_words_or_the_start_of_the_answer() {
        let fonts = Fonts::load();
        let mut pm = tiny_skia::Pixmap::new(10, 10).unwrap();
        let c = Cv::new(&mut pm, &fonts);
        let mut o = Orb::new(false);
        let long = format!("first {} last", "middle ".repeat(40));
        o.say(&long);
        let l = o.lines(&c);
        assert!(l.len() == 2 && l[1].ends_with("last") && l[0].starts_with('…'));
        o.set(Mode::Speaking);
        let l = o.lines(&c);
        assert!(l.len() == 2 && l[0].starts_with("first") && l[1].ends_with('…'));
    }

    /// Real frames for a preview: ORB_FRAMES=folder cargo test --release orb_frames -- --ignored
    #[test]
    #[ignore]
    fn orb_frames() {
        let dir = std::env::var("ORB_FRAMES").unwrap();
        let fonts = Fonts::load();
        let mut o = Orb::new(false);
        let mut spent = 0.0;
        let (fps, total) = (20usize, 9.6f32);
        let n = (total * fps as f32) as usize;
        for i in 0..n {
            let t = i as f32 / fps as f32;
            let said = ["Akshaya", "Akshaya, what's on", "Akshaya, what's on my calendar", "Akshaya, what's on my calendar today?"];
            if t < 3.2 {
                o.set(Mode::Listening);
                if t > 0.7 {
                    o.say(said[(((t - 0.7) / 0.6) as usize).min(3)]);
                }
                if t > 0.5 && t < 2.8 {
                    o.hear((0.35 + 0.65 * ((t * 13.0).sin() * (t * 5.0).cos()).abs()).min(1.0));
                }
            } else if t < 5.4 {
                o.set(Mode::Thinking);
            } else if t < 9.1 {
                o.set(Mode::Speaking);
                o.say("You have two things today: a team call at 4 PM and the gym at 7.");
            } else {
                o.leave();
            }
            o.step(1.0 / fps as f32);
            let at = std::time::Instant::now();
            let pm = frame(&o, &fonts, 1.5);
            spent += at.elapsed().as_secs_f64();
            let mut raw = Vec::with_capacity(pm.data().len());
            raw.extend_from_slice(pm.data());
            std::fs::write(format!("{dir}/{i:04}_{}x{}.rgba", pm.width(), pm.height()), raw).unwrap();
        }
        println!("paint {:.2} ms a frame", spent * 1000.0 / n as f64);
    }
}
