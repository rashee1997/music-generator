//! Real spherical harmonics (ACN order, N3D normalisation, no Condon-Shortley phase) and their rotation.
//!
//! `real_row` is the engine's own basis: `Y_n^m` is `sqrt2 N |P_n^m(cos zen)| cos(m azi)` for `m > 0`,
//! `sin(|m| azi)` for `m < 0`, with `azi`/`zen` in the spaudiopy convention the Python engine uses
//! (`spatial_hrtf.sph.sh_matrix(order, azi, zen, 'real')`).
//!
//! `rotation` builds the block-diagonal matrix that turns a field by a 3x3 rotation, band by band, with the
//! recursion of Ivanic and Ruedenberg (J. Phys. Chem. 100, 1996, and the 1998 correction): band 1 is the
//! Cartesian rotation reordered to (y, z, x), and band `l` follows from band `l - 1` and band 1. It is exact
//! for every order, costs O(N^4) once per rotation and never touches a signal.
//!
//! `euler` is the yaw-pitch-roll matrix the engine's `rotate.py` uses (`Rz(yaw) Ry(pitch) Rx(roll)`, angles
//! in radians), so a field rotated here and one rotated by the Python path agree to rounding.

/// Number of coefficients up to `order`, `(order + 1)^2`.
#[inline]
pub fn count(order: usize) -> usize {
    (order + 1) * (order + 1)
}

/// The real SH row for one direction into `row` (length `count(order)`).
pub fn real_row(order: usize, azi: f64, zen: f64, row: &mut [f64]) {
    let x = zen.cos();
    let s = (1.0 - x * x).max(0.0).sqrt();
    let n1 = order + 1;
    // p[n][m] for 0 <= m <= n <= order, no Condon-Shortley phase
    let mut p = vec![0.0f64; n1 * n1];
    let mut pmm = 1.0f64;
    for m in 0..=order {
        if m > 0 {
            pmm *= (2 * m - 1) as f64 * s;
        }
        p[m * n1 + m] = pmm;
        if m < order {
            p[(m + 1) * n1 + m] = x * (2 * m + 1) as f64 * pmm;
        }
        for n in (m + 2)..=order {
            p[n * n1 + m] =
                ((2 * n - 1) as f64 * x * p[(n - 1) * n1 + m] - (n + m - 1) as f64 * p[(n - 2) * n1 + m]) / (n - m) as f64;
        }
    }
    let four_pi = 4.0 * core::f64::consts::PI;
    let mut idx = 0;
    for n in 0..=order {
        for mm in -(n as i64)..=(n as i64) {
            let m = mm.unsigned_abs() as usize;
            // (n - m)! / (n + m)! as a running product, exact for the orders an HOA bus uses
            let mut ratio = 1.0f64;
            for f in (n - m + 1)..=(n + m) {
                ratio /= f as f64;
            }
            let k = (((2 * n + 1) as f64) / four_pi * ratio).sqrt();
            let v = k * p[n * n1 + m];
            row[idx] = if mm == 0 {
                v
            } else if mm > 0 {
                core::f64::consts::SQRT_2 * v * ((m as f64) * azi).cos()
            } else {
                core::f64::consts::SQRT_2 * v * ((m as f64) * azi).sin()
            };
            idx += 1;
        }
    }
}

/// `Rz(yaw) Ry(pitch) Rx(roll)` with the sign convention of `spatial_hrtf.utils.rotation_euler`.
pub fn euler(yaw: f64, pitch: f64, roll: f64) -> [[f64; 3]; 3] {
    let (sy, cy) = yaw.sin_cos();
    let (sp, cp) = pitch.sin_cos();
    let (sr, cr) = roll.sin_cos();
    let rz = [[cy, sy, 0.0], [-sy, cy, 0.0], [0.0, 0.0, 1.0]];
    let ry = [[cp, 0.0, -sp], [0.0, 1.0, 0.0], [sp, 0.0, cp]];
    let rx = [[1.0, 0.0, 0.0], [0.0, cr, sr], [0.0, -sr, cr]];
    mat3_mul(&mat3_mul(&rz, &ry), &rx)
}

fn mat3_mul(a: &[[f64; 3]; 3], b: &[[f64; 3]; 3]) -> [[f64; 3]; 3] {
    let mut c = [[0.0; 3]; 3];
    for i in 0..3 {
        for j in 0..3 {
            c[i][j] = a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j];
        }
    }
    c
}

