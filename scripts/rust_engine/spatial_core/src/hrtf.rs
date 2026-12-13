//! Direct-path HRTF rendering for a moving source: triangle interpolation of time-aligned HRIRs plus a
//! fractional interaural delay, crossfaded block by block.
//!
//! An HRIR set is measured on a grid. Interpolating raw HRIRs between grid points averages two different
//! arrival times and combs; removing each HRIR's onset delay first (so all of them are aligned), interpolating
//! the aligned responses, and adding the interpolated delay back as a fractional delay avoids that (the
//! approach of time-aligned HRIR interpolation, e.g. Wenzel and Foster 1993). The weights are the VBAP gains
//! of the source direction in the grid's convex-hull triangle (Pulkki 1997), normalised to sum to one.
//!
//! The triangulation and the inverse vertex matrices are made by the caller (`scipy.spatial.ConvexHull`
//! on the Python side), so this module only looks triangles up. Each block, the new filter is computed once;
//! the block is filtered with the previous and the new filter and crossfaded linearly, and each ear's delay
//! glides across the block through a cubic Lagrange (4-point) read of a delay line.

/// A time-aligned HRIR set on a triangulated grid.
pub struct HrtfSet {
    pub taps: usize,
    /// `[dir][ear][tap]`
    pub hrir: Vec<f32>,
    /// `[dir][ear]` onset delay in samples
    pub delay: Vec<f32>,
    /// unit vectors `(x front, y left, z up)` per direction
    pub dirs: Vec<[f32; 3]>,
    /// vertex indices per hull triangle
    pub tri: Vec<[u32; 3]>,
    /// per triangle, the inverse of the 3x3 matrix whose columns are its vertices, row-major
    pub inv: Vec<[f32; 9]>,
    max_delay: f32,
}

impl HrtfSet {
    pub fn new(
        taps: usize,
        hrir: Vec<f32>,
        delay: Vec<f32>,
        dirs: Vec<[f32; 3]>,
        tri: Vec<[u32; 3]>,
        inv: Vec<[f32; 9]>,
    ) -> Result<Self, String> {
        let q = dirs.len();
        if q == 0 || taps == 0 {
            return Err("HrtfSet: no directions or no taps".into());
        }
        if hrir.len() != q * 2 * taps {
            return Err(format!("HrtfSet: hrir holds {} values, {} directions x 2 ears x {} taps need {}", hrir.len(), q, taps, q * 2 * taps));
        }
        if delay.len() != q * 2 {
            return Err(format!("HrtfSet: {} delays for {} directions x 2 ears", delay.len(), q));
        }
        if tri.len() != inv.len() {
            return Err("HrtfSet: one inverse matrix per triangle".into());
        }
        if tri.iter().flatten().any(|&i| i as usize >= q) {
            return Err("HrtfSet: a triangle names a direction that does not exist".into());
        }
        if delay.iter().any(|d| !(d.is_finite() && *d >= 0.0)) {
            return Err("HrtfSet: delays must be finite and non-negative".into());
        }
        let max_delay = delay.iter().copied().fold(0.0, f32::max);
        Ok(HrtfSet { taps, hrir, delay, dirs, tri, inv, max_delay })
    }

    pub fn max_delay(&self) -> f32 {
        self.max_delay
    }

    /// Three grid directions and their weights (summing to one) for a unit direction.
    pub fn weights(&self, d: [f32; 3]) -> ([usize; 3], [f32; 3]) {
        // the triangle whose gains are all non-negative; if rounding leaves the direction on none, the
        // least-negative one
        let mut best: Option<(usize, [f32; 3], f32)> = None;
        for (t, m) in self.inv.iter().enumerate() {
            let g = [
                m[0] * d[0] + m[1] * d[1] + m[2] * d[2],
                m[3] * d[0] + m[4] * d[1] + m[5] * d[2],
                m[6] * d[0] + m[7] * d[1] + m[8] * d[2],
            ];
            let low = g[0].min(g[1]).min(g[2]);
            if best.map_or(true, |(_, _, bl)| low > bl) {
                best = Some((t, g, low));
            }
            if low >= -1e-5 {
                break;
            }
        }
        if let Some((t, g, _)) = best {
            let g = [g[0].max(0.0), g[1].max(0.0), g[2].max(0.0)];
            let s = g[0] + g[1] + g[2];
            if s > 1e-9 {
                let v = self.tri[t];
                return ([v[0] as usize, v[1] as usize, v[2] as usize], [g[0] / s, g[1] / s, g[2] / s]);
            }
        }
        self.nearest(d)
    }

    fn nearest(&self, d: [f32; 3]) -> ([usize; 3], [f32; 3]) {
        let mut bi = 0;
        let mut bv = f32::MIN;
        for (i, v) in self.dirs.iter().enumerate() {
            let dot = v[0] * d[0] + v[1] * d[1] + v[2] * d[2];
            if dot > bv {
                bv = dot;
                bi = i;
            }
        }
        ([bi, bi, bi], [1.0, 0.0, 0.0])
    }

