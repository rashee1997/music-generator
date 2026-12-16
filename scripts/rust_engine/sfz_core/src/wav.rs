//! A WAV reader for the sampler: PCM 8/16/24/32-bit, IEEE float 32/64, `WAVE_FORMAT_EXTENSIBLE`, and the first
//! loop of the `smpl` chunk. Integers are scaled as libsndfile scales them (16-bit by 1/32768, 24-bit by 1/8388608,
//! 32-bit by 1/2147483648, 8-bit offset by 128), so a 16- or 24-bit file reads to the same f32 values `soundfile`
//! gives `sfz_py`. Mono is doubled to stereo and channels past the second are dropped, as `sfz_py._load_sample` does.
//!
//! Anything else (FLAC, Ogg, RF64, compressed WAV) is an error; the native engine then asks Python's `soundfile`
//! for the frames, and the browser decodes with Web Audio.

/// A decoded sample: interleaved stereo f32.
#[derive(Clone, Debug, Default)]
pub struct Sample {
    pub data: Vec<f32>,
    pub frames: usize,
    pub fs: f64,
    /// (start, end) frames of the first `smpl` loop, when the file has one with end > start
    pub smpl_loop: Option<(usize, usize)>,
}

impl Sample {
    /// From interleaved frames of `channels` channels (mono doubled, extra channels dropped).
    pub fn from_interleaved(x: &[f32], channels: usize, fs: f64, smpl_loop: Option<(usize, usize)>) -> Result<Sample, String> {
        if channels == 0 {
            return Err("no channels".into());
        }
        let frames = x.len() / channels;
        if frames == 0 {
            return Err("empty".into());
        }
        let mut data = Vec::with_capacity(frames * 2);
        for f in 0..frames {
            let l = x[f * channels];
            let r = if channels > 1 { x[f * channels + 1] } else { l };
            data.push(l);
            data.push(r);
        }
        Ok(Sample { data, frames, fs, smpl_loop })
    }
}

fn u16le(b: &[u8], o: usize) -> u16 {
    u16::from_le_bytes([b[o], b[o + 1]])
}
fn u32le(b: &[u8], o: usize) -> u32 {
    u32::from_le_bytes([b[o], b[o + 1], b[o + 2], b[o + 3]])
}

/// The first loop of a RIFF `smpl` chunk: the header is 36 bytes, each loop record 24 bytes, its start and end at
/// bytes 8 and 12 (Microsoft RIFF layout), as `sfz_py.smpl_loop` reads it.
pub fn smpl_loop(bytes: &[u8]) -> Option<(usize, usize)> {
    if bytes.len() < 12 || &bytes[0..4] != b"RIFF" || &bytes[8..12] != b"WAVE" {
        return None;
    }
    let mut o = 12usize;
    while o + 8 <= bytes.len() {
        let id = &bytes[o..o + 4];
        let n = u32le(bytes, o + 4) as usize;
        let body = o + 8;
        if id == b"smpl" {
            let end = (body + n).min(bytes.len());
            let b = &bytes[body..end];
            if b.len() >= 60 && u32le(b, 28) >= 1 {
                let (s, e) = (u32le(b, 44) as usize, u32le(b, 48) as usize);
                if e > s {
                    return Some((s, e));
                }
            }
            return None;
        }
        o = body + n + (n & 1);
    }
    None
}

