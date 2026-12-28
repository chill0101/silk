use crate::{scene, validate, SCHEMA};
use serde_json::{json, Value as V};
use std::{collections::HashSet, sync::OnceLock};
pub type Reply = Result<V, V>;
pub fn err(code: &str, p: &str) -> V {
    json!({"code":code,"pointer":p,"message":code})
}
pub fn s(v: &V) -> &str {
    v.as_str().unwrap()
}
pub fn a(v: &V) -> &[V] {
    v.as_array().map(Vec::as_slice).unwrap_or_default()
}
pub fn f(v: &V) -> f64 {
    v.as_f64().unwrap()
}
fn check(doc: &V, p: &str) -> Result<(), V> {
    validate(doc).map_err(|e| err(e, p))
}
pub(crate) fn scan(node: &V, ids: &mut HashSet<String>) -> bool {
    ids.insert(s(&node["id"]).to_owned());
    let mut lock = node["locked"] == true;
    for c in a(&node["content"]["children"]) {
        lock |= scan(c, ids);
    }
    lock
}
pub(crate) fn locate(
    nodes: &V,
    id: &str,
    path: &str,
    locked: bool,
) -> Option<(String, usize, bool)> {
    for (i, n) in a(nodes).iter().enumerate() {
        let lock = locked || n["locked"] == true;
        if n["id"] == id {
            return Some((path.to_owned(), i, lock));
        }
        if let Some(x) = locate(
            &n["content"]["children"],
            id,
            &format!("{path}/{i}/content/children"),
            lock,
        ) {
            return Some(x);
        }
    }
    None
}
pub(crate) fn protected(d: &V) -> HashSet<String> {
    fn visit(items: &V, parent: bool, out: &mut HashSet<String>) -> bool {
        let mut any = false;
        for n in a(items) {
            let locked = parent || n["locked"] == true;
            let c = &n["content"];
            let below = visit(&c["children"], locked, out);
            if below || locked {
                any = true;
                out.insert(s(&n["id"]).to_owned());
                for k in ["mask", "clipPath"] {
                    if let Some(key) = n[k].as_str() {
                        out.insert(key.into());
                    }
                }
            }
            if locked {
                for k in ["style", "component"] {
                    if let Some(key) = c[k].as_str() {
                        out.insert(key.into());
                    }
                }
            }
        }
        any
    }
    let mut out = HashSet::new();
    for board in a(&d["artboards"]) {
        visit(&board["children"], false, &mut out);
    }
    for collection in ["components", "resources"] {
        for part in a(&d[collection]) {
            visit(&part["children"], out.contains(s(&part["id"])), &mut out);
        }
    }
    for style in a(&d["styles"]) {
        if out.contains(s(&style["id"])) {
            for paint in [&style["fill"], &style["stroke"]["color"]] {
                if let Some(key) = paint["ref"].as_str() {
                    out.insert(key.into());
                }
            }
        }
    }
    out
}

