//! The assistant animation: what appears low in the middle of the screen while Touge listens,
//! thinks and speaks. In its middle there is no fixed thing but light: about a thousand sparks,
//! in the character's colours, that fly together when she is called and take a new form for each state.
//! Only drawing and motion live here; `mod.rs` owns the window.

use super::face::look;
use super::gfx::*;
use std::f32::consts::TAU;
use std::cell::RefCell;
use tiny_skia::{PathBuilder, Pixmap};

pub const W: f32 = 460.0;
pub const H: f32 = 392.0;
const C: P = (W / 2.0, 158.0);
const INK: Rgb = [9.0, 15.0, 19.0];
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
    look: Look,
    level: f32,
    heard: f32,
    words: String,
    title: Option<&'static str>,
    reduced: bool,
    /// the dark glass, drawn once: its soft edge is the dearest part of a frame
    glass: RefCell<Option<Pixmap>>,
}

/// The character's colours: main, bright, dark. Read once per frame part, not per spark.
fn tones() -> (Rgb, Rgb, Rgb) {
    let l = look();
    (hex(l.accent), hex(l.hot), hex(l.deep))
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

/// What the sparks do. `Horizon`, a dark star in a burning disc, is the one in use.
#[derive(Clone, Copy, PartialEq, Debug)]
#[allow(dead_code)] // `Swarm` is the other design: only the tests and previews draw it
pub enum Look {
    Swarm,
    Horizon,
}

const SPARKS: usize = 1100;
/// Half the golden angle's turn, spreads points evenly over a ball or a disc.
const GOLDEN: f32 = 2.399_963;

fn lerp(a: f32, b: f32, t: f32) -> f32 {
    a + (b - a) * t
}

/// A cheap repeatable number 0..1 for spark `i`.
fn chance(i: usize, salt: u32) -> f32 {
    let x = (i as u32).wrapping_mul(2_654_435_761).wrapping_add(salt.wrapping_mul(40_503)) ^ 0x9E37;
    (x.wrapping_mul(2_246_822_519) >> 8) as f32 / (1u32 << 24) as f32
}

fn tilt(v: V, about_x: f32, about_z: f32) -> V {
    let (s, c) = about_x.sin_cos();
    let v = [v[0], v[1] * c - v[2] * s, v[1] * s + v[2] * c];
    let (s, c) = about_z.sin_cos();
    [v[0] * c - v[1] * s, v[0] * s + v[1] * c, v[2]]
}

/// Add light at a device pixel position: a soft dot that brightens what is there.
fn spark(pm: &mut Pixmap, x: f32, y: f32, r: f32, c: Rgb, a: f32) {
    let (w, h) = (pm.width() as i32, pm.height() as i32);
    let reach = r * 1.9;
    let (x0, x1) = ((x - reach).floor().max(0.0) as i32, (x + reach).ceil().min((w - 1) as f32) as i32);
    let (y0, y1) = ((y - reach).floor().max(0.0) as i32, (y + reach).ceil().min((h - 1) as f32) as i32);
    let data = pm.data_mut();
    for py in y0..=y1 {
        for px in x0..=x1 {
            let (dx, dy) = (px as f32 - x, py as f32 - y);
            let f = 1.0 - (dx * dx + dy * dy) / (reach * reach);
            if f <= 0.0 {
                continue;
            }
            let f = a * f * f;
            let o = ((py * w + px) * 4) as usize;
            let up = |d: u8, v: f32| (d as f32 + v * f).min(255.0) as u8;
            let new = [up(data[o], c[0]), up(data[o + 1], c[1]), up(data[o + 2], c[2])];
            // premultiplied: the cover must be at least as strong as every colour
            let cover = up(data[o + 3], 255.0).max(new[0]).max(new[1]).max(new[2]);
            data[o..o + 4].copy_from_slice(&[new[0], new[1], new[2], cover]);
        }
    }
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
            look: Look::Horizon,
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
        c.restore();
        match self.look {
            Look::Swarm => self.swarm(c, o),
            Look::Horizon => self.horizon(c, o),
        }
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
        let (accent, hot_, _) = tones();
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
        c.stroke(quiet.finish(), col(accent, 0.75), 2.2);
        c.stroke(loud.finish(), col(hot_, 0.95), 2.2);
        let mut thin = PathBuilder::new();
        let mut thick = PathBuilder::new();
        for i in 0..3 {
            let a = -self.turn * 0.8 + i as f32 * TAU / 3.0;
            arc(&mut thin, 140.0, a, 1.35);
            arc(&mut thick, 140.0, a + 1.5, 0.22 + 0.25 * think);
        }
        c.stroke(thin.finish(), col(accent, 0.35), 1.0);
        c.stroke(thick.finish(), col(accent, 0.9), 3.0);
        if think > 0.02 {
            // two comets chase each other while she thinks
            for i in 0..2 {
                let head = self.turn * 2.6 + i as f32 * TAU / 2.0;
                for s in 0..6 {
                    let mut pb = PathBuilder::new();
                    arc(&mut pb, 122.0, head - 0.17 * (s + 1) as f32, 0.17);
                    c.stroke_butt(pb.finish(), col(mix(hot_, accent, s as f32 / 5.0), think * (1.0 - s as f32 / 6.0)), 3.4 - 0.4 * s as f32);
                }
                let p = at(122.0, head);
                c.fill(ell(p.0, p.1, 3.6, 3.6), col(WHITE_RGB, think));
            }
        }
    }

    fn put(&self, c: &mut Cv, v: V, r: f32, color: Rgb, a: f32) {
        let k = c.ts.sx;
        let near = 300.0 / (300.0 - v[2]);
        let (x, y) = (v[0] * near, v[1] * near);
        // they come out of the dark at the rim of the glass
        let rim = ((148.0 - x.hypot(y)) / 40.0).clamp(0.0, 1.0);
        if rim > 0.0 {
            spark(c.pm, (C.0 + x) * k, (C.1 + y) * k, r * near * k, color, a * near * near * rim);
        }
    }

    fn heart(&self, c: &mut Cv, r: f32, a: f32) {
        let (accent, hot_, _) = tones();
        let g = radial(C.0, C.1, r, &[(0.0, col(hot_, a)), (0.2, col(accent, a * 0.7)), (0.55, col(accent, a * 0.22)), (1.0, col(accent, 0.0))]);
        c.fill_shader(ell(C.0, C.1, r, r), g);
    }

    /// Listening: a breathing globe whose skin is the user's voice. Thinking: the globe comes
    /// apart into three crossing orbits. Speaking: it falls open into a sea of rings she sends out.
    fn swarm(&self, c: &mut Cv, o: f32) {
        let (accent, _, deep) = tones();
        let [listen, think, speak] = self.mix;
        let (t, lv) = (if self.reduced { 1.0 } else { self.t }, self.level);
        self.heart(c, 62.0 + 26.0 * lv, 0.30 + 0.35 * lv + 0.25 * think);
        let (sy, cy) = (self.spin * 0.6).sin_cos();
        for i in 0..SPARKS {
            let f = (i as f32 + 0.5) / SPARKS as f32;
            let turn = i as f32 * GOLDEN;
            let odd = chance(i, 1);
            let mut p = [0.0f32; 3];
            if listen > 0.004 {
                let y = 1.0 - 2.0 * f;
                let ring = (1.0 - y * y).sqrt();
                let (x, z) = (ring * turn.cos(), ring * turn.sin());
                let wave = (y * 7.0 + t * 6.0).sin() + (x * 6.0 - t * 5.0).sin() + (z * 8.0 + t * 7.3).sin();
                let r = 63.0 + 2.0 * (t * 1.7).sin() + lv * 11.0 * wave;
                let v = tilt([(x * cy + z * sy) * r, y * r, (z * cy - x * sy) * r], 0.35, 0.18);
                p = [0, 1, 2].map(|k| p[k] + v[k] * listen);
            }
            if think > 0.004 {
                let band = i % 3;
                let a = f * TAU * 7.0 + self.spin * (1.5 + 0.25 * band as f32) * if band == 1 { -1.0 } else { 1.0 };
                let thick = 3.6 * (odd - 0.5) + 5.0 * (a * 3.0 + t * 4.0).sin() * (chance(i, 2) - 0.5);
                let r = 80.0 - 10.0 * band as f32 + thick;
                let v = tilt([r * a.cos(), thick, r * a.sin()], 0.35 + self.spin * 0.12, band as f32 * TAU / 6.0 + 0.3);
                p = [0, 1, 2].map(|k| p[k] + v[k] * think);
            }
            if speak > 0.004 {
                let r = 94.0 * f.sqrt();
                let a = turn + self.spin * 0.25;
                let lift = (r * 0.17 - t * 8.0).sin() * (4.0 + 24.0 * lv) * (1.0 - 0.55 * r / 94.0);
                let v = tilt([r * a.cos(), -lift, r * a.sin()], 0.72, 0.0);
                p = [0, 1, 2].map(|k| p[k] + v[k] * speak);
            }
            // the call: they rush in from all around, the early ones first
            let come = (o * 1.6 - odd * 0.6).clamp(0.0, 1.0);
            let far = 1.0 + (1.0 - come) * (0.9 + chance(i, 3));
            let swirl = (1.0 - come) * 2.2;
            let (s, k) = swirl.sin_cos();
            let p = [(p[0] * k - p[1] * s) * far, (p[0] * s + p[1] * k) * far, p[2]];
            let near = ((p[2] + 90.0) / 180.0).clamp(0.0, 1.0);
            let hot = (near * 0.75 + lv * 0.5 - 0.25 + 0.3 * odd).clamp(0.0, 1.0);
            let color = if hot < 0.6 { mix(deep, accent, hot / 0.6) } else { mix(accent, WHITE_RGB, (hot - 0.6) / 0.4 * 0.8) };
            let size = lerp(0.75, 1.5, near) * if i % 41 == 0 { 1.9 } else { 1.0 };
            self.put(c, p, size, color, (0.25 + 0.75 * near) * come * o);
        }
    }

    /// A dark star: its disc flares with the voice, whirls inward while she thinks, and throws
    /// rings of light outward while she speaks.
    fn horizon(&self, c: &mut Cv, o: f32) {
        let (accent, hot_, deep) = tones();
        let [_, think, speak] = self.mix;
        let (t, lv) = (if self.reduced { 1.0 } else { self.t }, self.level);
        let hole = 27.0 - 3.0 * think + 3.0 * lv;
        self.heart(c, 84.0, 0.30 + 0.35 * lv);
        let lean = 1.22 + 0.05 * (t * 0.7).sin();
        for back in [true, false] {
            if !back {
                c.fill(ell(C.0, C.1, hole, hole), col([2.0, 6.0, 8.0], o));
                c.stroke(ell(C.0, C.1, hole + 1.0, hole + 1.0), col(hot_, 0.95 * o), 1.8);
                c.stroke(ell(C.0, C.1, hole + 4.0, hole + 4.0), col(accent, 0.45 * o), 3.0);
            }
            for i in 0..SPARKS {
                let f = (i as f32 + 0.5) / SPARKS as f32;
                let odd = chance(i, 1);
                let r0 = hole + 9.0 + (90.0 - hole) * f.powf(1.25);
                let r = r0 * (1.0 - 0.16 * think * (0.5 + 0.5 * (t * 3.0 + odd * 9.0).sin()));
                // scattered by chance: an even spread winds up into clumps as the disc turns
                let a = chance(i, 4) * TAU + self.spin * 260.0 / (r0 + 20.0);
                let flare = lv * 20.0 * (a * 5.0 + t * 8.0).sin() * (chance(i, 2) - 0.2) * (1.0 - f);
                let ring = speak * lv * 10.0 * (r * 0.22 - t * 9.0).sin();
                let flat = [r * a.cos(), flare + ring + 3.0 * (odd - 0.5), r * a.sin()];
                let v = tilt(flat, lean - std::f32::consts::FRAC_PI_2 + 0.12, -0.22);
                if (v[2] < 0.0) != back {
                    continue;
                }
                let come = (o * 1.6 - odd * 0.6).clamp(0.0, 1.0);
                let far = 1.0 + (1.0 - come) * 1.2;
                // the side that turns toward us burns brighter
                let toward = 0.5 - 0.5 * a.cos();
                let hot = (0.95 - f * 0.9 + 0.25 * toward + 0.3 * lv).clamp(0.0, 1.0);
                let color = if hot < 0.6 { mix(deep, accent, hot / 0.6) } else { mix(accent, WHITE_RGB, (hot - 0.6) / 0.4 * 0.85) };
                let bright = (0.30 + 0.70 * toward) * (1.0 - 0.45 * f) * come * o;
                self.put(c, [v[0] * far, v[1] * far, v[2]], 1.35 - 0.4 * f, color, bright);
                // light from behind the star bends over and under it
                if back && r0 < 62.0 {
                    let side = if i % 3 == 0 { 1.0 } else { -1.0 };
                    let bend = hole + 5.0 + (r0 - hole) * 0.32;
                    let up = [bend * a.cos(), side * bend * (1.0 - a.cos() * a.cos()).sqrt(), 0.0];
                    self.put(c, up, 1.0, color, bright * 0.75);
                }
            }
        }
    }

    fn text(&self, c: &mut Cv) {
        let (accent, hot_, _) = tones();
        let label = self.title.unwrap_or(match self.mode {
            Mode::Listening => "LISTENING",
            Mode::Thinking => "THINKING",
            Mode::Speaking => look().caps,
        });
        let lines = self.lines(c);
        let wide = lines.iter().map(|l| c.measure(l, 15.0, Font::Ui, 0.0)).fold(c.measure(label, 11.0, Font::Semi, 3.0), f32::max);
        let (w, h) = (wide + 40.0, 30.0 + 20.0 * lines.len() as f32);
        let y = 312.0;
        let r = round_rect(C.0 - w / 2.0, y, w, h, 15.0);
        c.fill(r.clone(), col(INK, 0.86));
        c.stroke(r, col(accent, 0.5), 1.0);
        c.text(label, C.0, y + 15.0, 11.0, col(hot_, 1.0), Font::Semi, Align::Center, 3.0);
        for (i, l) in lines.iter().enumerate() {
            c.text(l, C.0, y + 34.0 + 20.0 * i as f32, 15.0, col(hex(look().light), 1.0), Font::Ui, Align::Center, 0.0);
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

const WHITE_RGB: Rgb = [241.0, 236.0, 226.0];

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
        for (mode, look) in [Mode::Listening, Mode::Thinking, Mode::Speaking].iter().flat_map(|m| [(*m, Look::Swarm), (*m, Look::Horizon)]) {
            let mut o = Orb::new(false);
            o.look = look;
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
        if std::env::var("ORB_LOOK").as_deref() == Ok("swarm") {
            o.look = Look::Swarm;
        }
        let mut spent = 0.0;
        let (fps, total) = (20usize, 9.6f32);
        let n = (total * fps as f32) as usize;
        for i in 0..n {
            let t = i as f32 / fps as f32;
            let said = ["Touge", "Touge, what's on", "Touge, what's on my calendar", "Touge, what's on my calendar today?"];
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