/// The `count(order)` square rotation matrix (row-major) for the Cartesian rotation `r`, written to `out`.
///
/// Entries outside the diagonal blocks are zero. `out` must hold `count(order)^2` values.
pub fn rotation(order: usize, r: &[[f64; 3]; 3], out: &mut [f64]) {
    let k = count(order);
    assert!(out.len() >= k * k, "sh::rotation: output holds {} of {} values", out.len(), k * k);
    out[..k * k].fill(0.0);
    out[0] = 1.0;
    if order == 0 {
        return;
    }
    // band 1 in (y, z, x) order: r1[a][b] with a, b in 0..3 standing for m = -1, 0, 1
    const PERM: [usize; 3] = [1, 2, 0];
    let mut r1 = [[0.0; 3]; 3];
    for a in 0..3 {
        for b in 0..3 {
            r1[a][b] = r[PERM[a]][PERM[b]];
        }
    }
    let mut prev: Vec<f64> = r1.iter().flatten().copied().collect();
    write_block(out, k, 1, &prev);
    for l in 2..=order {
        let w = 2 * l + 1;
        let mut cur = vec![0.0f64; w * w];
        for m in -(l as i64)..=(l as i64) {
            for n in -(l as i64)..=(l as i64) {
                cur[((m + l as i64) as usize) * w + (n + l as i64) as usize] = band_entry(l as i64, m, n, &r1, &prev);
            }
        }
        write_block(out, k, l, &cur);
        prev = cur;
    }
}

fn write_block(out: &mut [f64], k: usize, l: usize, block: &[f64]) {
    let w = 2 * l + 1;
    let off = l * l;
    for i in 0..w {
        out[(off + i) * k + off..(off + i) * k + off + w].copy_from_slice(&block[i * w..(i + 1) * w]);
    }
}

/// One entry `R^l_{m,n}` from band 1 (`r1`) and band `l - 1` (`prev`, row-major, width `2l - 1`).
fn band_entry(l: i64, m: i64, n: i64, r1: &[[f64; 3]; 3], prev: &[f64]) -> f64 {
    let d = if m == 0 { 1.0 } else { 0.0 };
    let am = m.abs() as f64;
    let lf = l as f64;
    let denom = if n.abs() == l { (2.0 * lf) * (2.0 * lf - 1.0) } else { lf * lf - (n * n) as f64 };
    let u = ((lf * lf - (m * m) as f64) / denom).sqrt();
    let v = ((1.0 + d) * (lf + am - 1.0) * (lf + am) / denom).sqrt() * (1.0 - 2.0 * d) * 0.5;
    let w = ((lf - am - 1.0) * (lf - am) / denom).max(0.0).sqrt() * (1.0 - d) * -0.5;
    let mut acc = 0.0;
    if u != 0.0 {
        acc += u * p_term(0, l, m, n, r1, prev);
    }
    if v != 0.0 {
        let vv = if m == 0 {
            p_term(1, l, 1, n, r1, prev) + p_term(-1, l, -1, n, r1, prev)
        } else if m > 0 {
            let p0 = p_term(1, l, m - 1, n, r1, prev);
            if m == 1 {
                p0 * core::f64::consts::SQRT_2
            } else {
                p0 - p_term(-1, l, 1 - m, n, r1, prev)
            }
        } else {
            let p1 = p_term(-1, l, -m - 1, n, r1, prev);
            if m == -1 {
                p1 * core::f64::consts::SQRT_2
            } else {
                p1 + p_term(1, l, m + 1, n, r1, prev)
            }
        };
        acc += v * vv;
    }
    if w != 0.0 {
        let ww = if m > 0 {
            p_term(1, l, m + 1, n, r1, prev) + p_term(-1, l, -m - 1, n, r1, prev)
        } else {
            p_term(1, l, m - 1, n, r1, prev) - p_term(-1, l, 1 - m, n, r1, prev)
        };
        acc += w * ww;
    }
    acc
}

