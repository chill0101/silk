//! Non-destructive placement and masks.
use crate::{
    engine::*,
    pipeline::{node, valid},
    project::namespace,
};
use serde_json::{json, Value as V};
const OPTIONS: [&str; 5] = ["fit", "focus", "offset", "zoom", "rotation"];
fn pair(v: &V, default: [f64; 2]) -> [f64; 2] {
    if v.is_null() {
        default
    } else {
        [f(&v[0]), f(&v[1])]
    }
}
pub(crate) fn fit(frame: &V) -> (V, bool) {
    let [w, h, u, v] = ["width", "height", "sourceWidth", "sourceHeight"].map(|k| f(&frame[k]));
    let [x, y] = pair(&frame["focus"], [0.5, 0.5]);
    let [ox, oy] = pair(&frame["offset"], [0., 0.]);
    let (sine, c) = frame["rotation"]
        .as_f64()
        .unwrap_or(0.)
        .to_radians()
        .sin_cos();
    let sx = (c.abs() * w + sine.abs() * h) / u;
    let sy = (c.abs() * h + sine.abs() * w) / v;
    let scale = match frame["fit"].as_str().unwrap_or("cover") {
        "contain" => (w / (c.abs() * u + sine.abs() * v)).min(h / (sine.abs() * u + c.abs() * v)),
        "width" => w / u,
        "height" => h / v,
        "original" => 1.,
        _ => sx.max(sy),
    } * frame["zoom"].as_f64().unwrap_or(1.);
    let (a, b) = (c * scale, sine * scale);
    let tx = w * x - a * u * x + b * v * y + ox;
    let ty = h * y - b * u * x - a * v * y + oy;
    let mut covered = true;
    for i in [0., w] {
        for j in [0., h] {
            let px = ((i - tx) * c + (j - ty) * sine) / scale;
            let py = (-(i - tx) * sine + (j - ty) * c) / scale;
            covered &= px >= -1e-6 && px <= u + 1e-6 && py >= -1e-6 && py <= v + 1e-6;
        }
    }
    (json!([a, b, -b, a, tx, ty]), covered)
}
fn mask(d: &mut V, target: &mut V, shape: &V, prefix: &str) -> Result<(), V> {
    let (w, h) = (f(&target["frame"]["width"]), f(&target["frame"]["height"]));
    let style = format!("{prefix}white");
    d["styles"]
        .as_array_mut()
        .unwrap()
        .push(json!({"id":style,"fill":{"type":"srgb","channels":[1,1,1]}}));
    let kind = s(&shape["type"]);
    let c = if kind == "rectangle" {
        let r = shape["radius"]
            .as_f64()
            .unwrap_or(0.)
            .min(w / 2.)
            .min(h / 2.);
        let mut item = json!({"type":"rect","width":w,"height":h,"style":style});
        if r > 0. {
            item["rx"] = json!(r);
            item["ry"] = json!(r)
        }
        item
    } else {
        let commands = match kind {
            "path" => shape["commands"].clone(),
            "polygon" => {
                let mut cs: Vec<_> = a(&shape["points"])
                    .iter()
                    .enumerate()
                    .map(|(i, p)| json!({"type":if i==0{"M"}else{"L"},"points":p}))
                    .collect();
                cs.push(json!({"type":"Z","points":[]}));
                V::Array(cs)
            }
            _ => {
                let (x, y) = (w / 2., h / 2.);
                let (u, v) = if kind == "circle" {
                    (x.min(y), x.min(y))
                } else {
                    (x, y)
                };
                json!([{"type":"M","points":[x-u,y]},{"type":"A","points":[u,v,0,1,1,x+u,y]},{"type":"A","points":[u,v,0,1,1,x-u,y]},{"type":"Z","points":[]}])
            }
        };
        if a(&commands).is_empty() {
            return Err(err("SHAPE", "/shape"));
        }
        json!({"type":"path","commands":commands,"style":style,"fillRule":"nonzero"})
    };
    let mode = shape["mode"].as_str().unwrap_or("clipPath");
    let attr = if mode == "clipPath" {
        "clipPath"
    } else {
        "mask"
    };
    let attrs = if attr == "clipPath" {
        json!({})
    } else {
        json!({"mask-type":mode})
    };
    for k in ["clipPath", "mask"] {
        target.as_object_mut().unwrap().remove(k);
    }
    target[attr] = json!(format!("{prefix}mask"));
    d["resources"].as_array_mut().unwrap().push(json!({"type":attr,"id":target[attr],"attrs":attrs,"children":[node(&format!("{prefix}shape"),c,0.,0.)]}));
    Ok(())
}
pub fn change(route: &str, b: &V) -> Reply {
    let mut d = b["document"].clone();
    if f(&b["baseRevision"]) != f(&d["revision"]) {
        return Err(err("REVISION", "/baseRevision"));
    }
    let rev = f(&d["revision"]) as u64;
    if rev >= 2147483647 {
        return Err(err("LIMIT", ""));
    }
    if d.get("resources").is_none() {
        d["resources"] = json!([])
    }
    let raw = d.to_string();
    let used: std::collections::HashSet<_> = regex::Regex::new(r#""id":"placed([0-9]+)_"#)
        .unwrap()
        .captures_iter(&raw)
        .filter_map(|v| v[1].parse::<u64>().ok())
        .collect();
    let mut i = rev;
    while used.contains(&i) {
        i += 1;
    }
    let prefix = format!("placed{i}_");
    let mut path = String::new();
    let mut target;
    if route == "elements/insert" {
        let index = a(&d["artboards"])
            .iter()
            .position(|z| z["id"] == b["artboard"])
            .ok_or_else(|| err("REFERENCE", "/artboard"))?;
        let children = d["artboards"][index]["children"].as_array_mut().unwrap();
        let i = b["index"]
            .as_f64()
            .map(|v| v as usize)
            .unwrap_or(children.len());
        if i > children.len() {
            return Err(err("OPERATION", "/index"));
        }
        let [x, y] = pair(&b["position"], [0., 0.]);
        target = node(s(&b["id"]), json!({"type":"group","children":[]}), x, y);
        children.insert(i, V::Null);
        path = format!("/artboards/{index}/children/{i}");
    } else {
        for (i, board) in a(&d["artboards"]).iter().enumerate() {
            if let Some((parent, k, locked)) = locate(
                &board["children"],
                s(&b["target"]),
                &format!("/artboards/{i}/children"),
                false,
            ) {
                if locked {
                    return Err(err("LOCKED", "/target"));
                }
                path = format!("{parent}/{k}");
                break;
            }
        }
        if path.is_empty() {
            return Err(err("REFERENCE", "/target"));
        }
        target = d.pointer(&path).unwrap().clone();
        if scan(&target, &mut std::collections::HashSet::new()) {
            return Err(err("LOCKED", "/target"));
        }
        if target["frame"].is_null() {
            if route != "frames/adjust" || b["size"].is_null() || b["shape"].is_null() {
                return Err(err("OPERATION", "/target"));
            }
            let mut old = target.clone();
            old["id"] = json!(format!("{prefix}content"));
            old["transform"] = json!([1, 0, 0, 1, 0, 0]);
            old["opacity"] = json!(1);
            old["visible"] = json!(true);
            target["content"] = json!({"type":"group","children":[old]});
            target["frame"] = json!({"sourceWidth":b["size"][0],"sourceHeight":b["size"][1]});
            for k in ["mask", "clipPath", "effects"] {
                target.as_object_mut().unwrap().remove(k);
            }
        }
    }
    if !b["source"].is_null() {
        let mut source = b["source"].clone();
        valid(&source)?;
        let wanted = b
            .get("sourceBoard")
            .unwrap_or(&source["artboards"][0]["id"]);
        let index = a(&source["artboards"])
            .iter()
            .position(|x| x["id"] == *wanted)
            .ok_or_else(|| err("REFERENCE", "/sourceBoard"))?;
        namespace(&mut source, &format!("{prefix}asset"));
        let sheet = &source["artboards"][index];
        for k in ["styles", "assets", "components", "resources"] {
            d[k].as_array_mut()
                .unwrap()
                .extend_from_slice(a(&source[k]));
        }
        for loss in a(&source["losses"]) {
            let mut l = loss.clone();
            l["target"] = target["id"].clone();
            d["losses"].as_array_mut().unwrap().push(l);
        }
        let inner = node(
            &format!("{prefix}content"),
            json!({"type":"group","children":sheet["children"]}),
            0.,
            0.,
        );
        target["content"] = json!({"type":"group","children":[inner]});
        target["frame"]["sourceWidth"] = sheet["width"].clone();
        target["frame"]["sourceHeight"] = sheet["height"].clone();
    }
    let frame = &mut target["frame"];
    if !b["size"].is_null() || frame["width"].is_null() {
        let [w, h] = pair(
            &b["size"],
            [f(&frame["sourceWidth"]), f(&frame["sourceHeight"])],
        );
        frame["width"] = json!(w);
        frame["height"] = json!(h);
    }
    for k in OPTIONS {
        if b["reset"] == true {
            frame.as_object_mut().unwrap().remove(k);
        }
        if !b[k].is_null() {
            frame[k] = b[k].clone();
        }
    }
    let (matrix, covered) = fit(frame);
    if a(&target["content"]["children"]).len() != 1 {
        return Err(err("OPERATION", "/target"));
    }
    target["content"]["children"][0]["transform"] = matrix;
    if b["release"] == true {
        for k in ["mask", "clipPath", "frame"] {
            target.as_object_mut().unwrap().remove(k);
        }
    } else if !b["shape"].is_null() {
        mask(&mut d, &mut target, &b["shape"], &prefix)?;
    }
    let id = target["id"].clone();
    *d.pointer_mut(&path).unwrap() = target;
    d["revision"] = json!(rev + 1);
    valid(&d)?;
    Ok(
        json!({"document":d,"changed":[id],"simulated":false,"coverage":{"bounds":covered,"alpha":if covered{"unknown"}else{"gap"}}}),
    )
}

pub fn coverage(b: &V) -> Reply {
    let mut d = b["document"].clone();
    let mut target = crate::pipeline::nodes(&d)
        .into_iter()
        .find(|x| x["id"] == b["target"])
        .ok_or_else(|| err("REFERENCE", ""))?
        .clone();
    if target["frame"].is_null() || target["content"]["type"] != "group" {
        return Err(err("OPERATION", "/target"));
    }
    let frame = target["frame"].clone();
    target["transform"] = json!([1, 0, 0, 1, 0, 0]);
    let mut sheet = d["artboards"][0].clone();
    sheet["width"] = frame["width"].clone();
    sheet["height"] = frame["height"].clone();
    sheet["children"] = json!([target]);
    d["artboards"] = json!([sheet]);
    d["losses"] = json!([]);
    let sample = |doc: &V| {
        crate::media::render(
            &json!({"document":crate::pipeline::expand(doc)?,"artboard":sheet["id"],"strict":false,"format":"png","width":b["width"].as_f64().unwrap_or(256.) as usize}),
        )
    };
    let (actual, loss, _) = sample(&d)?;
    let lookup: std::collections::HashSet<_> =
        a(&d["styles"]).iter().map(|x| s(&x["id"])).collect();
    let key = (0..=lookup.len())
        .map(|i| format!("proofInk{i}"))
        .find(|k| !lookup.contains(k.as_str()))
        .unwrap();
    d["styles"]
        .as_array_mut()
        .unwrap()
        .push(json!({"id":key,"fill":{"type":"srgb","channels":[1,1,1]}}));
    target["opacity"] = json!(1);
    target["visible"] = json!(true);
    target["content"] =
        json!({"type":"rect","style":key,"width":frame["width"],"height":frame["height"]});
    d["artboards"][0]["children"] = json!([target]);
    let (reference, _, _) = sample(&d)?;
    let (mut pixels, mut gaps) = (0, 0);
    for (r, p) in reference.pixels().iter().zip(actual.pixels()) {
        if r.alpha() >= 250 {
            pixels += 1;
            if p.alpha().saturating_add(2) < r.alpha() {
                gaps += 1
            }
        }
    }
    let status = if pixels == 0 || !a(&loss).is_empty() || !a(&b["document"]["losses"]).is_empty() {
        "unknown"
    } else if gaps > 0 {
        "gap"
    } else {
        "covered"
    };
    Ok(
        json!({"width":actual.width(),"height":actual.height(),"pixels":pixels,"gaps":gaps,"status":status}),
    )
}
