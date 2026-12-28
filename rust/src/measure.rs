use crate::{
    engine::*,
    scene::{bounds, compose},
};
use serde_json::{json, Value as V};
use std::collections::HashMap;
type M = [f64; 6];
pub fn rect(v: &V) -> Option<[f64; 4]> {
    if a(v).len() != 4 {
        return None;
    }
    Some(std::array::from_fn(|i| f(&v[i])))
}
fn union(kids: &[V], key: &str, visible: bool) -> V {
    let mut out: Option<[f64; 4]> = None;
    for kid in kids {
        if visible && kid["visible"] != true {
            continue;
        }
        let Some([x, y, w, h]) = rect(&kid[key]) else {
            return V::Null;
        };
        out = Some(if let Some([l, t, r, b]) = out {
            [l.min(x), t.min(y), r.max(x + w), b.max(y + h)]
        } else {
            [x, y, x + w, y + h]
        });
    }
    json!(out.map(|[x, y, r, b]| [x, y, r - x, b - y]))
}
fn butt_segments(c: &V, [a1, b, k, d, e, g]: M, radius: f64) -> Option<V> {
    let cmds = a(&c["commands"]);
    if cmds.is_empty() || cmds.len() % 2 != 0 {
        return None;
    }
    let mut pts = vec![];
    for pair in cmds.chunks_exact(2) {
        if pair[0]["type"] != "M" || pair[1]["type"] != "L" {
            return None;
        }
        let p = &pair[0]["points"];
        let q = &pair[1]["points"];
        let (x, y, u, v) = (f(&p[0]), f(&p[1]), f(&q[0]), f(&q[1]));
        let len = (u - x).hypot(v - y);
        if len == 0. {
            return None;
        }
        for sign in [-1., 1.] {
            for (j, l) in [(x, y), (u, v)] {
                let (j, l) = (
                    j + sign * (y - v) * radius / len,
                    l + sign * (u - x) * radius / len,
                );
                pts.push(json!({"box":[a1*j+k*l+e,b*j+d*l+g,0.,0.]}));
            }
        }
    }
    Some(union(&pts, "box", false))
}
struct Index<'a> {
    styles: HashMap<&'a str, &'a V>,
    parts: HashMap<&'a str, &'a V>,
    bindings: HashMap<&'a str, &'a V>,
    rows: Vec<V>,
    budget: usize,
}
#[derive(Clone)]
struct State {
    parent: M,
    opacity: f64,
    locked: bool,
    clipped: bool,
    layer: V,
    ancestors: Vec<V>,
    record: bool,
}
impl Index<'_> {
    fn visit(&mut self, n: &V, board: &V, state: &State) -> Reply {
        if self.budget == 0 || state.ancestors.len() > 96 {
            return Err(err("LIMIT", ""));
        }
        self.budget -= 1;
        let key = s(&n["id"]);
        let c = &n["content"];
        let kind = s(&c["type"]);
        let m = compose(state.parent, n);
        let opacity = if n["visible"] == true {
            state.opacity * f(&n["opacity"])
        } else {
            0.
        };
        let locked = state.locked || n["locked"] == true;
        let mut clipped = state.clipped
            || ["mask", "clipPath", "effects"]
                .iter()
                .any(|k| n.get(k).is_some());
        let layer = if kind == "layer" {
            n["id"].clone()
        } else {
            state.layer.clone()
        };
        let style = self
            .styles
            .get(c["style"].as_str().unwrap_or(""))
            .copied()
            .unwrap_or(&V::Null);
        let stroke = &style["stroke"];
        let mut colors = vec![];
        for color in [&style["fill"], &stroke["color"]] {
            if !color.is_null() {
                colors.push(if color["type"] == "srgb" {
                    V::String(format!(
                        "#{}",
                        a(&color["channels"])
                            .iter()
                            .map(|x| format!("{:02X}", (f(x) * 255.).round() as u8))
                            .collect::<String>()
                    ))
                } else {
                    V::Null
                });
            }
        }
        let (mut geom, mut bbox) = (V::Null, V::Null);
        let mut painted = opacity > 0.;
        if matches!(kind, "group" | "layer" | "instance") {
            let mut ancestors = state.ancestors.clone();
            ancestors.push(json!(key));
            let child = State {
                parent: m,
                opacity,
                locked,
                clipped,
                layer: layer.clone(),
                ancestors,
                record: state.record && kind != "instance",
            };
            let children = if kind == "instance" {
                &self.parts[s(&c["component"])]["children"]
            } else {
                &c["children"]
            };
            let kids = a(children)
                .iter()
                .map(|k| self.visit(k, board, &child))
                .collect::<Result<Vec<_>, _>>()?;
            geom = union(&kids, "geometry", false);
            painted = kids.iter().any(|k| k["visible"] == true);
            bbox = union(&kids, "box", painted);
            clipped |= kids.iter().any(|k| k["uncertain"] == true) || !c["overrides"].is_null();
            colors = kids
                .iter()
                .flat_map(|k| a(&k["colors"]).iter().cloned())
                .collect();
        } else if matches!(kind, "path" | "rect" | "image")
            && !a(&c["commands"]).iter().any(|cmd| cmd["type"] == "A")
        {
            geom = json!(bounds(c, m, 0.));
            bbox = json!(bounds(c, m, stroke["width"].as_f64().unwrap_or(0.) / 2.));
            if kind != "image" {
                painted &= !colors.is_empty()
            }
            if let Some(exact) = (stroke["cap"] == "butt")
                .then(|| butt_segments(c, m, f(&stroke["width"]) / 2.))
                .flatten()
            {
                bbox = exact
            } else {
                clipped |= ["join", "cap"]
                    .iter()
                    .any(|k| stroke[*k].as_str().unwrap_or("round") != "round");
            }
        }
        let bind = self.bindings.get(key).copied().unwrap_or(&V::Null);
        let color_spaces: Vec<_> = [&style["fill"], &stroke["color"]]
            .into_iter()
            .filter(|v| !v.is_null())
            .map(|v| &v["type"])
            .collect();
        let row = json!({"id":key,"name":n["name"],"type":kind,"artboard":board["id"],"size":[board["width"],board["height"]],"layer":layer,"ancestors":state.ancestors,"box":bbox,"geometry":geom,"angle":m[1].atan2(m[0]).to_degrees(),"transform":n["transform"],"matrix":m,"parent":state.parent,"locked":locked,"opacity":opacity,"visible":painted,"uncertain":clipped||bbox.is_null(),"colors":colors,"solidFill":!style["fill"].is_null()&&style["fillOpacity"].as_f64().unwrap_or(1.)==1.&&opacity==1.&& !clipped,"family":c["family"],"fontSize":c["fontSize"],"fontWeight":c["typography"]["weight"],"leading":c["typography"]["leading"],"overflow":c["overflow"],"characters":c["value"].as_str().map(|v|v.chars().count()),"colorSpaces":color_spaces,"role":bind["role"],"component":bind.get("component").unwrap_or(&c["component"]),"variant":bind["variant"],"verification":bind["verification"],"evidence":bind["evidence"]});
        if state.record {
            self.rows.push(row.clone());
        }
        Ok(row)
    }
}
fn index<'a>(items: &'a V, key: &str) -> HashMap<&'a str, &'a V> {
    a(items).iter().map(|n| (s(&n[key]), n)).collect()
}
pub fn measure(b: &V) -> Result<Vec<V>, V> {
    let d = &b["document"];
    let bindings = index(&b["semantics"]["bindings"], "node");
    if bindings.len() != a(&b["semantics"]["bindings"]).len() {
        return Err(err("DUPLICATE", "/semantics"));
    }
    let mut idx = Index {
        styles: index(&d["styles"], "id"),
        parts: index(&d["components"], "id"),
        bindings,
        rows: vec![],
        budget: 100000,
    };
    let root = State {
        parent: [1., 0., 0., 1., 0., 0.],
        opacity: 1.,
        locked: false,
        clipped: false,
        layer: V::Null,
        ancestors: vec![],
        record: true,
    };
    for board in a(&d["artboards"]) {
        for n in a(&board["children"]) {
            idx.visit(n, board, &root)?;
        }
    }
    crate::identity::annotate(d, &mut idx.rows, &idx.bindings);
    Ok(idx.rows)
}
