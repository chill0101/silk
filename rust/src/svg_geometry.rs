use regex::Regex;
use serde_json::{json, Value};
use std::sync::LazyLock;
pub type R<T> = Result<T, &'static str>;
pub type Mat = [f64; 6];
pub const BAD: &str = "SHAPE";
const NUMBER: &str = r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?";
static NUMBER_RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(&format!("^{NUMBER}$")).unwrap());
static TOKEN: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(&format!("{NUMBER}|[a-zA-Z]")).unwrap());
static TRANS: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"([a-zA-Z]+)\s*\(([^()]*)\)").unwrap());
pub fn num(t: &str) -> R<f64> {
    let t = t.trim();
    if !NUMBER_RE.is_match(t) {
        return Err(BAD);
    }
    t.parse::<f64>().ok().filter(|x| x.is_finite()).ok_or(BAD)
}
pub fn length(t: &str) -> R<f64> {
    let t = t.trim();
    num(t.strip_suffix("px").unwrap_or(t))
}
fn tokens(s: &str) -> R<Vec<&str>> {
    let mut pos = 0;
    let mut out = vec![];
    for token in TOKEN.find_iter(s) {
        if !s[pos..token.start()]
            .trim_matches([' ', ',', '\t', '\n', '\r'])
            .is_empty()
        {
            return Err(BAD);
        }
        out.push(token.as_str());
        pos = token.end();
    }
    if !s[pos..].trim().is_empty() {
        return Err(BAD);
    }
    Ok(out)
}
pub fn numbers(s: &str) -> R<Vec<f64>> {
    tokens(s)?.into_iter().map(num).collect()
}
pub fn tr(x: f64, y: f64) -> Mat {
    [1., 0., 0., 1., x, y]
}
pub fn mul([a, b, c, d, e, f]: Mat, [g, h, i, j, k, l]: Mat) -> Mat {
    [
        a * g + c * h,
        b * g + d * h,
        a * i + c * j,
        b * i + d * j,
        a * k + c * l + e,
        b * k + d * l + f,
    ]
}
pub fn transform(raw: &str) -> R<Mat> {
    let mut result = tr(0., 0.);
    let mut pos = 0;
    for cap in TRANS.captures_iter(raw) {
        let m = cap.get(0).unwrap();
        if !raw[pos..m.start()]
            .trim_matches([' ', ',', '\t', '\n', '\r'])
            .is_empty()
        {
            return Err(BAD);
        }
        pos = m.end();
        let v = numbers(&cap[2])?;
        let t = match (&cap[1], v.len()) {
            ("matrix", 6) => v.try_into().unwrap(),
            ("translate", 1 | 2) => tr(v[0], *v.get(1).unwrap_or(&0.)),
            ("scale", 1 | 2) => [v[0], 0., 0., v[v.len() - 1], 0., 0.],
            ("rotate", 1 | 3) => {
                let (s, c) = v[0].to_radians().sin_cos();
                let t = [c, s, -s, c, 0., 0.];
                if v.len() == 3 {
                    mul(mul(tr(v[1], v[2]), t), tr(-v[1], -v[2]))
                } else {
                    t
                }
            }
            ("skewX" | "skewY", 1) => {
                let mut t = tr(0., 0.);
                t[if &cap[1] == "skewX" { 2 } else { 1 }] = v[0].to_radians().tan();
                t
            }
            _ => return Err(BAD),
        };
        result = mul(result, t);
    }
    if !raw[pos..].trim().is_empty() {
        return Err(BAD);
    }
    Ok(result)
}
pub fn path(data: &str) -> R<Vec<Value>> {
    let ts = tokens(data)?;
    let mut out = vec![];
    let (mut x, mut y, mut sx, mut sy, mut i) = (0., 0., 0., 0., 0);
    let (mut op, mut last) = (' ', ' ');
    let mut ctrl = (0., 0.);
    while i < ts.len() {
        let first = ts[i].as_bytes()[0] as char;
        if first.is_ascii_alphabetic() {
            op = first;
            i += 1
        }
        let k = op.to_ascii_uppercase();
        if out.is_empty() && k != 'M' {
            return Err(BAD);
        }
        let count = match k {
            'M' | 'L' | 'T' => 2,
            'H' | 'V' => 1,
            'C' => 6,
            'S' | 'Q' => 4,
            'Z' => 0,
            'A' => 7,
            _ => return Err(BAD),
        };
        let mut p = ts
            .get(i..i + count)
            .ok_or(BAD)?
            .iter()
            .map(|t| num(t))
            .collect::<R<Vec<_>>>()?;
        i += count;
        if k == 'A' {
            if p[0] < 0. || p[1] < 0. || !p[3..5].iter().all(|v| *v == 0. || *v == 1.) {
                return Err(BAD);
            }
            if op.is_ascii_lowercase() {
                p[5] += x;
                p[6] += y
            }
        } else if op.is_ascii_lowercase() {
            for (j, v) in p.iter_mut().enumerate() {
                *v += if j % 2 == 1 || k == 'V' { y } else { x }
            }
        }
        let mut kind = k;
        if k == 'Z' {
            op = ' ';
            x = sx;
            y = sy
        } else {
            if k == 'M' {
                sx = p[0];
                sy = p[1];
                op = if op == 'm' { 'l' } else { 'L' }
            }
            if k == 'H' {
                kind = 'L';
                p.push(y)
            }
            if k == 'V' {
                kind = 'L';
                p.insert(0, x)
            }
            if k == 'S' || k == 'T' {
                let reflect = if k == 'S' {
                    matches!(last, 'C' | 'S')
                } else {
                    matches!(last, 'Q' | 'T')
                };
                p.splice(
                    ..0,
                    if reflect {
                        [2. * x - ctrl.0, 2. * y - ctrl.1]
                    } else {
                        [x, y]
                    },
                );
            }
            if k == 'Q' || k == 'T' {
                let (a, b, u, v) = (p[0], p[1], p[2], p[3]);
                ctrl = (a, b);
                kind = 'C';
                p = vec![
                    x + 2. * (a - x) / 3.,
                    y + 2. * (b - y) / 3.,
                    u + 2. * (a - u) / 3.,
                    v + 2. * (b - v) / 3.,
                    u,
                    v,
                ];
            }
            if k == 'C' || k == 'S' {
                kind = 'C';
                ctrl = (p[2], p[3])
            }
            x = p[p.len() - 2];
            y = p[p.len() - 1];
        }
        out.push(json!({"type":kind.to_string(),"points":p}));
        last = k;
        if out.len() > 10000 {
            return Err("LIMIT");
        }
    }
    if out.is_empty() {
        return Err(BAD);
    }
    Ok(out)
}
pub fn ellipse(x: f64, y: f64, u: f64, v: f64) -> R<Vec<Value>> {
    if u.min(v) <= 0. {
        return Err(BAD);
    }
    Ok(vec![
        json!({"type":"M","points":[x+u,y]}),
        json!({"type":"A","points":[u,v,0,1,1,x-u,y]}),
        json!({"type":"A","points":[u,v,0,1,1,x+u,y]}),
        json!({"type":"Z","points":[]}),
    ])
}