    /// The interpolated aligned HRIR (`[ear][tap]` into `h`) and delays for a direction.
    pub fn interpolate(&self, d: [f32; 3], h: &mut [f32], delays: &mut [f32; 2]) {
        let (idx, w) = self.weights(d);
        let t = self.taps;
        h[..2 * t].fill(0.0);
        *delays = [0.0, 0.0];
        for j in 0..3 {
            if w[j] == 0.0 {
                continue;
            }
            let src = &self.hrir[idx[j] * 2 * t..(idx[j] + 1) * 2 * t];
            for (o, s) in h[..2 * t].iter_mut().zip(src) {
                *o += w[j] * s;
            }
            delays[0] += w[j] * self.delay[idx[j] * 2];
            delays[1] += w[j] * self.delay[idx[j] * 2 + 1];
        }
    }
}

/// Samples of latency the fractional read adds to both ears.
pub const READ_LATENCY: usize = 2;

/// One moving source rendered through an `HrtfSet`.
pub struct HrtfVoice {
    taps: usize,
    hist: Vec<f32>,
    h_prev: Vec<f32>,
    h_cur: Vec<f32>,
    d_prev: [f32; 2],
    d_cur: [f32; 2],
    started: bool,
    line: [Vec<f32>; 2],
    mask: usize,
    wpos: usize,
    tmp: [Vec<f32>; 2],
}

impl HrtfVoice {
    /// A voice for blocks of up to `max_block` samples.
    pub fn new(set: &HrtfSet, max_block: usize) -> Self {
        let t = set.taps;
        let line_len = (set.max_delay().ceil() as usize + max_block + READ_LATENCY + 8).next_power_of_two();
        HrtfVoice {
            taps: t,
            hist: vec![0.0; t - 1 + max_block],
            h_prev: vec![0.0; 2 * t],
            h_cur: vec![0.0; 2 * t],
            d_prev: [0.0; 2],
            d_cur: [0.0; 2],
            started: false,
            line: [vec![0.0; line_len], vec![0.0; line_len]],
            mask: line_len - 1,
            wpos: 0,
            tmp: [vec![0.0; max_block], vec![0.0; max_block]],
        }
    }

    /// Render `input` from unit direction `dir` and add it to `out_l`/`out_r`.
    pub fn process(&mut self, set: &HrtfSet, dir: [f32; 3], input: &[f32], out_l: &mut [f32], out_r: &mut [f32]) {
        let n = input.len();
        let t = self.taps;
        assert!(n <= self.tmp[0].len(), "HrtfVoice: block of {n} exceeds the voice's maximum");
        core::mem::swap(&mut self.h_prev, &mut self.h_cur);
        self.d_prev = self.d_cur;
        set.interpolate(dir, &mut self.h_cur, &mut self.d_cur);
        if !self.started {
            self.h_prev.copy_from_slice(&self.h_cur);
            self.d_prev = self.d_cur;
            self.started = true;
        }
        // hist = [last t-1 samples of the previous block | this block]
        let hl = t - 1;
        self.hist[hl..hl + n].copy_from_slice(input);
        let inv_n = 1.0 / n.max(1) as f32;
        for ear in 0..2 {
            let hp = &self.h_prev[ear * t..(ear + 1) * t];
            let hc = &self.h_cur[ear * t..(ear + 1) * t];
            let out = &mut self.tmp[ear];
            for i in 0..n {
                let (mut a, mut b) = (0.0f32, 0.0f32);
                // y[i] = sum_k h[k] x[i - k]; x[i - k] sits at hist[hl + i - k]
                for k in 0..t {
                    let x = self.hist[hl + i - k];
                    a += hp[k] * x;
                    b += hc[k] * x;
                }
                let f = (i + 1) as f32 * inv_n;
                out[i] = a + f * (b - a);
            }
        }
        self.hist.copy_within(n..n + hl, 0);
        // fractional delay per ear through the delay line
        for i in 0..n {
            let w = (self.wpos + i) & self.mask;
            self.line[0][w] = self.tmp[0][i];
            self.line[1][w] = self.tmp[1][i];
        }
        for ear in 0..2 {
            let line = &self.line[ear];
            let out: &mut [f32] = if ear == 0 { out_l } else { out_r };
            let (d0, d1) = (self.d_prev[ear], self.d_cur[ear]);
            for i in 0..n {
                let d = d0 + (d1 - d0) * (i + 1) as f32 * inv_n;
                out[i] += lagrange_read(line, self.mask, (self.wpos + i) as f32 - d);
            }
        }
        self.wpos = (self.wpos + n) & self.mask;
    }
}

