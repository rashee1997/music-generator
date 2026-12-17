//! json.rs - the one dependency-free JSON reader of the Rust engines.
//!
//! Every crate of `scripts/rust_engine/` compiles for the pyo3 extension and for wasm32, so none may pull a
//! parser crate in. `sfz_core` and `wasm_preview` each had their own hand-written reader; this is the single one
//! they both use (`wasm_preview::mjson` re-exports it, `sfz_core::spec` reads its spec through it).
//!
//! The API is the union of what both callers had: `get`/`path`/`has`/`is_null` for navigation, `num`/`f`/`as_f64`,
//! `as_str`, `as_arr`, `truthy`, `set`/`keys`/`merged` for editing, and `points`/`interp` for breakpoint curves.
//!
//! Parsing keeps the behaviour both readers had: objects keep their key order, numbers are f64, a bare `NaN`
//! reads as null (the SFZ spec sends it for "no dynamics value"), and the first of two duplicate keys wins.

#[derive(Clone, Debug, PartialEq)]
pub enum Json {
    Null,
    Bool(bool),
    Num(f64),
    Str(String),
    Arr(Vec<Json>),
    Obj(Vec<(String, Json)>),
}

pub static NULL: Json = Json::Null;

impl Json {
    /// Read one JSON document. Nothing may follow it but whitespace.
    pub fn parse(s: &str) -> Result<Json, String> {
        let b = s.as_bytes();
        let mut i = 0;
        let v = value(b, &mut i)?;
        ws(b, &mut i);
        if i != b.len() {
            return Err(format!("unexpected text at byte {i}"));
        }
        Ok(v)
    }

    /// The value of `k`, or null when the object has no such key (or this is not an object).
    pub fn get(&self, k: &str) -> &Json {
        match self {
            Json::Obj(kv) => kv.iter().find(|(a, _)| a == k).map(|x| &x.1).unwrap_or(&NULL),
            _ => &NULL,
        }
    }

    /// Follow a path of keys, null at the first one that is missing.
    pub fn path(&self, keys: &[&str]) -> &Json {
        keys.iter().fold(self, |j, k| j.get(k))
    }

    pub fn has(&self, k: &str) -> bool {
        matches!(self, Json::Obj(kv) if kv.iter().any(|(key, _)| key == k))
    }

    pub fn is_null(&self) -> bool {
        matches!(self, Json::Null)
    }

    pub fn as_f64(&self) -> Option<f64> {
        match self {
            Json::Num(x) => Some(*x),
            Json::Bool(b) => Some(if *b { 1.0 } else { 0.0 }),
            _ => None,
        }
    }

    pub fn as_str(&self) -> Option<&str> {
        if let Json::Str(s) = self { Some(s) } else { None }
    }

    pub fn as_arr(&self) -> &[Json] {
        if let Json::Arr(a) = self { a } else { &[] }
    }

    /// `obj[k]` as a number, or `d` when it is absent, null or not a number.
    pub fn num(&self, k: &str, d: f64) -> f64 {
        self.get(k).as_f64().unwrap_or(d)
    }

    pub fn truthy(&self) -> bool {
        match self {
            Json::Null => false,
            Json::Bool(b) => *b,
            Json::Num(x) => *x != 0.0,
            Json::Str(s) => !s.is_empty(),
            Json::Arr(a) => !a.is_empty(),
            Json::Obj(o) => !o.is_empty(),
        }
    }

    pub fn set(&mut self, k: &str, v: Json) {
        if let Json::Obj(kv) = self {
            for (key, old) in kv.iter_mut() {
                if key == k {
                    *old = v;
                    return;
                }
            }
            kv.push((k.to_string(), v));
        }
    }

    pub fn keys(&self) -> Vec<&str> {
        if let Json::Obj(kv) = self { kv.iter().map(|(k, _)| k.as_str()).collect() } else { vec![] }
    }

