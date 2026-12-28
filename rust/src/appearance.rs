use crate::engine::*;
use serde_json::Value as V;
use std::collections::BTreeMap;

fn gather<'a>(list: &'a V, root: &str, locked: bool, out: &mut Vec<(&'a V, String, bool)>) {
    for (i, n) in a(list).iter().enumerate() {
        let lock = locked || n["locked"] == true;
        let path = format!("{root}/{i}");
        gather(
            &n["content"]["children"],
            &format!("{path}/content/children"),
            lock,
            out,
        );
        out.push((n, path, lock));
    }
}
pub fn change_many(d: &mut V, op: &V) -> Result<Vec<String>, V> {
    let target = s(&op["target"]);
    if op["type"] == "setMasterStyle" {
        for part in d["components"].as_array_mut().unwrap() {
            let mut ns = vec![];
            gather(&part["children"], "/children", false, &mut ns);
            if let Some((n, path, locked)) = ns.into_iter().find(|(n, _, _)| n["id"] == target) {
                if locked {
                    return Err(err("LOCKED", ""));
                }
                if !n["content"]["style"].is_string() {
                    return Err(err("OPERATION", ""));
                }
                part.pointer_mut(&path).unwrap()["content"]["style"] = op["style"].clone();
                part["version"] = (f(&part["version"]) as u64 + 1).into();
                return Ok(vec![target.to_owned()]);
            }
        }
        return Err(err("REFERENCE", ""));
    }
    let mut slots: BTreeMap<(usize, usize), Vec<String>> = BTreeMap::new();
    for (i, b) in a(&d["artboards"]).iter().enumerate() {
        let mut ns = vec![];
        gather(
            &b["children"],
            &format!("/artboards/{i}/children"),
            false,
            &mut ns,
        );
        for (n, path, locked) in ns {
            let c = &n["content"];
            if c["story"] != target {
                continue;
            }
            if locked {
                return Err(err("LOCKED", ""));
            }
            slots
                .entry((
                    c["frame"].as_u64().unwrap_or(0) as usize,
                    c["offset"].as_u64().unwrap_or(0) as usize,
                ))
                .or_default()
                .push(path);
        }
    }
    if slots.is_empty() {
        return Err(err("REFERENCE", ""));
    }
    let mut changed = vec![];
    let mut rest = s(&op["value"]);
    let count = slots.len();
    for (i, items) in slots.into_values().enumerate() {
        let c = &d.pointer(&items[0]).unwrap()["content"];
        let cap = c["capacity"]
            .as_u64()
            .map(|n| n as usize)
            .unwrap_or_else(|| s(&c["value"]).chars().count());
        let last = i + 1 == count;
        let mut take = rest.len();
        if !last {
            let end = rest
                .char_indices()
                .nth(cap)
                .map(|t| t.0)
                .unwrap_or(rest.len());
            let line = &rest[..end];
            if let Some(n) = line.find('\n') {
                take = n + 1
            } else if end < rest.len() && matches!(rest.as_bytes()[end], b' ' | b'\t' | b'\n') {
                take = end + 1
            } else if end < rest.len() {
                take = line.rfind([' ', '\t']).map(|n| n + 1).unwrap_or(0)
            }
        }
        for path in items {
            let n = d.pointer_mut(&path).unwrap();
            n["content"]["value"] = rest[..take].into();
            n["content"]["capacity"] = cap.into();
            n["content"]["overflow"] = (last && rest[..take].chars().count() > cap).into();
            changed.push(s(&n["id"]).to_owned());
        }
        rest = &rest[take..];
    }
    Ok(changed)
}
pub fn typography(c: &V) -> String {
    let t = &c["typography"];
    let mut attrs = String::new();
    if t["weight"].is_number() {
        attrs += &format!(" font-weight=\"{}\"", f(&t["weight"]))
    }
    if t["direction"].is_string() {
        attrs += &format!(" direction=\"{}\"", s(&t["direction"]))
    }
    if t["italic"] == true {
        attrs += " font-style=\"italic\""
    }
    if t["tracking"].is_number() {
        attrs += &format!(
            " letter-spacing=\"{}\"",
            f(&t["tracking"]) * f(&c["fontSize"]) / 1000.
        )
    }
    if t["baselineShift"].is_number() {
        attrs += &format!(" dy=\"{}\"", -f(&t["baselineShift"]))
    }
    if t["ligatures"] == false {
        attrs += " font-variant-ligatures=\"none\""
    }
    attrs
}
pub fn filters(n: &V) -> String {
    let mut body = String::new();
    for fx in a(&n["effects"]) {
        let blur = format!("<feGaussianBlur stdDeviation=\"{}\"/>", f(&fx["radius"]));
        if fx["type"] == "blur" {
            body += &blur;
            continue;
        }
        body += "<feOffset dx=\"0\" dy=\"0\" result=\"base\"/>";
        body += &blur;
        if fx["type"] == "feather" {
            body += "<feComposite in2=\"base\" operator=\"in\"/>";
            continue;
        }
        let color = fx["color"].as_str().unwrap_or("#000000");
        let opacity = fx["opacity"].as_f64().unwrap_or(1.);
        body += &format!(
            r#"<feOffset dx="{}" dy="{}" result="shadow"/><feFlood flood-color="{color}" flood-opacity="{opacity}"/><feComposite in2="shadow" operator="in"/><feMerge><feMergeNode/><feMergeNode in="base"/></feMerge>"#,
            fx["dx"].as_f64().unwrap_or(0.),
            fx["dy"].as_f64().unwrap_or(0.)
        );
    }
    format!(
        r#"<filter id="fx:{}" x="-100%" y="-100%" width="300%" height="300%" color-interpolation-filters="sRGB">{body}</filter>"#,
        s(&n["id"])
    )
}
