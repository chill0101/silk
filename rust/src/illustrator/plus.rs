use super::*;
use crate::engine::{a, f, s};
use base64::{engine::general_purpose::STANDARD, Engine};

pub(super) fn catalog(
    lines: &[&str],
) -> Result<(Vec<V>, Vec<V>, HashMap<String, String>, Vec<usize>), V> {
    let mut sheets = vec![];
    let mut gradients = vec![];
    let mut names = HashMap::new();
    let mut indices = vec![];
    let (mut name, mut p1, mut p2) = (String::new(), None, None);
    let mut symbol = false;
    let mut grad = String::new();
    let mut radial = false;
    let mut stops = Vec::new();
    for (i, l) in lines.iter().enumerate() {
        let t = l.trim().trim_start_matches("%_").trim();
        if t.contains("/UnicodeString (Name)") && t.starts_with('(') {
            name = label(t.split("/UnicodeString").next().unwrap(), false)?;
        }
        if t.starts_with("(PositionPoint") && i > 0 {
            let prev = lines[i - 1].trim_start_matches("%_");
            if prev.contains("/RealPoint") {
                let v = nums(prev, 2)?;
                if t.contains("Point1") {
                    p1 = Some(v)
                } else if t.contains("Point2") {
                    p2 = Some(v)
                }
            }
        }
        if let (Some(u), Some(v)) = (&p1, &p2) {
            if sheets.len() >= 128 {
                return Err(limit());
            }
            let k = sheets.len() + 1;
            let (w, h) = ((u[0] - v[0]).abs(), (u[1] - v[1]).abs());
            if w > 0. && h > 0. {
                sheets.push(json!({"id":format!("board{k}"),"name":if name.is_empty(){format!("Board {k}")}else{name.clone()},"width":w,"height":h,"x":u[0].min(v[0]),"y":u[1].max(v[1])}))
            }
            p1 = None;
            p2 = None;
            name.clear()
        }
        if l.ends_with("_BeginSymbol") && l.starts_with("%AI") {
            symbol = true
        }
        if symbol {
            indices.push(i)
        }
        if l.ends_with("_EndSymbol") && l.starts_with("%AI") {
            symbol = false
        }
        if t.ends_with(" Bd") && t.contains('(') {
            grad = label(t, false)?;
            radial = nums(t, 2)?[0] == 1.;
            stops.clear()
        }
        if !grad.is_empty() && t.ends_with(" Bs") {
            let values = t
                .split_whitespace()
                .take_while(|x| *x != "Bs")
                .map(|x| x.parse::<f64>())
                .collect::<Result<Vec<_>, _>>();
            if let Ok(v) = values {
                let n = v.len();
                if n < 4 {
                    continue;
                }
                let (c, o) = if n >= 12 {
                    (v[4..7].to_vec(), v[n - 4])
                } else if n >= 10 {
                    (v[4..7].to_vec(), 1.)
                } else if n >= 7 {
                    (v[..3].iter().map(|x| (1. - x) * (1. - v[3])).collect(), 1.)
                } else if n == 6 {
                    (v[..3].to_vec(), 1.)
                } else {
                    (vec![v[0]; 3], 1.)
                };
                if c.iter().all(|x| (0.0..=1.).contains(x))
                    && (0.0..=100.).contains(&v[n - 1])
                    && (0.0..=1.).contains(&o)
                {
                    stops.push(json!({"offset":v[n-1]/100.,"color":{"type":"srgb","channels":c},"opacity":o}))
                }
            }
        }
        if t == "BD" && !grad.is_empty() && !stops.is_empty() {
            if gradients.len() >= 512 || stops.len() > 1024 {
                return Err(limit());
            }
            stops.sort_by(|x, y| f(&x["offset"]).total_cmp(&f(&y["offset"])));
            let key = format!("gradient{}", gradients.len() + 1);
            names.insert(std::mem::take(&mut grad), key.clone());
            gradients.push(json!({"id":key,"type":if radial{"radialGradient"}else{"linearGradient"},"attrs":{},"stops":stops}));
        }
    }
    if symbol {
        return Err(bad());
    }
    Ok((sheets, gradients, names, indices))
}
pub(super) fn bounds(n: &V) -> [f64; 4] {
    let c = &n["content"];
    let m = &n["transform"];
    if c["type"] == "path" {
        let mut bb = [
            f64::INFINITY,
            f64::INFINITY,
            f64::NEG_INFINITY,
            f64::NEG_INFINITY,
        ];
        for cmd in a(&c["commands"]) {
            for p in a(&cmd["points"]).chunks_exact(2) {
                for j in 0..2 {
                    bb[j] = bb[j].min(f(&p[j]));
                    bb[j + 2] = bb[j + 2].max(f(&p[j]))
                }
            }
        }
        return bb;
    }
    let (w, h, dy) = if c["type"] == "text" {
        let h = f(&c["fontSize"]);
        (s(&c["value"]).chars().count() as f64 * h * 0.6, h, -h)
    } else {
        (f(&c["width"]), f(&c["height"]), 0.)
    };
    let (x, y) = (f(&m[4]) + dy * f(&m[2]), f(&m[5]) + dy * f(&m[3]));
    let (a, b, c, d) = (f(&m[0]) * w, f(&m[1]) * w, f(&m[2]) * h, f(&m[3]) * h);
    [
        x + a.min(0.) + c.min(0.),
        y + b.min(0.) + d.min(0.),
        x + a.max(0.) + c.max(0.),
        y + b.max(0.) + d.max(0.),
    ]
}
fn distribute(
    mut n: V,
    sheets: &[V],
    left: f64,
    top: f64,
    remaining: &mut usize,
    flags: &mut [bool; 2],
) -> Result<Vec<(usize, V)>, V> {
    let mut by = std::collections::BTreeMap::<usize, Vec<V>>::new();
    if let Some(children) = n["content"].get_mut("children").and_then(V::as_array_mut) {
        if children.is_empty() {
            by.insert(0, vec![]);
        }
        for c in std::mem::take(children) {
            for (k, child) in distribute(c, sheets, left, top, remaining, flags)? {
                by.entry(k).or_default().push(child)
            }
        }
    } else {
        let [x, y, r, b] = bounds(&n);
        for (k, sheet) in sheets.iter().enumerate() {
            let (u, v) = (f(&sheet["x"]) - left, top - f(&sheet["y"]));
            if r >= u && x <= u + f(&sheet["width"]) && b >= v && y <= v + f(&sheet["height"]) {
                by.insert(k, vec![]);
            }
        }
        if by.is_empty() {
            by.insert(0, vec![]);
            flags[0] = true
        }
        if by.len() > 1 {
            flags[1] = true
        }
    }
    let mut out = vec![];
    for (i, (k, kids)) in by.into_iter().enumerate() {
        if *remaining == 0 {
            return Err(limit());
        }
        *remaining -= 1;
        let mut v = n.clone();
        if i > 0 {
            v["id"] = format!("{}_b{}", s(&v["id"]), k + 1).into()
        }
        if v["content"]["children"].is_array() {
            v["content"]["children"] = V::Array(kids)
        }
        out.push((k, v))
    }
    Ok(out)
}
pub(super) fn boards(
    mut sheets: Vec<V>,
    children: Vec<V>,
    left: f64,
    top: f64,
    width: f64,
    height: f64,
    candidates: &mut Vec<V>,
    layers: &mut Vec<String>,
    flags: &mut [bool; 2],
) -> Result<Vec<V>, V> {
    let has_boards = !sheets.is_empty();
    if !has_boards {
        sheets.push(json!({"id":"canvas","name":"Illustrator","width":width,"height":height,"x":left,"y":top}))
    }
    let mut buckets = vec![vec![]; sheets.len()];
    let mut remaining = 10000;
    for v in children {
        for (k, v) in distribute(v, &sheets, left, top, &mut remaining, flags)? {
            buckets[k].push(v)
        }
    }
    layers.clear();
    fn gather(n: &V, layers: &mut Vec<String>) {
        if n["content"]["type"] == "layer" {
            layers.push(s(&n["id"]).to_string())
        }
        for ch in a(&n["content"]["children"]) {
            gather(ch, layers)
        }
    }
    for (board, mut list) in sheets.iter_mut().zip(buckets) {
        for n in &mut list {
            normalize(n, candidates);
            gather(n, layers);
            n["transform"][4] = (f(&n["transform"][4]) + (left - f(&board["x"]))).into();
            n["transform"][5] = (f(&n["transform"][5]) + (f(&board["y"]) - top)).into()
        }
        let m = board.as_object_mut().unwrap();
        m.remove("x");
        m.remove("y");
        m.insert("children".into(), V::Array(list));
    }
    if !has_boards {
        flags[0] = false
    }
    Ok(sheets)
}
fn chunk(out: &mut Vec<u8>, tag: &[u8], body: &[u8]) {
    out.extend((body.len() as u32).to_be_bytes());
    out.extend(tag);
    out.extend(body);
    let mut crc = flate2::Crc::new();
    crc.update(tag);
    crc.update(body);
    out.extend(crc.sum().to_be_bytes())
}
fn png(w: usize, h: usize, rgb: &[u8]) -> Vec<u8> {
    let mut out = b"\x89PNG\r\n\x1a\n".to_vec();
    let mut head = (w as u32).to_be_bytes().to_vec();
    head.extend((h as u32).to_be_bytes());
    head.extend([8, 2, 0, 0, 0]);
    chunk(&mut out, b"IHDR", &head);
    let mut raw = vec![];
    for row in rgb.chunks_exact(w * 3) {
        raw.push(0);
        raw.extend(row)
    }
    let mut z = vec![120u8, 1];
    let (mut a, mut b) = (1u32, 0u32);
    for (i, part) in raw.chunks(65535).enumerate() {
        let n = part.len() as u16;
        z.push(((i + 1) * 65535 >= raw.len()) as u8);
        z.extend(n.to_le_bytes());
        z.extend((!n).to_le_bytes());
        z.extend(part);
        for &x in part {
            a = (a + x as u32) % 65521;
            b = (b + a) % 65521
        }
    }
    z.extend(((b << 16) | a).to_be_bytes());
    chunk(&mut out, b"IDAT", &z);
    chunk(&mut out, b"IEND", &[]);
    out
}
pub(super) fn raster(
    lines: &[&str],
    id: usize,
    left: f64,
    top: f64,
    line: usize,
) -> Result<(V, V), V> {
    let header = lines
        .iter()
        .find(|l| l.starts_with('[') && l.split_whitespace().count() >= 18)
        .ok_or_else(loss)?;
    let n = header
        .replace(['[', ']'], " ")
        .split_whitespace()
        .map(|x| x.parse::<f64>())
        .collect::<Result<Vec<_>, _>>()
        .map_err(|_| bad())?;
    if n.len() < 18 || n.iter().any(|x| !x.is_finite()) {
        return Err(bad());
    }
    if [10, 11, 13].iter().any(|&i| n[i].fract() != 0.)
        || !lines.contains(&"XI")
        || !lines.contains(&"%%EndData")
    {
        return Err(bad());
    }
    let (w, h, c) = (n[10] as usize, n[11] as usize, n[13] as usize);
    if w == 0 || h == 0 || w > 4096 || h > 4096 || w * h > 500000 {
        return Err(limit());
    }
    if n[12] != 8. || !matches!(c, 1 | 3 | 4) || n[14..18].iter().any(|x| *x != 0.) {
        return Err(loss());
    }
    let mut bytes = vec![];
    let mut hi = None;
    for l in lines
        .iter()
        .skip_while(|l| l.trim() != "XI")
        .skip(1)
        .take_while(|l| !l.starts_with("%%EndData"))
    {
        for ch in l
            .trim_start_matches('%')
            .chars()
            .filter(|x| !x.is_whitespace())
        {
            let v = ch.to_digit(16).ok_or_else(bad)? as u8;
            if let Some(x) = hi.take() {
                bytes.push(x * 16 + v)
            } else {
                hi = Some(v)
            }
        }
    }
    if bytes.len() != w * h * c || hi.is_some() {
        return Err(bad());
    }
    let mut rgb = Vec::with_capacity(w * h * 3);
    for p in bytes.chunks_exact(c) {
        match c {
            1 => rgb.extend([p[0]; 3]),
            3 => rgb.extend(p),
            _ => {
                for v in &p[..3] {
                    rgb.push(((255 - *v) as u16 * (255 - p[3]) as u16 / 255) as u8)
                }
            }
        }
    }
    let bytes = png(w, h, &rgb);
    let key = format!("asset{id}");
    let asset = json!({"id":key,"kind":"image","sha256":format!("{:x}",Sha256::digest(&bytes)),"data":format!("data:image/png;base64,{}",STANDARD.encode(bytes))});
    let mut v = item(
        &format!("image{id}"),
        json!({"type":"image","asset":key,"width":n[8]-n[6],"height":n[9]-n[7],"aspect":"none"}),
        line,
    );
    v["transform"] = json!([
        n[0],
        -n[1],
        -n[2],
        n[3],
        n[4] + n[0] * n[6] + n[2] * n[9] - left,
        top - n[5] - n[1] * n[6] - n[3] * n[9]
    ]);
    Ok((asset, v))
}