    /// deep_merge.merge: `over` laid over `self`, nested objects merged, anything else replaced.
    pub fn merged(&self, over: &Json) -> Json {
        match (self, over) {
            (_, Json::Null) => self.clone(),
            (Json::Obj(_), Json::Obj(o)) => {
                let mut out = self.clone();
                for (k, v) in o {
                    let cur = out.get(k).clone();
                    let nv = if matches!(v, Json::Obj(_)) && matches!(cur, Json::Obj(_)) { cur.merged(v) } else { v.clone() };
                    out.set(k, nv);
                }
                out
            }
            (_, o) => o.clone(),
        }
    }
}

/// `j[k]` as a number, or `d`.
pub fn f(j: &Json, k: &str, d: f64) -> f64 {
    j.num(k, d)
}

/// A breakpoint list `[[x, y], ...]` of a JSON array, sorted by x (a malformed point is skipped).
pub fn points(j: &Json) -> Vec<(f64, f64)> {
    let mut v: Vec<(f64, f64)> = j
        .as_arr()
        .iter()
        .filter_map(|p| {
            let a = p.as_arr();
            Some((a.first()?.as_f64()?, a.get(1)?.as_f64()?))
        })
        .collect();
    v.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap_or(std::cmp::Ordering::Equal));
    v
}

/// `np.interp` over breakpoints sorted by x (held flat past both ends).
pub fn interp(pts: &[(f64, f64)], x: f64) -> f64 {
    if pts.is_empty() {
        return 0.0;
    }
    if x <= pts[0].0 {
        return pts[0].1;
    }
    let last = pts[pts.len() - 1];
    if x >= last.0 {
        return last.1;
    }
    let j = pts.partition_point(|p| p.0 <= x) - 1;
    let (x0, y0) = pts[j];
    let (x1, y1) = pts[j + 1];
    if x1 <= x0 {
        return y1;
    }
    y0 + (y1 - y0) * (x - x0) / (x1 - x0)
}

fn ws(b: &[u8], i: &mut usize) {
    while *i < b.len() && b[*i].is_ascii_whitespace() {
        *i += 1;
    }
}