/// Cubic Lagrange read of a power-of-two ring buffer at `pos - READ_LATENCY`. The four taps sit at
/// `i - 1 .. i + 2` around that point, so the fixed latency keeps the newest tap at or behind the sample just
/// written even for a zero delay; it is the same for both ears and leaves the interaural delay untouched.
#[inline]
fn lagrange_read(line: &[f32], mask: usize, pos: f32) -> f32 {
    let p = pos - READ_LATENCY as f32;
    let i = p.floor();
    let f = p - i;
    let base = i as isize;
    let at = |o: isize| line[((base + o) as usize) & mask];
    let (xm1, x0, x1, x2) = (at(-1), at(0), at(1), at(2));
    // weights for taps at -1, 0, 1, 2
    let wm1 = -f * (f - 1.0) * (f - 2.0) / 6.0;
    let w0 = (f + 1.0) * (f - 1.0) * (f - 2.0) / 2.0;
    let w1 = -(f + 1.0) * f * (f - 2.0) / 2.0;
    let w2 = (f + 1.0) * f * (f - 1.0) / 6.0;
    wm1 * xm1 + w0 * x0 + w1 * x1 + w2 * x2
}

#[cfg(test)]
mod tests {
    use super::*;

    /// An octahedron grid with a pure delay per ear and a single-tap HRIR (gain per ear).
    fn octa() -> HrtfSet {
        let dirs = vec![[1.0, 0.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, 1.0], [0.0, 0.0, -1.0]];
        let mut tri = Vec::new();
        let mut inv = Vec::new();
        for &a in &[0u32, 1] {
            for &b in &[2u32, 3] {
                for &c in &[4u32, 5] {
                    tri.push([a, b, c]);
                    // columns are the vertices, each an axis vector, so the inverse is the transpose
                    let (va, vb, vc) = (dirs[a as usize], dirs[b as usize], dirs[c as usize]);
                    inv.push([va[0], va[1], va[2], vb[0], vb[1], vb[2], vc[0], vc[1], vc[2]]);
                }
            }
        }
        let taps = 4;
        let mut hrir = vec![0.0; 6 * 2 * taps];
        let mut delay = vec![0.0; 12];
        for (q, d) in dirs.iter().enumerate() {
            // left ear louder and earlier for a source on the left (+y)
            hrir[(q * 2) * taps] = 1.0 + 0.5 * d[1];
            hrir[(q * 2 + 1) * taps] = 1.0 - 0.5 * d[1];
            delay[q * 2] = 10.0 - 8.0 * d[1];
            delay[q * 2 + 1] = 10.0 + 8.0 * d[1];
        }
        HrtfSet::new(taps, hrir, delay, dirs, tri, inv).unwrap()
    }

    #[test]
    fn weights_sum_to_one_and_hit_vertices() {
        let s = octa();
        let (idx, w) = s.weights([0.0, 1.0, 0.0]);
        let total: f32 = w.iter().sum();
        assert!((total - 1.0).abs() < 1e-6);
        let on_left: f32 = idx.iter().zip(w.iter()).filter(|(i, _)| **i == 2).map(|(_, w)| *w).sum();
        assert!((on_left - 1.0).abs() < 1e-6);
    }

    #[test]
    fn a_source_on_the_left_arrives_earlier_and_louder_left() {
        let s = octa();
        let mut v = HrtfVoice::new(&s, 64);
        let mut x = vec![0.0f32; 64];
        x[0] = 1.0;
        let mut l = vec![0.0f32; 64];
        let mut r = vec![0.0f32; 64];
        v.process(&s, [0.0, 1.0, 0.0], &x, &mut l, &mut r);
        let peak = |y: &[f32]| y.iter().enumerate().fold((0, 0.0f32), |b, (i, v)| if v.abs() > b.1 { (i, v.abs()) } else { b });
        let (il, al) = peak(&l);
        let (ir, ar) = peak(&r);
        assert_eq!(il, 2 + READ_LATENCY, "left delay 2 samples");
        assert_eq!(ir, 18 + READ_LATENCY, "right delay 18 samples");
        assert!((al - 1.5).abs() < 1e-4 && (ar - 0.5).abs() < 1e-4, "{al} {ar}");
    }

    #[test]
    fn fractional_read_is_exact_on_integers_and_smooth_between() {
        let n = 64;
        let mut line = vec![0.0f32; n];
        for (i, v) in line.iter_mut().enumerate() {
            *v = (i as f32 * 0.1).sin();
        }
        // pos is "write index - delay"; the read lands READ_LATENCY samples earlier
        assert!((lagrange_read(&line, n - 1, 22.0) - line[20]).abs() < 1e-6);
        let mid = lagrange_read(&line, n - 1, 22.5);
        assert!((mid - (20.5f32 * 0.1).sin()).abs() < 1e-4, "{mid}");
    }
}