fn edit(b: &V) -> Reply {
    let mut d = b["document"].clone();
    if f(&b["baseRevision"]) != f(&d["revision"]) {
        return Err(err("REVISION", "/baseRevision"));
    }
    let blocked = protected(&d);
    let mut retired = HashSet::new();
    let mut changed = Vec::new();
    for (j, op) in a(&b["operations"]).iter().enumerate() {
        let p = format!("/operations/{j}");
        let fail = |code| err(code, &p);
        let kind = s(&op["type"]);
        let id = s(if kind == "insert" {
            &op["parent"]
        } else {
            &op["target"]
        });
        if matches!(
            kind,
            "setFill"
                | "setStopColor"
                | "setMasterStyle"
                | "setTransform"
                | "setEffects"
                | "fitFrame"
                | "swapComponent"
        ) && blocked.contains(id)
        {
            return Err(fail("LOCKED"));
        }
        if matches!(kind, "flowText" | "setMasterStyle") {
            for key in crate::appearance::change_many(&mut d, op)? {
                if !changed.contains(&key) {
                    changed.push(key);
                }
            }
            continue;
        }
        if kind == "setFill" {
            let style = d["styles"]
                .as_array_mut()
                .unwrap()
                .iter_mut()
                .find(|v| v["id"] == id)
                .ok_or_else(|| fail("REFERENCE"))?;
            style["fill"] = op["color"].clone();
            if !changed.iter().any(|item| item == id) {
                changed.push(id.to_owned())
            }
            continue;
        }
        if kind == "setStopColor" {
            let grad = d["resources"]
                .as_array_mut()
                .and_then(|items| items.iter_mut().find(|v| v["id"] == id))
                .ok_or_else(|| fail("REFERENCE"))?;
            let stop = grad["stops"]
                .as_array_mut()
                .and_then(|items| items.get_mut(f(&op["index"]) as usize))
                .ok_or_else(|| fail("OPERATION"))?;
            stop["color"] = op["color"].clone();
            if !changed.iter().any(|item| item == id) {
                changed.push(id.to_owned())
            }
            continue;
        }
        let mut key = id;
        let mut dest = None;
        for (i, board) in a(&d["artboards"]).iter().enumerate() {
            let path = format!("/artboards/{i}/children");
            if board["id"] == id && kind == "insert" {
                dest = Some(path);
                break;
            }
            if let Some((base, k, locked)) = locate(&board["children"], id, &path, false) {
                if locked {
                    return Err(fail("LOCKED"));
                }
                dest = Some(format!("{base}/{k}"));
                if kind == "remove" {
                    if scan(d.pointer(dest.as_ref().unwrap()).unwrap(), &mut retired) {
                        return Err(fail("LOCKED"));
                    }
                    d.pointer_mut(&base)
                        .unwrap()
                        .as_array_mut()
                        .unwrap()
                        .remove(k);
                } else if kind == "insert" {
                    dest = Some(format!("{base}/{k}/content/children"))
                }
                break;
            }
        }
        let path = dest.ok_or_else(|| fail("REFERENCE"))?;
        if kind != "remove" {
            let n = d.pointer_mut(&path).ok_or_else(|| fail("OPERATION"))?;
            match kind {
                "insert" => {
                    let children = n.as_array_mut().ok_or_else(|| fail("OPERATION"))?;
                    let index = f(&op["index"]) as usize;
                    if index > children.len() {
                        return Err(fail("OPERATION"));
                    }
                    let mut ids = HashSet::new();
                    scan(&op["node"], &mut ids);
                    if !ids.is_disjoint(&retired) {
                        return Err(fail("DUPLICATE"));
                    }
                    key = s(&op["node"]["id"]);
                    children.insert(index, op["node"].clone());
                }
                "setTypography" if n["content"]["type"] == "text" => {
                    n["content"]["typography"] = op["typography"].clone()
                }
                "setEffects" => n["effects"] = op["effects"].clone(),
                "setOverrides" if n["content"]["type"] == "instance" => {
                    n["content"]["overrides"] = op["overrides"].clone()
                }
                "swapComponent" if n["content"]["type"] == "instance" => {
                    if ["values", "overrides"].iter().any(|k| {
                        n["content"][*k].as_object().is_some_and(|o| !o.is_empty())
                            || !a(&n["content"][*k]).is_empty()
                    }) {
                        return Err(fail("OPERATION"));
                    }
                    n["content"]["component"] = op["component"].clone();
                }
                "fitFrame" => {
                    if !n["frame"].is_object() || a(&n["content"]["children"]).len() != 1 {
                        return Err(fail("OPERATION"));
                    }
                    let frame = &mut n["frame"];
                    frame["fit"] = json!("cover");
                    frame["zoom"] = json!(1);
                    frame["offset"] = json!([0, 0]);
                    frame["focus"] = json!([0.5, 0.5]);
                    let matrix = crate::frames::fit(frame).0;
                    let kid = &mut n["content"]["children"][0];
                    kid["transform"] = matrix;
                    let child = s(&kid["id"]);
                    if !changed.iter().any(|item| item == child) {
                        changed.push(child.to_owned())
                    }
                }
                "setTransform" => n["transform"] = op["transform"].clone(),
                "setText" if n["content"]["type"] == "text" => {
                    n["content"]["value"] = op["value"].clone()
                }
                "setStyle" if n["content"]["style"].is_string() => {
                    n["content"]["style"] = op["style"].clone()
                }
                _ => return Err(fail("OPERATION")),
            }
            if matches!(kind, "insert" | "setStyle" | "swapComponent" | "fitFrame") {
                check(&d, &p)?
            }
        }
        if !changed.iter().any(|item| item == key) {
            changed.push(key.to_owned())
        }
    }
    if b["dryRun"] == false {
        let rev = f(&d["revision"]) as u64;
        if rev == 2147483647 {
            return Err(err("LIMIT", "/document/revision"));
        }
        d["revision"] = (rev + 1).into();
    }
    check(&d, "/document")?;
    Ok(json!({"changed":changed,"simulated":b["dryRun"],"document":d}))
}
pub(crate) fn isolate(nodes: &V, key: &str) -> Option<V> {
    for node in a(nodes) {
        if node["id"] == key && node["content"]["type"] == "layer" {
            return Some(node.clone());
        }
        if let Some(child) = isolate(&node["content"]["children"], key) {
            let mut parent = node.clone();
            parent["content"]["children"] = V::Array(vec![child]);
            return Some(parent);
        }
    }
    None
}
pub fn execute(route: &str, b: &V) -> Reply {
    crate::pipeline::dispatch(route, b)
}
pub fn core(route: &str, b: &V) -> Reply {
    static CHECKS: [OnceLock<jsonschema::Validator>; 4] = [const { OnceLock::new() }; 4];
    let (idx, name) = match route {
        "documents" => {
            check(b, "")?;
            return Ok(b.clone());
        }
        "operations" => (0, "Batch"),
        "validate" => (1, "Validation"),
        "export" => (2, "Export"),
        "import" => (3, "Import"),
        _ => return Err(err("REFERENCE", "")),
    };
    let validator = CHECKS[idx].get_or_init(|| {
        let mut model: V = serde_json::from_str(SCHEMA).unwrap();
        model["$ref"] = format!("#/$defs/{name}").into();
        jsonschema::validator_for(&model).unwrap()
    });
    if !validator.is_valid(b) {
        return Err(err("SHAPE", ""));
    }
    if idx == 3 {
        let out = crate::svg_reader::read(b)?;
        check(&out["document"], "/data")?;
        return Ok(out);
    }
    let d = &b["document"];
    check(d, "/document")?;
    if idx == 0 {
        return edit(b);
    }
    if idx == 1 {
        return scene::report(d, a(&b["rules"]));
    }
    let board = a(&d["artboards"])
        .iter()
        .find(|x| x["id"] == b["artboard"])
        .ok_or_else(|| err("REFERENCE", "/artboard"))?;
    if let Some(layer) = b["layer"].as_str() {
        if b["format"] != "svg" {
            return Err(err("OPERATION", "/layer"));
        }
        let selected =
            isolate(&board["children"], layer).ok_or_else(|| err("REFERENCE", "/layer"))?;
        let mut isolated = board.clone();
        isolated["children"] = V::Array(vec![selected]);
        return crate::svg::export(d, &isolated, b["strict"] == true);
    }
    if b["format"] == "json" {
        return Ok(
            json!({"mediaType":"application/json","data":d.to_string(),"losses":d["losses"]}),
        );
    }
    crate::svg::export(d, board, b["strict"] == true)
}
