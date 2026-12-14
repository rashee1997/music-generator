//! Real-time polyphonic WASM synth voice pool + oscilloscope/correlation ring buffer.
//!
//! Zero heap allocation in `render_block`: fixed 16-voice pool for QWERTY / WebMIDI auditioning.

pub const MAX_LIVE_VOICES: usize = 16;
pub const SCOPE_LEN: usize = 512;

#[derive(Clone, Copy)]
struct Voice {
    active: bool,
    releasing: bool,
    midi: u8,
    freq: f32,
    phase: f32,
    vel: f32,
    env: f32,
    harmonics: u8,
    ic1: f32,
    ic2: f32,
    cutoff_hz: f32,
}

impl Voice {
    const OFF: Self = Self {
        active: false,
        releasing: false,
        midi: 0,
        freq: 440.0,
        phase: 0.0,
        vel: 0.0,
        env: 0.0,
        harmonics: 6,
        ic1: 0.0,
        ic2: 0.0,
        cutoff_hz: 4000.0,
    };
}

pub struct LiveSynth {
    voices: [Voice; MAX_LIVE_VOICES],
    pub scope_l: [f32; SCOPE_LEN],
    pub scope_r: [f32; SCOPE_LEN],
    scope_pos: usize,
    pub last_corr: f32,
}

impl LiveSynth {
    pub const fn new() -> Self {
        Self {
            voices: [Voice::OFF; MAX_LIVE_VOICES],
            scope_l: [0.0; SCOPE_LEN],
            scope_r: [0.0; SCOPE_LEN],
            scope_pos: 0,
            last_corr: 1.0,
        }
    }

    pub fn note_on(&mut self, midi: u32, vel: f32, harmonics: u32, cutoff_hz: f32) {
        let m = (midi & 127) as u8;
        let idx = self
            .voices
            .iter()
            .position(|v| !v.active)
            .unwrap_or(0);
        let freq = 440.0 * 2.0f32.powf((m as f32 - 69.0) / 12.0);
        self.voices[idx] = Voice {
            active: true,
            releasing: false,
            midi: m,
            freq,
            phase: 0.0,
            vel: vel.clamp(0.01, 1.0),
            env: 0.0,
            harmonics: harmonics.clamp(1, 16) as u8,
            ic1: 0.0,
            ic2: 0.0,
            cutoff_hz: cutoff_hz.clamp(80.0, 18000.0),
        };
    }

    pub fn note_off(&mut self, midi: u32) {
        let m = (midi & 127) as u8;
        for v in &mut self.voices {
            if v.active && v.midi == m {
                v.releasing = true;
            }
        }
    }

    pub fn render_add(&mut self, out_l: &mut [f32], out_r: &mut [f32], sr: f32) {
        let n = out_l.len().min(out_r.len());
        let att = 1.0 - (-1.0 / (0.006 * sr)).exp();
        let rel = (-1.0 / (0.18 * sr)).exp();
        for v in &mut self.voices {
            if !v.active {
                continue;
            }
            let g = (core::f32::consts::PI * v.cutoff_hz.min(0.45 * sr) / sr).tan();
            let k = 1.2f32;
            let a1 = 1.0 / (1.0 + g * (g + k));
            let a2 = g * a1;
            let a3 = g * a2;
            let dph = 2.0 * core::f32::consts::PI * v.freq / sr;
            for i in 0..n {
                if v.releasing {
                    v.env *= rel;
                    if v.env < 1e-4 {
                        v.active = false;
                        break;
                    }
                } else {
                    v.env += att * (1.0 - v.env);
                }
                v.phase = (v.phase + dph) % (2.0 * core::f32::consts::PI);
                let mut s = 0.0f32;
                let nh = v.harmonics as usize;
                for h in 1..=nh {
                    if (h as f32) * v.freq < 0.45 * sr {
                        s += (v.phase * h as f32).sin() / (h as f32);
                    }
                }
                let x = s * v.vel * v.env * 0.25;
                let v3 = x - v.ic2;
                let v1 = a1 * v.ic1 + a2 * v3;
                let v2 = v.ic2 + a2 * v.ic1 + a3 * v3;
                v.ic1 = 2.0 * v1 - v.ic1;
                v.ic2 = 2.0 * v2 - v.ic2;
                out_l[i] += v2;
                out_r[i] += v2;
            }
        }
    }

    pub fn push_scope(&mut self, l: &[f32], r: &[f32]) {
        let n = l.len().min(r.len());
        let (mut lr, mut ll, mut rr) = (0.0f32, 0.0f32, 0.0f32);
        for i in 0..n {
            let p = self.scope_pos;
            self.scope_l[p] = l[i];
            self.scope_r[p] = r[i];
            self.scope_pos = (p + 1) % SCOPE_LEN;
            lr += l[i] * r[i];
            ll += l[i] * l[i];
            rr += r[i] * r[i];
        }
        let d = (ll * rr).sqrt();
        self.last_corr = if d > 1e-9 { (lr / d).clamp(-1.0, 1.0) } else { 1.0 };
    }
}