/// Decode a whole WAV file held in memory.
pub fn decode(bytes: &[u8]) -> Result<Sample, String> {
    if bytes.len() < 12 || &bytes[0..4] != b"RIFF" || &bytes[8..12] != b"WAVE" {
        return Err("not a RIFF/WAVE file".into());
    }
    let mut o = 12usize;
    let mut fmt: Option<(u16, usize, u32, u16)> = None; // (format, channels, rate, bits)
    let mut data: Option<&[u8]> = None;
    while o + 8 <= bytes.len() {
        let id = &bytes[o..o + 4];
        let n = u32le(bytes, o + 4) as usize;
        let body = o + 8;
        let end = (body + n).min(bytes.len());
        if id == b"fmt " && end - body >= 16 {
            let f = &bytes[body..end];
            let mut tag = u16le(f, 0);
            let ch = u16le(f, 2) as usize;
            let rate = u32le(f, 4);
            let bits = u16le(f, 14);
            if tag == 0xFFFE && f.len() >= 26 {
                tag = u16le(f, 24); // the SubFormat GUID's first two bytes: 1 PCM, 3 float
            }
            fmt = Some((tag, ch, rate, bits));
        } else if id == b"data" {
            data = Some(&bytes[body..end]);
        }
        o = body + n + (n & 1);
    }
    let (tag, ch, rate, bits) = fmt.ok_or("no fmt chunk")?;
    let d = data.ok_or("no data chunk")?;
    if ch == 0 || rate == 0 {
        return Err("bad fmt chunk".into());
    }
    let x: Vec<f32> = match (tag, bits) {
        (1, 8) => d.iter().map(|&b| (b as f32 - 128.0) / 128.0).collect(),
        (1, 16) => d.chunks_exact(2).map(|c| i16::from_le_bytes([c[0], c[1]]) as f32 / 32768.0).collect(),
        (1, 24) => d
            .chunks_exact(3)
            .map(|c| ((i32::from_le_bytes([0, c[0], c[1], c[2]]) >> 8) as f64 / 8388608.0) as f32)
            .collect(),
        (1, 32) => d
            .chunks_exact(4)
            .map(|c| (i32::from_le_bytes([c[0], c[1], c[2], c[3]]) as f64 / 2147483648.0) as f32)
            .collect(),
        (3, 32) => d.chunks_exact(4).map(|c| f32::from_le_bytes([c[0], c[1], c[2], c[3]])).collect(),
        (3, 64) => d
            .chunks_exact(8)
            .map(|c| f64::from_le_bytes([c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7]]) as f32)
            .collect(),
        _ => return Err(format!("WAV format {tag} with {bits}-bit samples is not read here")),
    };
    Sample::from_interleaved(&x, ch, rate as f64, smpl_loop(bytes))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn wav16(frames: &[i16], ch: u16, smpl: Option<(u32, u32)>) -> Vec<u8> {
        let mut v = Vec::new();
        v.extend_from_slice(b"RIFF\0\0\0\0WAVEfmt ");
        v.extend_from_slice(&16u32.to_le_bytes());
        v.extend_from_slice(&1u16.to_le_bytes());
        v.extend_from_slice(&ch.to_le_bytes());
        v.extend_from_slice(&44100u32.to_le_bytes());
        v.extend_from_slice(&(44100u32 * 2 * ch as u32).to_le_bytes());
        v.extend_from_slice(&(2 * ch).to_le_bytes());
        v.extend_from_slice(&16u16.to_le_bytes());
        v.extend_from_slice(b"data");
        v.extend_from_slice(&((frames.len() * 2) as u32).to_le_bytes());
        for s in frames {
            v.extend_from_slice(&s.to_le_bytes());
        }
        if let Some((s, e)) = smpl {
            v.extend_from_slice(b"smpl");
            v.extend_from_slice(&60u32.to_le_bytes());
            let mut b = vec![0u8; 60];
            b[28..32].copy_from_slice(&1u32.to_le_bytes());
            b[44..48].copy_from_slice(&s.to_le_bytes());
            b[48..52].copy_from_slice(&e.to_le_bytes());
            v.extend_from_slice(&b);
        }
        v
    }

    #[test]
    fn mono_16_bit_with_loop() {
        let s = decode(&wav16(&[0, 16384, -32768], 1, Some((1, 2)))).unwrap();
        assert_eq!(s.frames, 3);
        assert_eq!(s.data, vec![0.0, 0.0, 0.5, 0.5, -1.0, -1.0]);
        assert_eq!(s.smpl_loop, Some((1, 2)));
    }

    #[test]
    fn stereo_no_loop() {
        let s = decode(&wav16(&[1, 2, 3, 4], 2, None)).unwrap();
        assert_eq!(s.frames, 2);
        assert_eq!(s.smpl_loop, None);
    }
}

/// Samples read from disk: WAV decoded here; anything else (FLAC, Ogg) through `other`, when the caller has a decoder.
pub struct DiskSamples<'a> {
    pub other: Option<&'a mut dyn FnMut(&str) -> Result<Sample, String>>,
}

impl crate::render::SampleSource for DiskSamples<'_> {
    fn load(&mut self, path: &str) -> Result<std::sync::Arc<Sample>, String> {
        let name = crate::parse::basename(path).to_string();
        let is_wav = name.to_ascii_lowercase().ends_with(".wav");
        if is_wav {
            let bytes = std::fs::read(path).map_err(|e| format!("sample {name} could not be read: {e}"))?;
            match decode(&bytes) {
                Ok(s) => return Ok(std::sync::Arc::new(s)),
                Err(e) if self.other.is_none() => return Err(format!("sample {name} could not be read: {e}")),
                Err(_) => {}
            }
        }
        match self.other.as_mut() {
            Some(f) => f(path).map(std::sync::Arc::new),
            None => Err(format!("sample {name} could not be read: only WAV is decoded here")),
        }
    }
}
