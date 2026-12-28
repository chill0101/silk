use crate::{engine::*, project::digest};
use serde_json::{json, Value as V};
use std::collections::HashMap;

pub(crate) fn fingerprint(mut item: V) -> V {
    fn normalize(v: &mut V) {
        match v {
            V::Number(n) => *v = json!((n.as_f64().unwrap() * 100000.).round() as i64),
            V::Array(items) => items.iter_mut().for_each(normalize),
            V::Object(obj) => obj.values_mut().for_each(normalize),
            _ => {}
        }
    }
    normalize(&mut item);
    item.sort_all_objects();
    json!(digest(item.to_string().as_bytes()))
}
#[derive(Default)]
struct Library {
    styles: HashMap<String, V>,
    images: HashMap<String, V>,
    masters: HashMap<String, V>,
    ids: HashMap<String, V>,
}
impl Library {
    fn visit(&mut self, n: &V) -> V {
        let c = &n["content"];
        let parts: Vec<_> = a(&c["children"]).iter().map(|x| self.visit(x)).collect();
        let mut value = V::Null;
        if ["effects", "mask", "clipPath"]
            .iter()
            .all(|k| n.get(k).is_none())
        {
            match s(&c["type"]) {
                "layer" | "group" if !parts.is_empty() && !parts.contains(&V::Null) => {
                    value = fingerprint(json!(["group", parts]))
                }
                "instance"
                    if ["values", "overrides"]
                        .iter()
                        .all(|k| c[*k].as_object().is_none_or(|v| v.is_empty())) =>
                {
                    value = self
                        .masters
                        .get(s(&c["component"]))
                        .cloned()
                        .unwrap_or_default()
                }
                "rect" | "path" => {
                    let style = &self.styles[s(&c["style"])];
                    if style["fill"]["type"] != "gradient"
                        && style["stroke"]["color"]["type"] != "gradient"
                    {
                        let mut copy = c.clone();
                        copy.as_object_mut().unwrap().remove("style");
                        value = fingerprint(json!([copy, style]));
                    }
                }
                "image" => {
                    if let Some(hash) = self.images.get(s(&c["asset"])) {
                        let mut copy = c.clone();
                        copy.as_object_mut().unwrap().remove("asset");
                        value = fingerprint(json!([copy, hash]));
                    }
                }
                _ => {}
            }
        }
        self.ids.insert(s(&n["id"]).into(), value.clone());
        if value.is_null() {
            value
        } else {
            fingerprint(json!([value, n["transform"], n["opacity"], n["visible"]]))
        }
    }
}
fn library(d: &V) -> Library {
    let mut lib = Library::default();
    for style in a(&d["styles"]) {
        let mut item = style.clone();
        item.as_object_mut().unwrap().remove("id");
        lib.styles.insert(s(&style["id"]).into(), item);
    }
    for asset in a(&d["assets"]) {
        if asset.get("data").is_some() {
            lib.images
                .insert(s(&asset["id"]).into(), asset["sha256"].clone());
        }
    }
    for master in a(&d["components"]) {
        let parts: Vec<_> = a(&master["children"])
            .iter()
            .map(|x| lib.visit(x))
            .collect();
        if !parts.is_empty() && !parts.contains(&V::Null) {
            lib.masters.insert(
                s(&master["id"]).into(),
                fingerprint(json!(["group", parts])),
            );
        }
    }
    lib
}
pub(crate) fn masters(d: &V) -> HashMap<String, V> {
    library(d).masters
}
pub fn annotate(d: &V, rows: &mut [V], bindings: &HashMap<&str, &V>) {
    let mut lib = library(d);
    for board in a(&d["artboards"]) {
        for n in a(&board["children"]) {
            lib.visit(n);
        }
    }
    for row in rows {
        let [x, y, c, e] = std::array::from_fn(|i| f(&row["matrix"][i]));
        let scale = x.hypot(y).max(c.hypot(e));
        let deformed = scale == 0.
            || x * e - y * c <= 0.
            || (x - e).abs() > scale * 1e-6
            || (y + c).abs() > scale * 1e-6;
        let key = s(&row["id"]);
        let signature = &lib.ids[key];
        let binding = bindings.get(key).copied().unwrap_or(&V::Null);
        if binding.get("fingerprint").is_some()
            && (binding["fingerprint"] != *signature || deformed)
        {
            row["verification"] = json!("candidate")
        }
        row["fingerprint"] = signature.clone();
        row["deformed"] = json!(deformed);
    }
}
pub fn identify(b: &V) -> Reply {
    let rows = crate::measure::measure(b)?;
    let mut matches = vec![];
    let mut bindings = vec![];
    for row in &rows {
        let candidates: Vec<_> = a(&b["library"])
            .iter()
            .filter(|m| m["fingerprint"] == row["fingerprint"])
            .collect();
        if candidates.is_empty() {
            continue;
        }
        let verified = candidates.len() == 1 && row["deformed"] != true && row["uncertain"] != true;
        let m = candidates[0];
        bindings.push(json!({"node":row["id"],"component":m["id"],"fingerprint":m["fingerprint"],"role":m["role"],"verification":if verified{"confirmed"}else{"candidate"},"evidence":"fingerprint","variant":m["variant"].as_str().map(String::from).unwrap_or_else(||m["version"].to_string())}));
        matches.push(json!({"node":row["id"],"candidates":candidates.iter().map(|m|&m["id"]).collect::<Vec<_>>(),"deformed":row["deformed"],"visible":row["visible"]}));
    }
    let partial = !a(&b["document"]["losses"]).is_empty()
        || rows
            .iter()
            .any(|n| matches!(s(&n["type"]), "image" | "opaque"));
    Ok(
        json!({"matches":matches,"semantics":{"inventory":if partial{"partial"}else{"complete"},"bindings":bindings}}),
    )
}
