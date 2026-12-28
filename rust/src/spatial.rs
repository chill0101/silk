//! Per-artboard bounding hierarchy and intersections of simple linear contours.
use crate::{
    engine::{a, err, f, s},
    measure::rect,
};
use serde_json::Value as V;
use std::{cell::Cell, collections::HashMap, rc::Rc};
type Point = [f64; 2];
type Box2 = [f64; 4];
type Poly = Rc<Vec<Point>>;
type Result<T> = std::result::Result<T, V>;
pub fn gap([x, y, w, h]: Box2, [i, j, k, l]: Box2) -> f64 {
    (i - x - w)
        .max(x - i - k)
        .max(0.)
        .hypot((j - y - h).max(y - j - l).max(0.))
}
pub fn overlap([x, y, w, h]: Box2, [i, j, k, l]: Box2) -> f64 {
    ((x + w).min(i + k) - x.max(i)).max(0.) * ((y + h).min(j + l) - y.max(j)).max(0.)
}
pub fn rectangle([x, y, w, h]: Box2) -> Option<Vec<Point>> {
    (w > 0. && h > 0.).then(|| vec![[x, y], [x + w, y], [x + w, y + h], [x, y + h]])
}
fn cross(a: Point, b: Point, c: Point) -> f64 {
    (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
}
fn touch(a: Point, b: Point, c: Point, d: Point) -> bool {
    if (0..2).any(|i| a[i].max(b[i]) < c[i].min(d[i]) || c[i].max(d[i]) < a[i].min(b[i])) {
        return false;
    }
    cross(a, b, c) * cross(a, b, d) <= 0. && cross(c, d, a) * cross(c, d, b) <= 0.
}
fn edges(p: &[Point]) -> impl Iterator<Item = (Point, Point)> + '_ {
    p.iter().copied().zip(p.iter().copied().cycle().skip(1))
}
pub fn area(p: &[Point]) -> f64 {
    edges(p).map(|(a, b)| cross(p[0], a, b)).sum::<f64>().abs() / 2.
}
fn point_gap(p: Point, a: Point, b: Point) -> f64 {
    let (dx, dy) = (b[0] - a[0], b[1] - a[1]);
    let t = (((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)).clamp(0., 1.);
    (p[0] - a[0] - t * dx).hypot(p[1] - a[1] - t * dy)
}
fn inside(p: Point, q: &[Point]) -> bool {
    edges(q)
        .filter(|&(a, b)| (a[1] > p[1]) != (b[1] > p[1]) && (cross(a, b, p) > 0.) == (b[1] > a[1]))
        .count()
        % 2
        == 1
}
fn distance(p: &[Point], q: &[Point]) -> f64 {
    if inside(p[0], q) || inside(q[0], p) {
        return 0.;
    }
    let mut best = f64::INFINITY;
    for (a, b) in edges(p) {
        for (c, d) in edges(q) {
            if touch(a, b, c, d) {
                return 0.;
            }
            best = best
                .min(point_gap(a, c, d))
                .min(point_gap(b, c, d))
                .min(point_gap(c, a, b))
                .min(point_gap(d, a, b));
        }
    }
    best
}
fn slices(p: &[Point], x: f64) -> Vec<f64> {
    let mut values: Vec<_> = edges(p)
        .filter(|(a, b)| a[0].min(b[0]) < x && x < a[0].max(b[0]))
        .map(|(a, b)| a[1] + (x - a[0]) * (b[1] - a[1]) / (b[0] - a[0]))
        .collect();
    values.sort_by(f64::total_cmp);
    values
}
fn spend(budget: &Cell<usize>, n: usize) -> Result<()> {
    budget.set(
        budget
            .get()
            .checked_sub(n)
            .ok_or_else(|| err("LIMIT", "/geometry"))?,
    );
    Ok(())
}
pub fn intersection(p: &[Point], q: &[Point], budget: &Cell<usize>) -> Result<f64> {
    // Interval length varies linearly between consecutive vertices and crossings.
    let mut cuts: Vec<_> = p.iter().chain(q).map(|v| v[0]).collect();
    for (a, b) in edges(p) {
        for (c, d) in edges(q) {
            if touch(a, b, c, d) {
                let (u, v) = (cross(c, d, a), cross(c, d, b));
                if u != v {
                    cuts.push(a[0] + (b[0] - a[0]) * u / (u - v))
                }
            }
        }
    }
    cuts.sort_by(f64::total_cmp);
    cuts.dedup();
    spend(budget, cuts.len() * (p.len() + q.len()))?;
    let mut total = 0.;
    for pair in cuts.windows(2) {
        let (lo, hi) = (pair[0], pair[1]);
        let x = lo + (hi - lo) / 2.;
        if !(lo < x && x < hi) {
            continue;
        }
        let (a, b) = (slices(p, x), slices(q, x));
        let (mut i, mut j) = (0, 0);
        while i + 1 < a.len() && j + 1 < b.len() {
            total += (hi - lo) * (a[i + 1].min(b[j + 1]) - a[i].max(b[j])).max(0.);
            if a[i + 1] < b[j + 1] {
                i += 2
            } else {
                j += 2
            }
        }
    }
    Ok(total)
}
pub struct Shapes<'a> {
    parts: HashMap<&'a str, &'a V>,
    styles: HashMap<&'a str, &'a V>,
    cache: HashMap<(String, bool, u64, u64), Option<Poly>>,
    pub budget: Cell<usize>,
}
impl<'a> Shapes<'a> {
    pub fn new(doc: &'a V) -> Self {
        Self {
            parts: crate::pipeline::nodes(doc)
                .into_iter()
                .map(|n| (s(&n["id"]), &n["content"]))
                .collect(),
            styles: a(&doc["styles"]).iter().map(|v| (s(&v["id"]), v)).collect(),
            cache: HashMap::new(),
            budget: Cell::new(4_000_000),
        }
    }
    pub fn polygon(&mut self, row: &V, field: &str, scale: [f64; 2]) -> Result<Option<Poly>> {
        let key = (
            s(&row["id"]).to_owned(),
            field == "box",
            scale[0].to_bits(),
            scale[1].to_bits(),
        );
        if let Some(v) = self.cache.get(&key) {
            return Ok(v.clone());
        }
        let v = self.read(row, field, scale)?;
        self.cache.insert(key, v.clone());
        Ok(v)
    }
    fn read(&self, row: &V, field: &str, [sx, sy]: [f64; 2]) -> Result<Option<Poly>> {
        let Some(c) = self.parts.get(s(&row["id"])) else {
            return Ok(None);
        };
        let style = self.styles.get(c["style"].as_str().unwrap_or(""));
        if field == "box"
            && (row["solidFill"] != true
                || row["visible"] != true
                || style.is_some_and(|v| !v["stroke"].is_null()))
        {
            return Ok(None);
        }
        let points = match s(&c["type"]) {
            "rect"
                if ["rx", "ry"]
                    .iter()
                    .all(|k| c[*k].as_f64().unwrap_or(0.) == 0.) =>
            {
                rectangle([0., 0., f(&c["width"]), f(&c["height"])]).unwrap_or_default()
            }
            "path" => {
                let cmds = a(&c["commands"]);
                if !(4..=130).contains(&cmds.len())
                    || cmds[0]["type"] != "M"
                    || cmds.last().unwrap()["type"] != "Z"
                    || cmds[1..cmds.len() - 1].iter().any(|v| v["type"] != "L")
                {
                    return Ok(None);
                }
                let mut v: Vec<_> = cmds[..cmds.len() - 1]
                    .iter()
                    .map(|z| [f(&z["points"][0]), f(&z["points"][1])])
                    .collect();
                if v.first() == v.last() {
                    v.pop();
                }
                v
            }
            _ => return Ok(None),
        };
        if !(3..=128).contains(&points.len()) {
            return Ok(None);
        }
        let [a, b, c, d, e, g] = std::array::from_fn(|i| f(&row["matrix"][i]));
        let p: Vec<_> = points
            .into_iter()
            .map(|[x, y]| [(a * x + c * y + e) / sx, (b * x + d * y + g) / sy])
            .collect();
        if p.iter().flatten().any(|x| !x.is_finite() || x.abs() > 1e9) || area(&p) < 1e-9 {
            return Ok(None);
        }
        spend(&self.budget, p.len() * p.len())?;
        let n = p.len();
        for (i, (a, b)) in edges(&p).enumerate() {
            let c = p[(i + 2) % n];
            if (a[0] - b[0]).hypot(a[1] - b[1]) < 1e-12
                || (cross(a, b, c) == 0.
                    && (a[0] - b[0]) * (c[0] - b[0]) + (a[1] - b[1]) * (c[1] - b[1]) > 0.)
            {
                return Ok(None);
            }
            for j in i + 2..n {
                if !(i == 0 && j == n - 1) && touch(a, b, p[j], p[(j + 1) % n]) {
                    return Ok(None);
                }
            }
        }
        Ok(Some(Rc::new(p)))
    }
}
struct Item {
    bounds: Box2,
    id: String,
    poly: Option<Poly>,
}
struct Tree {
    bounds: Box2,
    items: Vec<Item>,
    kids: Vec<Tree>,
}
impl Tree {
    fn build(mut items: Vec<Item>) -> Self {
        let mut bounds = [0.; 4];
        for i in 0..2 {
            bounds[i] = items
                .iter()
                .map(|t| t.bounds[i])
                .fold(f64::INFINITY, f64::min);
            bounds[i + 2] = items
                .iter()
                .map(|t| t.bounds[i] + t.bounds[i + 2])
                .fold(f64::NEG_INFINITY, f64::max)
                - bounds[i];
        }
        let mut kids = vec![];
        if items.len() > 8 {
            let k = usize::from(bounds[3] > bounds[2]);
            let center = |item: &Item| item.bounds[k] + item.bounds[k + 2] / 2.;
            items.sort_by(|a, b| center(a).total_cmp(&center(b)));
            let right = items.split_off(items.len() / 2);
            kids.push(Self::build(std::mem::take(&mut items)));
            kids.push(Self::build(right));
        }
        Self {
            bounds,
            items,
            kids,
        }
    }
    fn visit(&self, q: &mut Query) -> Result<()> {
        spend(q.budget, 1)?;
        if q.found
            && if q.nearest {
                gap(q.bounds, self.bounds) >= q.best
            } else {
                overlap(q.bounds, self.bounds) <= q.best
            }
        {
            return Ok(());
        }
        for t in &self.items {
            if t.id == q.id {
                continue;
            }
            spend(q.budget, 1)?;
            let mut v = if q.nearest {
                gap(q.bounds, t.bounds)
            } else {
                overlap(q.bounds, t.bounds)
            };
            if let (Some(p), Some(other)) = (q.poly, &t.poly) {
                if if q.nearest { v < q.best } else { v > q.best } {
                    spend(q.budget, p.len() * other.len())?;
                    v = if q.nearest {
                        distance(p, other)
                    } else {
                        intersection(p, other, q.budget)?
                    };
                }
            }
            q.best = if q.nearest {
                q.best.min(v)
            } else {
                q.best.max(v)
            };
            q.found = true;
        }
        if self.kids.len() == 2 {
            let k = usize::from(
                gap(q.bounds, self.kids[1].bounds) < gap(q.bounds, self.kids[0].bounds),
            );
            self.kids[k].visit(q)?;
            self.kids[1 - k].visit(q)?;
        }
        Ok(())
    }
}
struct Query<'a> {
    id: &'a str,
    bounds: Box2,
    poly: Option<&'a Poly>,
    nearest: bool,
    best: f64,
    found: bool,
    budget: &'a Cell<usize>,
}
pub struct Index {
    boards: HashMap<String, Tree>,
}
impl Index {
    pub fn new<'a>(
        rows: impl Iterator<Item = &'a V>,
        field: &str,
        outline: bool,
        scale: impl Fn(&V) -> [f64; 2],
        shapes: &mut Shapes,
    ) -> Result<Self> {
        let mut grouped: HashMap<&str, Vec<&V>> = HashMap::new();
        for row in rows {
            grouped.entry(s(&row["artboard"])).or_default().push(row);
        }
        let mut boards = HashMap::new();
        'board: for (key, group) in grouped {
            let [sx, sy] = scale(group[0]);
            let mut items = vec![];
            for row in group {
                let Some([x, y, w, h]) =
                    rect(&row[field]).filter(|_| field != "box" || row["uncertain"] != true)
                else {
                    continue 'board;
                };
                let poly = if outline {
                    let Some(p) = shapes.polygon(row, field, [sx, sy])? else {
                        continue 'board;
                    };
                    Some(p)
                } else {
                    None
                };
                items.push(Item {
                    bounds: [x / sx, y / sy, w / sx, h / sy],
                    id: s(&row["id"]).to_owned(),
                    poly,
                })
            }
            boards.insert(key.to_string(), Tree::build(items));
        }
        Ok(Self { boards })
    }
    pub fn query(
        &self,
        row: &V,
        bounds: Box2,
        poly: Option<&Poly>,
        kind: &str,
        budget: &Cell<usize>,
    ) -> Result<Option<f64>> {
        let Some(root) = self.boards.get(s(&row["artboard"])) else {
            return Ok(None);
        };
        let nearest = kind == "minDistance";
        let mut q = Query {
            id: s(&row["id"]),
            bounds,
            poly,
            nearest,
            best: if nearest { f64::INFINITY } else { 0. },
            found: false,
            budget,
        };
        root.visit(&mut q)?;
        Ok(q.found.then_some(q.best))
    }
}
