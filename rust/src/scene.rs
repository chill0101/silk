use crate::engine::*;
use serde_json::{json, Value as V};
use std::collections::{HashMap, HashSet};
type Matrix = [f64; 6];
const EPS: f64 = 1e-6;
pub(crate) fn compose([x, y, c, d, e, g]: Matrix, n: &V) -> Matrix {
    let t = &n["transform"];
    let [h, i, j, k, l, m] = std::array::from_fn(|q| f(&t[q]));
    [
        x * h + c * i,
        y * h + d * i,
        x * j + c * k,
        y * j + d * k,
        x * l + c * m + e,
        y * l + d * m + g,
    ]
}
fn extrema(p: f64, q: f64, r: f64, s: f64, out: &mut Vec<f64>) {
    out.extend([p, s]);
    let a = -p + 3. * q - 3. * r + s;
    let b = 2. * (p - 2. * q + r);
    let c = q - p;
    let root = (b * b - 4. * a * c).sqrt();
    for t in if a == 0. {
        [-c / b, 0.]
    } else {
        [(-b + root) / (2. * a), (-b - root) / (2. * a)]
    } {
        if t > 0. && t < 1. {
            let u = 1. - t;
            out.push(u * u * u * p + 3. * u * u * t * q + 3. * u * t * t * r + t * t * t * s)
        }
    }
}
pub(crate) fn bounds(c: &V, [x, y, k, d, e, g]: Matrix, radius: f64) -> Option<[f64; 4]> {
    let pt = |u: f64, v: f64| (x * u + k * v + e, y * u + d * v + g);
    let (mut xs, mut ys) = (vec![], vec![]);
    if c["type"] == "rect" || c["type"] == "image" {
        for u in [0., f(&c["width"])] {
            for v in [0., f(&c["height"])] {
                let (i, j) = pt(u, v);
                xs.push(i);
                ys.push(j)
            }
        }
    } else {
        let mut start = (0., 0.);
        let mut prev = start;
        for cmd in a(&c["commands"]) {
            let t = s(&cmd["type"]);
            let p = a(&cmd["points"]);
            let point = |i: usize| pt(f(&p[i]), f(&p[i + 1]));
            if t == "M" {
                start = point(0);
                prev = start;
                continue;
            }
            let end = if t == "Z" { start } else { point(p.len() - 2) };
            if t == "C" {
                let (q, r) = (point(0), point(2));
                extrema(prev.0, q.0, r.0, end.0, &mut xs);
                extrema(prev.1, q.1, r.1, end.1, &mut ys);
            } else {
                xs.extend([prev.0, end.0]);
                ys.extend([prev.1, end.1])
            }
            prev = end;
        }
    }
    if xs.is_empty() {
        return None;
    }
    let span = |v: Vec<f64>, r: f64| {
        let lo = v.iter().copied().fold(f64::INFINITY, f64::min);
        let hi = v.into_iter().fold(f64::NEG_INFINITY, f64::max);
        (lo - r, hi - lo + 2. * r)
    };
    let (left, w) = span(xs, radius * x.hypot(k));
    let (top, h) = span(ys, radius * y.hypot(d));
    Some([left, top, w, h])
}
fn margin(c: &V, m: Matrix, board: &V, radius: f64) -> Option<f64> {
    let [x, y, w, h] = bounds(c, m, radius)?;
    Some(
        x.min(y)
            .min(f(&board["width"]) - x - w)
            .min(f(&board["height"]) - y - h),
    )
}
fn same(x: &V, y: &V) -> bool {
    if x["type"] != y["type"] || x["name"] != y["name"] {
        return false;
    }
    if x["type"] == "spot" {
        return (f(&x["tint"]) - f(&y["tint"])).abs() <= EPS;
    }
    a(&x["channels"])
        .iter()
        .zip(a(&y["channels"]))
        .all(|(u, v)| (f(u) - f(v)).abs() <= EPS)
}
struct Entry<'a> {
    node: &'a V,
    board: &'a V,
    m: Matrix,
    visible: bool,
}
fn index<'a>(
    nodes: &'a V,
    board: &'a V,
    m: Matrix,
    active: bool,
    map: &mut HashMap<&'a str, Entry<'a>>,
) {
    for n in a(nodes) {
        let t = compose(m, n);
        let visible = n["mask"].is_null()
            && n["clipPath"].is_null()
            && active
            && n["visible"] == true
            && f(&n["opacity"]) > 0.;
        map.insert(
            s(&n["id"]),
            Entry {
                node: n,
                board,
                m: t,
                visible,
            },
        );
        index(&n["content"]["children"], board, t, visible, map);
    }
}
#[derive(Default)]
struct Stats {
    unknown: bool,
    painted: bool,
    bad: bool,
    minimum: Option<f64>,
}
struct Scene<'a> {
    styles: HashMap<&'a str, &'a V>,
    parts: HashMap<&'a str, &'a V>,
    budget: usize,
}
impl Scene<'_> {
    fn spend(&mut self, count: usize) -> Result<(), V> {
        self.budget = self
            .budget
            .checked_sub(count)
            .ok_or_else(|| err("LIMIT", ""))?;
        Ok(())
    }
    fn visit(&mut self, n: &V, t: Matrix, board: &V, r: &V, st: &mut Stats) -> Result<(), V> {
        self.spend(1)?;
        if n["visible"] == false || f(&n["opacity"]) == 0. {
            return Ok(());
        }
        if !n["mask"].is_null() || !n["clipPath"].is_null() {
            st.unknown = true;
            return Ok(());
        }
        let c = &n["content"];
        let kind = s(&c["type"]);
        match kind {
            "group" | "layer" | "instance" => {
                let nodes = if kind == "instance" {
                    self.parts[s(&c["component"])]
                } else {
                    &c["children"]
                };
                for child in a(nodes) {
                    self.visit(child, compose(t, child), board, r, st)?
                }
                return Ok(());
            }
            "image" | "opaque" => {
                st.unknown = true;
                return Ok(());
            }
            "text" if s(&c["value"]).trim().is_empty() => return Ok(()),
            _ => (),
        }
        let style = self.styles[s(&c["style"])];
        if style["fill"].is_null() && style["stroke"].is_null() {
            return Ok(());
        }
        if r["type"] == "palette" {
            for color in [&style["fill"], &style["stroke"]["color"]] {
                if color.is_null() {
                    continue;
                }
                if color["type"] == "gradient" {
                    st.unknown = true;
                    continue;
                }
                let allowed = a(&r["allowed"]);
                self.spend(allowed.len())?;
                st.painted = true;
                st.bad |= !allowed.iter().any(|x| same(x, color));
            }
        } else if kind == "text"
            || a(&c["commands"]).iter().any(|cmd| cmd["type"] == "A")
            || ["join", "cap"]
                .iter()
                .any(|field| style["stroke"][*field].as_str().unwrap_or("round") != "round")
        {
            st.unknown = true
        } else {
            self.spend(a(&c["commands"]).len())?;
            if let Some(v) = margin(
                c,
                t,
                board,
                style["stroke"]["width"].as_f64().unwrap_or(0.) / 2.,
            ) {
                st.minimum = Some(st.minimum.map_or(v, |prev| prev.min(v)));
            }
        }
        Ok(())
    }
}
pub fn report(d: &V, rules: &[V]) -> Reply {
    let mut scene = Scene {
        styles: a(&d["styles"]).iter().map(|v| (s(&v["id"]), v)).collect(),
        parts: a(&d["components"])
            .iter()
            .map(|v| (s(&v["id"]), &v["children"]))
            .collect(),
        budget: 200000,
    };
    let mut nodes = HashMap::new();
    for b in a(&d["artboards"]) {
        index(
            &b["children"],
            b,
            [1., 0., 0., 1., 0., 0.],
            true,
            &mut nodes,
        )
    }
    let mut ids = HashSet::new();
    let mut findings = vec![];
    for (i, r) in rules.iter().enumerate() {
        if !ids.insert(s(&r["id"])) {
            return Err(err("DUPLICATE", &format!("/rules/{i}/id")));
        }
        let root = nodes
            .get(s(&r["target"]))
            .ok_or_else(|| err("REFERENCE", &format!("/rules/{i}/target")))?;
        let mut st = Stats::default();
        if root.visible {
            scene.visit(root.node, root.m, root.board, r, &mut st)?
        }
        let mut item =
            json!({"rule":r["id"],"target":r["target"],"detail":r["type"],"status":"unknown"});
        if st.bad {
            item["status"] = "fail".into()
        } else if !st.unknown {
            if st.painted {
                item["status"] = "pass".into()
            }
            if let Some(v) = st.minimum {
                if v.abs() > 1e7 {
                    return Err(err("LIMIT", ""));
                }
                item["observed"] = v.into();
                item["status"] = if v + EPS >= f(&r["minimum"]) {
                    "pass"
                } else {
                    "fail"
                }
                .into()
            }
        }
        findings.push(item)
    }
    Ok(json!({"findings":findings}))
}
