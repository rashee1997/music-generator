//! A small JSON reader for the model voice (`model_voice.rs`): the preset arrives as the text the designer holds, and the
//! module has no dependencies to bring a full parser in. Objects keep their key order; numbers are f64.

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
    pub fn parse(s: &str) -> Result<Json, String> {
        let b = s.as_bytes();
        let mut i = 0;
        let v = value(b, &mut i)?;
        ws(b, &mut i);
        if i != b.len() {
            return Err(format!("trailing text at byte {i}"));
        }
        Ok(v)
    }
    pub fn get(&self, k: &str) -> &Json {
        if let Json::Obj(kv) = self {
            for (key, v) in kv {
                if key == k {
                    return v;
                }
            }
        }
        &NULL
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
    /// `obj[k]` as a number, or `d` when it is absent, null or not a number.
    pub fn num(&self, k: &str, d: f64) -> f64 {
        self.get(k).as_f64().unwrap_or(d)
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

fn ws(b: &[u8], i: &mut usize) {
    while *i < b.len() && matches!(b[*i], b' ' | b'\n' | b'\r' | b'\t') {
        *i += 1;
    }
}

fn value(b: &[u8], i: &mut usize) -> Result<Json, String> {
    ws(b, i);
    match b.get(*i) {
        None => Err("unexpected end".into()),
        Some(b'{') => {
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
                    _ => return Err(format!("object key expected at byte {}", *i)),
                };
                ws(b, i);
                if b.get(*i) != Some(&b':') {
                    return Err(format!("':' expected at byte {}", *i));
                }
                *i += 1;
                let v = value(b, i)?;
                kv.push((k, v));
                ws(b, i);
                match b.get(*i) {
                    Some(b',') => *i += 1,
                    Some(b'}') => {
                        *i += 1;
                        return Ok(Json::Obj(kv));
                    }
                    _ => return Err(format!("',' or '}}' expected at byte {}", *i)),
                }
            }
        }
        Some(b'[') => {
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
                    _ => return Err(format!("',' or ']' expected at byte {}", *i)),
                }
            }
        }
        Some(b'"') => {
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
                        let c = *b.get(*i).ok_or("bad escape")?;
                        *i += 1;
                        match c {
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
        Some(b't') if b[*i..].starts_with(b"true") => {
            *i += 4;
            Ok(Json::Bool(true))
        }
        Some(b'f') if b[*i..].starts_with(b"false") => {
            *i += 5;
            Ok(Json::Bool(false))
        }
        Some(b'n') if b[*i..].starts_with(b"null") => {
            *i += 4;
            Ok(Json::Null)
        }
        Some(_) => {
            let start = *i;
            while *i < b.len() && matches!(b[*i], b'-' | b'+' | b'.' | b'e' | b'E' | b'0'..=b'9') {
                *i += 1;
            }
            let t = core::str::from_utf8(&b[start..*i]).unwrap_or("");
            t.parse::<f64>().map(Json::Num).map_err(|_| format!("bad value at byte {start}"))
        }
    }
}
