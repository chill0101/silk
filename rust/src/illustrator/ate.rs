//! Bounded parser for the ASCII85-encoded Adobe Text Engine dictionary.
use super::*;
use crate::engine::a;
type Entries = HashMap<(usize, usize), Vec<V>>;

fn decode(lines: &[&str], secondary: bool) -> Result<Vec<u8>, V> {
    let marker = if secondary {
        "/AI11UndoFreeTextDocument : /ASCII85Decode ,"
    } else {
        "/AI11TextDocument : /ASCII85Decode ,"
    };
    let start = lines.iter().position(|s| *s == marker).ok_or_else(bad)?;
    let mut buf = vec![];
    let mut value = 0u64;
    let mut count = 0;
    for l in &lines[start + 1..] {
        let payload = l.strip_prefix('%').ok_or_else(bad)?;
        for x in payload.split("~>").next().unwrap().bytes() {
            if x.is_ascii_whitespace() {
                continue;
            }
            if x == b'z' && count == 0 {
                buf.extend([0; 4])
            } else if (33..=117).contains(&x) {
                value = value * 85 + u64::from(x - 33);
                count += 1;
                if count == 5 {
                    buf.extend(u32::try_from(value).map_err(|_| bad())?.to_be_bytes());
                    value = 0;
                    count = 0
                }
            } else {
                return Err(bad());
            }
            if buf.len() > 8388608 {
                return Err(limit());
            }
        }
        if payload.contains("~>") {
            if count == 1 {
                return Err(bad());
            }
            if count > 1 {
                for _ in count..5 {
                    value = value * 85 + 84
                }
                buf.extend(&u32::try_from(value).map_err(|_| bad())?.to_be_bytes()[..count - 1]);
            }
            return Ok(buf);
        }
    }
    Err(bad())
}
struct Reader<'a> {
    bytes: &'a [u8],
    i: usize,
    count: usize,
}
impl<'a> Reader<'a> {
    fn tok(&mut self) -> Result<&'a [u8], V> {
        let b = self.bytes;
        while self.i < b.len() && b[self.i].is_ascii_whitespace() {
            self.i += 1
        }
        let start = self.i;
        if start == b.len() {
            return Ok(b"");
        }
        self.count += 1;
        if self.count > 400000 {
            return Err(limit());
        }
        match b[start] {
            b'<' | b'>' => self.i += 2,
            b'[' | b']' => self.i += 1,
            b'(' => {
                self.i += 1;
                while self.i < b.len() && b[self.i] != b')' {
                    self.i += if b[self.i] == 92 { 2 } else { 1 }
                }
                self.i += 1
            }
            _ => {
                while self.i < b.len()
                    && !b[self.i].is_ascii_whitespace()
                    && !b"[]<>()".contains(&b[self.i])
                {
                    self.i += 1
                }
            }
        }
        if self.i <= start || self.i > b.len() {
            return Err(bad());
        }
        Ok(&b[start..self.i])
    }
    fn parse(&mut self, t: &[u8], depth: usize) -> Reply {
        if depth > 64 {
            return Err(limit());
        }
        match t {
            b"<<" => {
                let mut map = serde_json::Map::new();
                loop {
                    let k = self.tok()?;
                    if k == b">>" || (depth == 0 && k.is_empty()) {
                        break;
                    }
                    if !k.starts_with(b"/") {
                        return Err(bad());
                    }
                    let token = self.tok()?;
                    map.insert(
                        String::from_utf8_lossy(k).into_owned(),
                        self.parse(token, depth + 1)?,
                    );
                }
                Ok(V::Object(map))
            }
            b"[" => {
                let mut arr = Vec::new();
                loop {
                    let token = self.tok()?;
                    if token == b"]" {
                        break;
                    }
                    arr.push(self.parse(token, depth + 1)?)
                }
                Ok(V::Array(arr))
            }
            b"true" => Ok(true.into()),
            b"false" => Ok(false.into()),
            _ if t.starts_with(b"(") => {
                let mut data = vec![];
                let mut chars = t[1..t.len() - 1].iter();
                while let Some(mut c) = chars.next() {
                    if *c == 92 {
                        c = chars.next().ok_or_else(bad)?
                    }
                    data.push(*c)
                }
                if data.starts_with(&[254, 255]) {
                    Ok(String::from_utf16_lossy(
                        &data[2..]
                            .chunks_exact(2)
                            .map(|p| u16::from_be_bytes([p[0], p[1]]))
                            .collect::<Vec<_>>(),
                    )
                    .into())
                } else {
                    Ok(data.iter().map(|x| *x as char).collect::<String>().into())
                }
            }
            _ if t.starts_with(b"/") => Ok(String::from_utf8_lossy(t).into_owned().into()),
            _ => Ok(String::from_utf8_lossy(t)
                .parse::<f64>()
                .ok()
                .filter(|x| x.is_finite())
                .ok_or_else(bad)?
                .into()),
        }
    }
}
fn items<'a>(n: &'a V, k: &str, out: &mut Vec<&'a V>) {
    if n["/99"] == k {
        out.push(n)
    } else {
        for child in a(&n["/6"]) {
            items(child, k, out)
        }
    }
}
fn number(v: &V, default: f64) -> f64 {
    v.as_f64().unwrap_or(default)
}
pub(super) fn read(lines: &[&str], left: f64, top: f64, secondary: bool) -> Result<Entries, V> {
    let mut entries = Entries::new();
    if !lines.iter().any(|l| l.contains("/StoryIndex ")) {
        return Ok(entries);
    }
    if secondary
        && !lines
            .iter()
            .any(|l| matches!(*l, "1 /FreeUndo ," | "%_1 /FreeUndo ,"))
    {
        return Ok(entries);
    }
    let bytes = decode(lines, secondary)?;
    let tree = Reader {
        bytes: &bytes,
        i: 0,
        count: 0,
    }
    .parse(b"<<", 0)?;
    let resources = &tree["/0"];
    let fonts = &resources["/1"]["/0"];
    let frames = &resources["/8"]["/0"];
    let named = &resources["/5"]["/0"];
    let origin = lines
        .iter()
        .find(|l| l.ends_with(" /RulerOrigin ,"))
        .map(|l| nums(l.trim_end_matches(" ,"), 2))
        .transpose()?
        .unwrap_or(vec![0., 0.]);
    let default = &tree["/1"]["/2"];
    let mut total = 0;
    for (i, story) in a(&tree["/1"]["/1"]).iter().enumerate() {
        let content = &story["/0"];
        let units = content["/0"]
            .as_str()
            .ok_or_else(bad)?
            .encode_utf16()
            .collect::<Vec<_>>();
        let runs = a(&content["/6"]["/0"]);
        let (mut pos, mut ri, mut end, mut frame) = (0usize, 0, 0usize, 0);
        let mut style = &V::Null;
        for pc in a(&story["/1"]["/2"]) {
            let mut layouts = vec![];
            items(pc, "/F", &mut layouts);
            for layout in layouts {
                let info = &frames[number(&layout["/10"], 0.) as usize]["/0"];
                let m = &info["/2"]["/2"];
                let (aa, b, c, d, tx, ty) = (
                    number(&m[0], 1.),
                    number(&m[1], 0.),
                    number(&m[2], 0.),
                    number(&m[3], 1.),
                    number(&m[4], 0.),
                    number(&m[5], 0.),
                );
                let absolute =
                    !layout["/0"].is_null() || !info["/0"].is_null() || !info["/1"].is_null();
                let mut slots = vec![];
                let mut segments = vec![];
                items(layout, "/S", &mut segments);
                for seg in segments {
                    let length = number(&seg["/15"]["/0"], 0.) as usize;
                    if length == 0 {
                        continue;
                    }
                    let start = pos;
                    let stop = pos.saturating_add(length).min(units.len());
                    while pos < stop {
                        while pos >= end && ri < runs.len() {
                            let span = &runs[ri];
                            ri += 1;
                            end = end.saturating_add(number(&span["/1"], 0.) as usize);
                            let source = &span["/0"]["/0"];
                            style = if let Some(idx) = source.as_f64() {
                                &named[idx as usize]["/0"]["/6"]
                            } else {
                                &source["/6"]
                            };
                        }
                        let mut next = if end > pos { stop.min(end) } else { stop };
                        if next < stop
                            && (0xD800..=0xDBFF).contains(&units[next - 1])
                            && (0xDC00..=0xDFFF).contains(&units[next])
                        {
                            next += 1;
                        }
                        let value = String::from_utf16_lossy(&units[pos..next])
                            .replace(['\n', '\r', '\u{3}'], "");
                        let begin = pos;
                        pos = next;
                        if value.is_empty() {
                            continue;
                        }
                        let mut glyphs = vec![];
                        items(seg, "/G", &mut glyphs);
                        let Some(g) = glyphs.first() else { continue };
                        let rect = if g["/8"].is_array() {
                            &g["/8"]
                        } else {
                            &g["/9"]
                        };
                        if a(rect).len() < 2 {
                            continue;
                        }
                        let mut dx = number(&rect[0], 0.);
                        if a(rect).len() >= 3 && begin > start {
                            dx += (number(&rect[2], dx) - dx) * (begin - start) as f64
                                / (stop - start) as f64;
                        }
                        let dy = number(&rect[1], 0.) - number(&g["/1"][1], 0.);
                        let x =
                            aa * dx + c * dy + tx - (if absolute { origin[0] } else { 0. }) - left;
                        let y =
                            b * dx + d * dy + ty - (if absolute { origin[1] } else { 0. }) + top;
                        let font = number(&style["/0"], number(&default["/0"], 0.)) as usize;
                        let family = fonts[font]["/0"]["/0"]["/0"].as_str().unwrap_or("Arial");
                        let size = number(&style["/1"], number(&default["/1"], 12.));
                        let channels = a(&style["/53"]["/0"]["/1"]);
                        let color = if channels.len() == 4
                            && channels
                                .iter()
                                .all(|x| (0.0..=1.).contains(&number(x, -1.)))
                        {
                            json!(&channels[1..])
                        } else {
                            json!([0, 0, 0])
                        };
                        total += 1;
                        if total > 10000 || value.chars().count() > 65536 {
                            return Err(limit());
                        }
                        let mut attrs = json!({});
                        let lower = family.to_lowercase();
                        if lower.contains("bold") {
                            attrs["weight"] = 700.into()
                        }
                        if lower.contains("italic") || lower.contains("oblique") {
                            attrs["italic"] = true.into()
                        }
                        for (name, key, min, max) in [
                            ("leading", "/5", 0.01, 1e7),
                            ("tracking", "/8", -1000., 10000.),
                            ("baselineShift", "/9", -10000., 10000.),
                        ] {
                            if let Some(v) = style[key].as_f64() {
                                if v >= min && v <= max {
                                    attrs[name] = v.into()
                                }
                            }
                        }
                        slots.push(json!([
                            value,
                            family,
                            size,
                            [aa, b, c, d, x, y],
                            color,
                            begin,
                            attrs
                        ]));
                    }
                }
                entries.insert((i, frame), slots);
                frame += 1
            }
        }
    }
    Ok(entries)
}