fn value(b: &[u8], i: &mut usize) -> Result<Json, String> {
    ws(b, i);
    let c = *b.get(*i).ok_or("unexpected end")?;
    match c {
        b'{' => {
            *i += 1;
            let mut kv = Vec::new();
            ws(b, i);
            if b.get(*i) == Some(&b'}') {
                *i += 1;
                return Ok(Json::Obj(kv));
            }
            loop {
                ws(b, i);
                let k = match value(b, i)? {
                    Json::Str(s) => s,
                    _ => return Err(format!("object key expected at byte {i}")),
                };
                ws(b, i);
                if b.get(*i) != Some(&b':') {
                    return Err(format!("':' expected at byte {i}"));
                }
                *i += 1;
                kv.push((k, value(b, i)?));
                ws(b, i);
                match b.get(*i) {
                    Some(b',') => *i += 1,
                    Some(b'}') => {
                        *i += 1;
                        return Ok(Json::Obj(kv));
                    }
                    _ => return Err(format!("',' or '}}' expected at byte {i}")),
                }
            }
        }
        b'[' => {
            *i += 1;
            let mut a = Vec::new();
            ws(b, i);
            if b.get(*i) == Some(&b']') {
                *i += 1;
                return Ok(Json::Arr(a));
            }
            loop {
                a.push(value(b, i)?);
                ws(b, i);
                match b.get(*i) {
                    Some(b',') => *i += 1,
                    Some(b']') => {
                        *i += 1;
                        return Ok(Json::Arr(a));
                    }
                    _ => return Err(format!("',' or ']' expected at byte {i}")),
                }
            }
        }
        b'"' => {
            *i += 1;
            let mut s = String::new();
            loop {
                match b.get(*i) {
                    None => return Err("unterminated string".into()),
                    Some(b'"') => {
                        *i += 1;
                        return Ok(Json::Str(s));
                    }
                    Some(b'\\') => {
                        *i += 1;
                        let e = *b.get(*i).ok_or("bad escape")?;
                        *i += 1;
                        match e {
                            b'n' => s.push('\n'),
                            b't' => s.push('\t'),
                            b'r' => s.push('\r'),
                            b'b' => s.push('\u{8}'),
                            b'f' => s.push('\u{c}'),
                            b'u' => {
                                let h = core::str::from_utf8(b.get(*i..*i + 4).ok_or("bad \\u")?).map_err(|_| "bad \\u")?;
                                let cp = u32::from_str_radix(h, 16).map_err(|_| "bad \\u")?;
                                *i += 4;
                                s.push(char::from_u32(cp).unwrap_or('\u{fffd}'));
                            }
                            other => s.push(other as char),
                        }
                    }
                    Some(_) => {
                        // copy one UTF-8 sequence whole
                        let start = *i;
                        *i += 1;
                        while *i < b.len() && (b[*i] & 0xC0) == 0x80 {
                            *i += 1;
                        }
                        s.push_str(core::str::from_utf8(&b[start..*i]).unwrap_or("\u{fffd}"));
                    }
                }
            }
        }
        b't' if b[*i..].starts_with(b"true") => {
            *i += 4;
            Ok(Json::Bool(true))
        }
        b'f' if b[*i..].starts_with(b"false") => {
            *i += 5;
            Ok(Json::Bool(false))
        }
        b'n' if b[*i..].starts_with(b"null") => {
            *i += 4;
            Ok(Json::Null)
        }
        b'N' if b[*i..].starts_with(b"NaN") => {
            *i += 3;
            Ok(Json::Null)
        }
        _ => {
            let start = *i;
            while *i < b.len() && matches!(b[*i], b'-' | b'+' | b'.' | b'e' | b'E' | b'0'..=b'9') {
                *i += 1;
            }
            let t = core::str::from_utf8(&b[start..*i]).unwrap_or("");
            t.parse::<f64>().map(Json::Num).map_err(|_| format!("bad value at byte {start}"))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_objects_arrays_strings_and_numbers() {
        let j = Json::parse(r#"{"a": [1, 2.5, true, null], "s": "é\ntab\there", "o": {"x": -1e3}}"#).unwrap();
        assert_eq!(j.get("a").as_arr().len(), 4);
        assert_eq!(j.get("a").as_arr()[1].as_f64(), Some(2.5));
        assert_eq!(j.get("s").as_str(), Some("é\ntab\there"));
        assert_eq!(j.path(&["o", "x"]).as_f64(), Some(-1000.0));
        assert!(j.get("missing").is_null());
        assert!(j.has("a") && !j.has("missing"));
    }

    #[test]
    fn nan_reads_as_null() {
        assert_eq!(Json::parse("NaN").unwrap(), Json::Null);
    }

    #[test]
    fn bool_is_a_number_and_a_non_array_is_empty() {
        assert_eq!(Json::Bool(true).as_f64(), Some(1.0));
        assert_eq!(Json::Null.as_arr(), &[] as &[Json]);
    }

    #[test]
    fn trailing_text_is_an_error() {
        assert!(Json::parse("{} x").is_err());
    }

    #[test]
    fn merge_and_set() {
        let base = Json::parse(r#"{"a": {"b": 1, "c": 2}, "d": 3}"#).unwrap();
        let over = Json::parse(r#"{"a": {"c": 9}, "d": 4}"#).unwrap();
        let m = base.merged(&over);
        assert_eq!(m.path(&["a", "b"]).as_f64(), Some(1.0));
        assert_eq!(m.path(&["a", "c"]).as_f64(), Some(9.0));
        assert_eq!(m.get("d").as_f64(), Some(4.0));
        let mut e = base.clone();
        e.set("d", Json::Num(7.0));
        assert_eq!(e.get("d").as_f64(), Some(7.0));
        assert_eq!(base.get("d").as_f64(), Some(3.0));
    }

    #[test]
    fn points_sort_and_interp_hold_flat() {
        let j = Json::parse(r#"[[2, 100], [0, 20]]"#).unwrap();
        assert_eq!(points(&j), vec![(0.0, 20.0), (2.0, 100.0)]);
        let p = [(0.0, 20.0), (2.0, 100.0)];
        assert_eq!(interp(&p, -1.0), 20.0);
        assert_eq!(interp(&p, 1.0), 60.0);
        assert_eq!(interp(&p, 9.0), 100.0);
        assert_eq!(interp(&[], 1.0), 0.0);
    }
}
