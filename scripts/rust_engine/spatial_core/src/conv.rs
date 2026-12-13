//! Uniformly partitioned overlap-save convolution from many inputs to many outputs.
//!
//! A filter of up to `max_taps` taps is cut into `parts` partitions of `block` taps; each input block is
//! transformed once (a `2 * block` real FFT over the previous and the current block), kept in a frequency-domain
//! delay line, and every output is the inverse transform of the sum over inputs and partitions of
//! delay-line spectrum times partition spectrum. The latency is one block and the cost per block is
//! `ins` forward FFTs, `outs` inverse FFTs and `ins * outs * parts` complex multiply-adds per bin.
//!
//! This is the binaural decode of a sound field: `ins` SH channels, `outs` = 2 ears, one filter per
//! (ear, channel) pair. All memory is taken in `new`; `process` never allocates.

use crate::fft::{Cpx, RealFft};

pub struct PartitionedConv {
    block: usize,
    bins: usize,
    parts: usize,
    ins: usize,
    outs: usize,
    fft: RealFft,
    /// `[out][in][part][bin]`
    filt: Vec<Cpx>,
    /// `[in][slot][bin]`, slot `pos` holds the newest block
    fdl: Vec<Cpx>,
    pos: usize,
    /// `[in][block]`, the previous input block of each channel
    prev: Vec<f32>,
    time: Vec<f32>,
    acc: Vec<Cpx>,
}

impl PartitionedConv {
    /// `block` must be a power of two; filters may be up to `max_taps` long.
    pub fn new(block: usize, max_taps: usize, ins: usize, outs: usize) -> Self {
        assert!(block.is_power_of_two() && block >= 1, "PartitionedConv: block {block} is not a power of two");
        assert!(ins >= 1 && outs >= 1, "PartitionedConv: needs at least one input and one output");
        let parts = max_taps.max(1).div_ceil(block);
        let bins = block + 1;
        PartitionedConv {
            block,
            bins,
            parts,
            ins,
            outs,
            fft: RealFft::new(2 * block),
            filt: vec![Cpx::ZERO; outs * ins * parts * bins],
            fdl: vec![Cpx::ZERO; ins * parts * bins],
            pos: 0,
            prev: vec![0.0; ins * block],
            time: vec![0.0; 2 * block],
            acc: vec![Cpx::ZERO; bins],
        }
    }

    pub fn block(&self) -> usize {
        self.block
    }

    pub fn max_taps(&self) -> usize {
        self.parts * self.block
    }

    pub fn inputs(&self) -> usize {
        self.ins
    }

    pub fn outputs(&self) -> usize {
        self.outs
    }

    /// Load one filter (`taps` up to `max_taps` long) for the pair (`out`, `inp`). Taps beyond its length are zero.
    pub fn set_filter(&mut self, out: usize, inp: usize, taps: &[f32]) {
        assert!(out < self.outs && inp < self.ins, "PartitionedConv: pair ({out}, {inp}) out of range");
        assert!(taps.len() <= self.max_taps(), "PartitionedConv: {} taps exceed {}", taps.len(), self.max_taps());
        let (b, bins) = (self.block, self.bins);
        for p in 0..self.parts {
            self.time.fill(0.0);
            let lo = (p * b).min(taps.len());
            let hi = ((p + 1) * b).min(taps.len());
            self.time[..hi - lo].copy_from_slice(&taps[lo..hi]);
            let at = ((out * self.ins + inp) * self.parts + p) * bins;
            let (time, filt) = (&self.time, &mut self.filt[at..at + bins]);
            self.fft.forward(time, filt);
        }
    }

    /// Load every filter at once: `taps` is `[out][in][len]` row-major.
    pub fn set_filters(&mut self, taps: &[f32], len: usize) {
        assert_eq!(taps.len(), self.outs * self.ins * len, "PartitionedConv: filter array has the wrong size");
        for o in 0..self.outs {
            for i in 0..self.ins {
                let at = (o * self.ins + i) * len;
                self.set_filter(o, i, &taps[at..at + len]);
            }
        }
    }

    /// Forget the signal history (filters stay).
    pub fn reset(&mut self) {
        self.fdl.fill(Cpx::ZERO);
        self.prev.fill(0.0);
        self.pos = 0;
    }

    /// One block: `input` is `[in][block]`, `output` is `[out][block]` and is overwritten.
    pub fn process(&mut self, input: &[f32], output: &mut [f32]) {
        let (b, bins, parts) = (self.block, self.bins, self.parts);
        assert_eq!(input.len(), self.ins * b, "PartitionedConv: input is not ins x block");
        assert_eq!(output.len(), self.outs * b, "PartitionedConv: output is not outs x block");
        self.pos = (self.pos + 1) % parts;
        for i in 0..self.ins {
            let cur = &input[i * b..(i + 1) * b];
            self.time[..b].copy_from_slice(&self.prev[i * b..(i + 1) * b]);
            self.time[b..].copy_from_slice(cur);
            self.prev[i * b..(i + 1) * b].copy_from_slice(cur);
            let at = (i * parts + self.pos) * bins;
            let (time, slot) = (&self.time, &mut self.fdl[at..at + bins]);
            self.fft.forward(time, slot);
        }
        for o in 0..self.outs {
            self.acc.fill(Cpx::ZERO);
            for i in 0..self.ins {
                for p in 0..parts {
                    let slot = (self.pos + parts - p) % parts;
                    let x = &self.fdl[(i * parts + slot) * bins..(i * parts + slot + 1) * bins];
                    let h = &self.filt[((o * self.ins + i) * parts + p) * bins..((o * self.ins + i) * parts + p + 1) * bins];
                    for ((a, &xv), &hv) in self.acc.iter_mut().zip(x).zip(h) {
                        a.mul_add(xv, hv);
                    }
                }
            }
            let (acc, time) = (&self.acc, &mut self.time);
            self.fft.inverse(acc, time);
            output[o * b..(o + 1) * b].copy_from_slice(&self.time[b..]);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn matches_direct_convolution() {
        let (block, taps, ins, outs) = (16usize, 50usize, 3usize, 2usize);
        let mut s = 7u64;
        let mut rnd = || {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((s >> 40) as f32 / (1u64 << 24) as f32) * 2.0 - 1.0
        };
        let h: Vec<f32> = (0..outs * ins * taps).map(|_| rnd()).collect();
        let n = block * 12;
        let x: Vec<f32> = (0..ins * n).map(|_| rnd()).collect(); // [in][n]
        let mut pc = PartitionedConv::new(block, taps, ins, outs);
        pc.set_filters(&h, taps);
        let mut got = vec![0.0f32; outs * n];
        let mut inb = vec![0.0f32; ins * block];
        let mut outb = vec![0.0f32; outs * block];
        for blk in 0..n / block {
            for i in 0..ins {
                inb[i * block..(i + 1) * block].copy_from_slice(&x[i * n + blk * block..i * n + (blk + 1) * block]);
            }
            pc.process(&inb, &mut outb);
            for o in 0..outs {
                got[o * n + blk * block..o * n + (blk + 1) * block].copy_from_slice(&outb[o * block..(o + 1) * block]);
            }
        }
        for o in 0..outs {
            for t in 0..n {
                let mut want = 0.0f64;
                for i in 0..ins {
                    for k in 0..taps.min(t + 1) {
                        want += h[(o * ins + i) * taps + k] as f64 * x[i * n + t - k] as f64;
                    }
                }
                assert!((got[o * n + t] as f64 - want).abs() < 1e-4, "out {o} t {t}: {} vs {want}", got[o * n + t]);
            }
        }
    }
}
