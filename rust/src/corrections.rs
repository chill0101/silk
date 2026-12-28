//! Verified component swaps, geometric frame coverage and bounded structural diffs.
use crate::{
    engine::*,
    identity::{fingerprint, masters},
    pipeline::nodes,
};
use serde_json::{json, Value as V};
use std::collections::{HashMap, HashSet};

fn bounds(n: &V) -> Option<bool> {
    let frame = &n["frame"];
    let kids = a(&n["content"]["children"]);
    if !frame.is_object()
        || kids.len() != 1
        || kids[0]["visible"] != true
        || f(&kids[0]["opacity"]) == 0.
    {
        return None;
    }
    let [aa, b, c, d, tx, ty] = std::array::from_fn(|i| f(&kids[0]["transform"][i]));
    let det = aa * d - b * c;
    if det.abs() < 1e-12 {
        return None;
    }
    for x in [0., f(&frame["width"])] {
        for y in [0., f(&frame["height"])] {
            let u = ((x - tx) * d - (y - ty) * c) / det;
            let v = ((y - ty) * aa - (x - tx) * b) / det;
            if u < -1e-6
                || v < -1e-6
                || u > f(&frame["sourceWidth"]) + 1e-6
                || v > f(&frame["sourceHeight"]) + 1e-6
            {
                return Some(false);
            }
        }
    }
    Some(true)
}
fn index(d: &V) -> HashMap<&str, &V> {
    nodes(d).into_iter().map(|n| (s(&n["id"]), n)).collect()
}
pub struct Resources<'a> {
    items: HashMap<&'a str, &'a V>,
    blocked: HashSet<String>,
    masters: HashMap<&'a str, V>,
}
impl<'a> Resources<'a> {
    pub fn new(d: &'a V) -> Self {
        let hashes = masters(d);
        let masters = a(&d["components"])
            .iter()
            .filter_map(|m| {
                let id = s(&m["id"]);
                hashes.get(id).map(|hash| {
                    (
                        id,
                        json!({"id":id,"version":m["version"],"fingerprint":hash}),
                    )
                })
            })
            .collect();
        Self {
            items: index(d),
            blocked: protected(d),
            masters,
        }
    }
    pub fn test(&self, r: &V, row: &V, proposals: &mut Vec<V>) -> (&'static str, V) {
        let key = s(&row["id"]);
        let n = self.items[key];
        let (ok, value, ops) = if r["check"] == "frameBounds" {
            let Some(value) = bounds(n).filter(|_| row["visible"] == true) else {
                return ("unknown", V::Null);
            };
            (
                value,
                json!(value),
                vec![json!({"type":"fitFrame","target":key})],
            )
        } else {
            let Some(value) = n["content"]["component"]
                .as_str()
                .and_then(|id| self.masters.get(id))
            else {
                return ("unknown", V::Null);
            };
            if value["fingerprint"] != row["fingerprint"]
                || row["deformed"] == true
                || row["uncertain"] == true
            {
                return ("unknown", V::Null);
            }
            let mut swaps = HashSet::new();
            let mut ops = vec![];
            for spec in a(&r["allowed"]) {
                let id = s(&spec["id"]);
                if self.masters.get(id) == Some(spec) && swaps.insert(id) {
                    ops.push(json!({"type":"swapComponent","target":key,"component":id}));
                }
            }
            (a(&r["allowed"]).contains(value), value.clone(), ops)
        };
        if !ok && r.get("proposal").is_some() && !self.blocked.contains(key) {
            let finding = format!("{}/{}", s(&r["id"]), key);
            for (i, op) in ops.iter().enumerate() {
                let id = if i == 0 {
                    finding.clone()
                } else {
                    format!("{finding}/option{}", i + 1)
                };
                proposals.push(json!({"id":id,"findingId":finding,"target":key,"type":op["type"],"operations":[op],"requiresApproval":true}));
            }
        }
        (if ok { "pass" } else { "fail" }, value)
    }
}
pub fn differences(before: &V, after: &V, ops: &[&V]) -> V {
    let (old, new) = (index(before), index(after));
    let mut out = vec![];
    let mut record = |key: &str, field: &str, left: &V, right: &V| {
        if left != right {
            out.push(json!({"target":key,"field":field,"before":left,"after":right}))
        }
    };
    for op in ops {
        let key = s(&op["target"]);
        let (x, y) = (old[key], new[key]);
        match s(&op["type"]) {
            "fitFrame" => {
                record(key, "frame", &x["frame"], &y["frame"]);
                let child = s(&x["content"]["children"][0]["id"]);
                record(
                    child,
                    "transform",
                    &old[child]["transform"],
                    &new[child]["transform"],
                );
            }
            "setTransform" => record(key, "transform", &x["transform"], &y["transform"]),
            "setText" => {
                let info = |n: &V| {
                    let v = &n["content"]["value"];
                    json!({"characters":s(v).chars().count(),"digest":fingerprint(v.clone())})
                };
                record(key, "content.value", &info(x), &info(y));
            }
            action => {
                let field = if action == "swapComponent" {
                    "component"
                } else {
                    "style"
                };
                record(
                    key,
                    &format!("content.{field}"),
                    &x["content"][field],
                    &y["content"][field],
                );
            }
        }
    }
    V::Array(out)
}