/// The auxiliary `P^l_{i; a, b}` of the recursion.
fn p_term(i: i64, l: i64, a: i64, b: i64, r1: &[[f64; 3]; 3], prev: &[f64]) -> f64 {
    let wp = (2 * l - 1) as usize;
    let row = (i + 1) as usize;
    let at = |aa: i64, bb: usize| prev[((aa + l - 1) as usize) * wp + bb];
    let (ri1, rim1, ri0) = (r1[row][2], r1[row][0], r1[row][1]);
    if b == -l {
        ri1 * at(a, 0) + rim1 * at(a, wp - 1)
    } else if b == l {
        ri1 * at(a, wp - 1) - rim1 * at(a, 0)
    } else {
        ri0 * at(a, (b + l - 1) as usize)
    }
}

/// Max-rE order weights `P_n(cos(137.9 deg / (N + 1.51)))` for `n` in `0..=order` (Zotter and Frank's
/// approximation of the largest root of `P_{N+1}`), the taper a steered beam or a high-band decoder uses.
pub fn max_re_weights(order: usize) -> Vec<f64> {
    let x = (137.9f64.to_radians() / (order as f64 + 1.51)).cos();
    let mut w = vec![1.0f64; order + 1];
    if order >= 1 {
        w[1] = x;
    }
    for n in 2..=order {
        w[n] = ((2 * n - 1) as f64 * x * w[n - 1] - (n - 1) as f64 * w[n - 2]) / n as f64;
    }
    w
}

#[cfg(test)]
mod tests {
    use super::*;

    fn dir(azi: f64, zen: f64) -> [f64; 3] {
        [zen.sin() * azi.cos(), zen.sin() * azi.sin(), zen.cos()]
    }

    fn to_sph(v: [f64; 3]) -> (f64, f64) {
        (v[1].atan2(v[0]), v[2].clamp(-1.0, 1.0).acos())
    }

    #[test]
    fn rotation_is_orthogonal_and_moves_directions() {
        let order = 5;
        let k = count(order);
        let r = euler(0.7, -0.3, 1.1);
        let mut m = vec![0.0; k * k];
        rotation(order, &r, &mut m);
        // orthogonal
        for i in 0..k {
            for j in 0..k {
                let dot: f64 = (0..k).map(|t| m[i * k + t] * m[j * k + t]).sum();
                let want = if i == j { 1.0 } else { 0.0 };
                assert!((dot - want).abs() < 1e-9, "({i},{j}) {dot}");
            }
        }
        // the field of a plane wave at d, rotated, is the field of a plane wave at the rotated direction,
        // with the direction turned by r (field rotation) or its transpose (frame rotation)
        let (azi, zen) = (0.4, 1.2);
        let d = dir(azi, zen);
        let mut y = vec![0.0; k];
        real_row(order, azi, zen, &mut y);
        let ry: Vec<f64> = (0..k).map(|i| (0..k).map(|j| m[i * k + j] * y[j]).sum()).collect();
        let rd = [
            r[0][0] * d[0] + r[0][1] * d[1] + r[0][2] * d[2],
            r[1][0] * d[0] + r[1][1] * d[1] + r[1][2] * d[2],
            r[2][0] * d[0] + r[2][1] * d[1] + r[2][2] * d[2],
        ];
        let rtd = [
            r[0][0] * d[0] + r[1][0] * d[1] + r[2][0] * d[2],
            r[0][1] * d[0] + r[1][1] * d[1] + r[2][1] * d[2],
            r[0][2] * d[0] + r[1][2] * d[1] + r[2][2] * d[2],
        ];
        let err = |v: [f64; 3]| {
            let (a, z) = to_sph(v);
            let mut t = vec![0.0; k];
            real_row(order, a, z, &mut t);
            t.iter().zip(&ry).map(|(p, q)| (p - q).abs()).fold(0.0, f64::max)
        };
        assert!(err(rd).min(err(rtd)) < 1e-9, "rotated field is not a plane wave: {} {}", err(rd), err(rtd));
    }

    #[test]
    fn identity_rotation() {
        let k = count(3);
        let mut m = vec![0.0; k * k];
        rotation(3, &euler(0.0, 0.0, 0.0), &mut m);
        for i in 0..k {
            for j in 0..k {
                assert!((m[i * k + j] - if i == j { 1.0 } else { 0.0 }).abs() < 1e-12);
            }
        }
    }

    #[test]
    fn max_re_first_order() {
        // order 1: cos(137.9 / 2.51 deg) = 0.5746, close to the exact 1/sqrt(3) = 0.5774
        let w = max_re_weights(1);
        assert!((w[1] - 0.5774).abs() < 0.005);
    }
}
