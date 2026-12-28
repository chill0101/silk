use crate::{engine::*, media, portable, SCHEMA};
use serde_json::{json, Value as V};
use std::{
    collections::{BTreeMap, HashMap, HashSet},
    sync::{LazyLock, Mutex},
};
fn walk<'a>(items: &'a V, out: &mut Vec<&'a V>) {
    for n in a(items) {
        out.push(n);
        walk(&n["content"]["children"], out)
    }
}
pub fn nodes(d: &V) -> Vec<&V> {
    let mut out = vec![];
    for b in a(&d["artboards"]) {
        walk(&b["children"], &mut out)
    }
    out
}
pub fn bindings(d: &V) -> Result<(), &'static str> {
    fn mark_locked<'a>(ns: &'a V, inherited: bool, locked: &mut HashSet<&'a str>) {
        for n in a(ns) {
            let blocked = inherited || n["locked"] == true;
            if blocked {
                locked.insert(s(&n["id"]));
            }
            mark_locked(&n["content"]["children"], blocked, locked);
        }
    }
    let mut locked_members = HashSet::new();
    let mut members = HashMap::new();
    let styles: HashSet<_> = a(&d["styles"]).iter().map(|v| s(&v["id"])).collect();
    let mut fields = HashMap::new();
    for part in a(&d["components"]) {
        let mut ns = vec![];
        walk(&part["children"], &mut ns);
        mark_locked(&part["children"], false, &mut locked_members);
        let names: HashSet<_> = a(&part["fields"]).iter().map(s).collect();
        for name in &names {
            if !ns
                .iter()
                .any(|n| n["id"] == *name && n["content"]["type"] == "text")
            {
                return Err("REFERENCE");
            }
        }
        for n in ns {
            members.insert((s(&part["id"]), s(&n["id"])), n);
        }
        fields.insert(s(&part["id"]), names);
    }
    for n in nodes(d) {
        let c = &n["content"];
        if let Some(changes) = c["overrides"].as_object() {
            for (key, change) in changes {
                let sub = members
                    .get(&(s(&c["component"]), key.as_str()))
                    .ok_or("REFERENCE")?;
                if locked_members.contains(key.as_str()) {
                    return Err("LOCKED");
                }
                if let Some(style) = change["style"].as_str() {
                    if sub["content"]["style"].is_null() || !styles.contains(style) {
                        return Err("REFERENCE");
                    }
                }
            }
        }
        if let Some(values) = c["values"].as_object() {
            for k in values.keys() {
                if locked_members.contains(k.as_str())
                    || !fields
                        .get(s(&c["component"]))
                        .is_some_and(|names| names.contains(k.as_str()))
                {
                    return Err("LOCKED");
                }
            }
        }
    }
    Ok(())
}
pub fn find<'a>(items: &'a V, id: &V) -> Result<&'a V, V> {
    a(items)
        .iter()
        .find(|v| v["id"] == *id)
        .ok_or_else(|| err("REFERENCE", ""))
}
pub fn valid(doc: &V) -> Result<(), V> {
    crate::validate(doc).map_err(|code| err(code, "/document"))
}
pub(crate) fn node(key: &str, c: V, x: f64, y: f64) -> V {
    json!({"id":key,"name":key,"transform":[1,0,0,1,x,y],"content":c,"opacity":1,"visible":true,"locked":false})
}
fn shape(n: &V) -> V {
    let c = &n["content"];
    json!([
        c["type"],
        c["style"].as_str().unwrap_or(""),
        a(&c["children"]).iter().map(shape).collect::<Vec<_>>()
    ])
}
fn inventory(d: &V) -> Reply {
    let mut groups: Vec<(V, Vec<V>)> = vec![];
    let mut texts = vec![];
    for n in nodes(d) {
        let c = &n["content"];
        if c["type"] == "text" {
            texts.push(json!({"id":n["id"],"value":c["value"],"family":c["family"]}))
        }
        if c["type"] == "group" {
            let sig = shape(n);
            if let Some((_, ids)) = groups.iter_mut().find(|(k, _)| k == &sig) {
                ids.push(n["id"].clone())
            } else {
                groups.push((sig, vec![n["id"].clone()]))
            }
        }
    }
    let repeated: Vec<_> = groups
        .into_iter()
        .map(|x| x.1)
        .filter(|v| v.len() > 1)
        .collect();
    Ok(
        json!({"assets":d["assets"],"styles":d["styles"],"components":d["components"],"texts":texts,"repeated":repeated}),
    )
}
fn remap(
    n: &mut V,
    prefix: &str,
    ids: &mut HashMap<String, String>,
    fields: &[V],
) -> Result<(), V> {
    let old = n["id"].clone();
    if n["locked"] == true && fields.contains(&old) {
        return Err(err("LOCKED", ""));
    }
    let key = format!("{prefix}{}", ids.len());
    ids.insert(s(&old).to_owned(), key.clone());
    n["id"] = key.into();
    if let Some(list) = n["content"].get_mut("children").and_then(V::as_array_mut) {
        for child in list {
            remap(child, prefix, ids, fields)?
        }
    }
    Ok(())
}
fn extract(b: &V) -> Reply {
    let mut d = b["document"].clone();
    let mut n = nodes(&d)
        .into_iter()
        .find(|n| n["id"] == b["target"])
        .ok_or_else(|| err("REFERENCE", ""))?
        .clone();
    n["transform"] = json!([1, 0, 0, 1, 0, 0]);
    let mut ids = HashMap::new();
    remap(
        &mut n,
        &format!("part{}n", a(&d["components"]).len()),
        &mut ids,
        a(&b["fields"]),
    )?;
    let fields: Vec<_> = a(&b["fields"])
        .iter()
        .map(|id| ids.get(s(id)).cloned().unwrap_or_default())
        .collect();
    if fields.iter().any(String::is_empty) {
        return Err(err("REFERENCE", ""));
    }
    let part =
        json!({"id":b["id"],"version":1,"children":[n],"bounds":b["bounds"],"fields":fields});
    d["components"].as_array_mut().unwrap().push(part.clone());
    d["revision"] = (f(&d["revision"]) as u64 + 1).into();
    valid(&d)?;
    Ok(json!({"document":d,"component":part}))
}
fn expand_nodes(items: &mut V, parts: &V, values: &V, count: &mut usize) -> Result<(), V> {
    if let Some(ns) = items.as_array_mut() {
        for n in ns {
            if values.is_object() {
                *count += 1;
                if *count > 10000 {
                    return Err(err("LIMIT", ""));
                }
                if let Some(changes) = values["overrides"].get(s(&n["id"])).and_then(V::as_object) {
                    for (prop, val) in changes {
                        if prop == "style" {
                            n["content"]["style"] = val.clone()
                        } else {
                            n[prop] = val.clone()
                        }
                    }
                }
                if let Some(value) = values["values"].get(s(&n["id"])) {
                    n["content"]["value"] = value.clone()
                }
                n["id"] = format!("expanded{count}").into();
            }
            let c = &mut n["content"];
            if ["values", "overrides"]
                .iter()
                .any(|k| c[*k].as_object().is_some_and(|v| !v.is_empty()))
            {
                let mut children = find(parts, &c["component"])?["children"].clone();
                expand_nodes(&mut children, parts, c, count)?;
                *c = json!({"type":"group","children":children});
            } else if let Some(children) = c.get_mut("children") {
                expand_nodes(children, parts, values, count)?
            }
        }
    }
    Ok(())
}
pub fn expand(doc: &V) -> Reply {
    let mut d = doc.clone();
    let mut count = 0;
    for b in d["artboards"].as_array_mut().unwrap() {
        expand_nodes(&mut b["children"], &doc["components"], &V::Null, &mut count)?
    }
    valid(&d)?;
    Ok(d)
}
fn instance(id: &V, values: &V) -> V {
    json!({"type":"instance","component":id,"values":if values.is_null(){json!({})}else{values.clone()}})
}
fn instantiate(b: &V) -> Reply {
    let d = &b["document"];
    let target = find(&d["artboards"], &b["artboard"])?;
    let mut ops = vec![];
    for (i, x) in a(&b["instances"]).iter().enumerate() {
        let mut n = node(s(&x["id"]), instance(&b["component"], &x["values"]), 0., 0.);
        n["transform"] = x["transform"].clone();
        if x["overrides"].is_object() {
            n["content"]["overrides"] = x["overrides"].clone()
        }
        ops.push(json!({"type":"insert","parent":target["id"],"node":n,"index":a(&target["children"]).len()+i}));
    }
    core(
        "operations",
        &json!({"document":d,"baseRevision":b["baseRevision"],"dryRun":false,"operations":ops}),
    )
}
fn colors(d: &V) -> Vec<V> {
    let mut out = vec![];
    for st in a(&d["styles"]) {
        for p in [&st["fill"], &st["stroke"]["color"]] {
            if p["type"] == "srgb" && !out.contains(p) {
                out.push(p.clone())
            }
        }
    }
    for res in a(&d["resources"]) {
        for stop in a(&res["stops"]) {
            if !out.contains(&stop["color"]) {
                out.push(stop["color"].clone())
            }
        }
    }
    out
}
fn infer(b: &V) -> Reply {
    let ds = a(&b["documents"]);
    let mut evidence = json!({"colors":[],"fonts":[],"samples":[],"margins":[],"grid":[]});
    let mut margins = vec![];
    for (i, d) in ds.iter().enumerate() {
        valid(d)?;
        evidence["samples"]
            .as_array_mut()
            .unwrap()
            .push(d["id"].clone());
        let ns = nodes(d);
        let mut fs: Vec<_> = ns
            .iter()
            .filter_map(|n| n["content"]["family"].as_str())
            .collect();
        fs.sort();
        fs.dedup();
        let mut xs: Vec<_> = ns
            .iter()
            .map(|n| f(&n["transform"][4]))
            .filter(|x| *x > 0.)
            .collect();
        xs.sort_by(f64::total_cmp);
        xs.dedup();
        if let Some(x) = xs.first() {
            margins.push(*x);
            evidence["margins"]
                .as_array_mut()
                .unwrap()
                .push((*x).into())
        }
        for p in xs.windows(2) {
            evidence["grid"]
                .as_array_mut()
                .unwrap()
                .push((p[1] - p[0]).into())
        }
        for (name, items) in [
            ("colors", colors(d)),
            ("fonts", fs.into_iter().map(V::from).collect()),
        ] {
            let list = evidence[name].as_array_mut().unwrap();
            for item in items {
                if let Some(row) = list.iter_mut().find(|r| r["value"] == item) {
                    row["samples"].as_array_mut().unwrap().push(i.into())
                } else {
                    list.push(json!({"value":item,"samples":[i]}))
                }
            }
        }
    }
    let select = |key: &str| -> Vec<V> {
        a(&evidence[key])
            .iter()
            .filter(|x| a(&x["samples"]).len() * 2 >= ds.len())
            .map(|x| x["value"].clone())
            .collect()
    };
    let mut palette = select("colors");
    if palette.is_empty() {
        if evidence["colors"][0].is_null() {
            return Err(err("OPERATION", "/documents"));
        }
        palette.push(evidence["colors"][0]["value"].clone())
    }
    margins.sort_by(f64::total_cmp);
    Ok(
        json!({"brand":b["brand"],"format":b["format"].as_str().unwrap_or("any"),"version":0,"approved":false,"colors":palette,"fonts":select("fonts"),"margin":margins.get(margins.len()/2).unwrap_or(&48.),"evidence":evidence}),
    )
}
fn audit(d: &V, g: &V) -> Reply {
    let mut errors = vec![];
    let mut unknown = vec![];
    for color in colors(d) {
        if !a(&g["colors"]).contains(&color) {
            errors.push(json!({"rule":"palette","observed":color}))
        }
    }
    for n in nodes(d) {
        let c = &n["content"];
        if c["type"] == "text"
            && !a(&g["fonts"]).is_empty()
            && !a(&g["fonts"]).contains(&c["family"])
        {
            errors.push(json!({"rule":"font","target":n["id"]}))
        }
        if matches!(s(&c["type"]), "opaque" | "image") {
            unknown.push(n["id"].clone())
        }
    }
    for board in a(&d["artboards"]) {
        for n in a(&board["children"]) {
            if n["content"]["type"] != "instance" {
                continue;
            }
            let p = find(&d["components"], &n["content"]["component"])?;
            let [sx, u, v, sy, x, y] = std::array::from_fn(|i| f(&n["transform"][i]));
            if p["bounds"].is_null() || u != 0. || v != 0. || sx.min(sy) < 0. {
                unknown.push(n["id"].clone());
                continue;
            }
            let gap = x
                .min(y)
                .min(f(&board["width"]) - x - f(&p["bounds"][0]) * sx)
                .min(f(&board["height"]) - y - f(&p["bounds"][1]) * sy);
            if gap + 1e-6 < f(&g["margin"]) {
                errors.push(json!({"rule":"margin","target":n["id"],"observed":gap}))
            }
        }
    }
    Ok(
        json!({"violations":errors,"unknown":unknown,"blocked":g["approved"]==true&&!errors.is_empty()}),
    )
}
fn label(id: &str, value: &str, x: f64, y: f64, size: f64, font: &str, ink: &str) -> V {
    node(
        id,
        json!({"type":"text","value":value,"family":font,"fontSize":size,"style":ink}),
        x,
        y,
    )
}
fn preview(g: &V) -> Reply {
    let mut ns = vec![];
    let mut styles = vec![];
    for (i, col) in a(&g["colors"]).iter().enumerate() {
        let ink = format!("chip{i}");
        styles.push(json!({"id":ink,"fill":col}));
        ns.push(node(
            &format!("swatch{i}"),
            json!({"type":"rect","style":ink,"width":96,"height":64}),
            (40 + i % 6 * 112) as f64,
            (130 + i / 6 * 78) as f64,
        ));
    }
    let h = 160 + 78 * ns.len().div_ceil(6);
    styles.push(json!({"id":"ink","fill":{"type":"srgb","channels":[0.08,0.13,0.24]}}));
    ns.push(label(
        "title",
        &format!("{} / v{}", s(&g["brand"]), g["version"]),
        40.,
        54.,
        32.,
        "Arial",
        "ink",
    ));
    ns.push(label(
        "meta",
        &format!(
            "Margen {} px  /  {}",
            f(&g["margin"]),
            a(&g["fonts"])
                .iter()
                .map(s)
                .collect::<Vec<_>>()
                .join(" Â· ")
        ),
        40.,
        96.,
        18.,
        "Arial",
        "ink",
    ));
    let d = json!({"schemaVersion":"0.2.0","id":"guide","revision":0,"unit":"px","artboards":[{"id":"sheet","name":"Guide","width":760,"height":h,"children":ns}],"styles":styles,"components":[],"assets":[],"losses":[]});
    valid(&d)?;
    Ok(d)
}
fn compose(b: &V) -> Reply {
    let g = &b["guide"];
    if g["approved"] != true {
        return Err(err("LOCKED", "/guide"));
    }
    let lib = &b["library"];
    valid(lib)?;
    let part = find(&lib["components"], &b["component"])?;
    if part["bounds"].is_null() {
        return Err(err("OPERATION", "/component"));
    }
    let mut ink = String::from("headingInk");
    let existing: std::collections::HashSet<_> = lib["styles"]
        .as_array()
        .unwrap()
        .iter()
        .map(|v| s(&v["id"]))
        .collect();
    for i in 0..=existing.len() {
        if !existing.contains(ink.as_str()) {
            break;
        }
        ink = format!("headingInk{i}");
    }
    let pw = f(&part["bounds"][0]);
    let ph = f(&part["bounds"][1]);
    let font = g["fonts"][0].as_str().unwrap_or("Arial");
    let advance = media::measure(s(&b["headline"]), font)?;
    let subtitle = b["subtitle"].as_str().unwrap_or("");
    let subadvance = if subtitle.is_empty() {
        1.
    } else {
        media::measure(subtitle, font)?
    };
    let mut ranking: Vec<V> = vec![];
    let mut designs = vec![];
    let mut conflicts = vec![];
    for (idx, fmt) in a(&b["formats"]).iter().enumerate() {
        let (w, h, m) = (f(&fmt["width"]), f(&fmt["height"]), f(&g["margin"]));
        let size = (w / 5.).min(h / 6.).min((w - 2. * m) / advance);
        let subsize = if subtitle.is_empty() {
            0.
        } else {
            (w / 28.).min((w - 2. * m) / subadvance)
        };
        if size < 16.
            || h < 2. * m + size * 1.32 + subsize * 2. + 32.
            || (!subtitle.is_empty() && subsize < 10.)
        {
            conflicts.push(json!({"format":idx,"reason":"NO_SPACE"}));
            continue;
        }
        for j in 0..b["variants"].as_u64().unwrap_or(1) {
            let mode = (j + b["seed"].as_u64().unwrap_or(0)) % 4;
            let header = size * 1.32;
            let scale = ((w - 2. * m) / pw).min((h - 2. * m - header - 2. * subsize) / ph)
                * (1. - (mode / 2) as f64 * 0.12);
            let pad = (h - scale * ph - header - 2. * subsize) / 2.;
            let y = if mode % 2 == 1 { pad } else { pad + header };
            let mut p = node("product", instance(&part["id"], &b["values"]), 0., 0.);
            p["transform"] = json!([scale, 0, 0, scale, (w - scale * pw) / 2., y]);
            let title = label(
                "heading",
                s(&b["headline"]),
                (w - size * advance) / 2.,
                pad + if mode % 2 == 1 { scale * ph } else { 0. } + size,
                size,
                font,
                &ink,
            );
            let mut content = vec![p, title];
            if !subtitle.is_empty() {
                content.push(label(
                    "caption",
                    subtitle,
                    (w - subadvance * subsize) / 2.,
                    h - pad,
                    subsize,
                    font,
                    &ink,
                ))
            }
            let mut d = lib.clone();
            d["id"] = format!("design{idx}v{j}").into();
            d["revision"] = 0.into();
            d["unit"] = "px".into();
            d["artboards"] =
                json!([{"id":"canvas","name":"Design","width":w,"height":h,"children":content}]);
            d["styles"]
                .as_array_mut()
                .unwrap()
                .push(json!({"id":ink,"fill":g["colors"][0]}));
            valid(&d)?;
            if audit(&d, g)?["blocked"] == true {
                conflicts.push(json!({"format":idx,"reason":"GUIDE"}))
            } else {
                ranking.push(json!({"id":d["id"],"coverage":scale*scale*pw*ph/(w*h),"format":idx}));
                designs.push(d)
            }
        }
    }
    ranking.sort_by(|x, y| {
        f(&x["format"])
            .total_cmp(&f(&y["format"]))
            .then(f(&y["coverage"]).total_cmp(&f(&x["coverage"])))
    });
    Ok(json!({"designs":designs,"conflicts":conflicts,"ranking":ranking}))
}

#[derive(Default)]
struct Store {
    versions: HashMap<(String, String), BTreeMap<u64, V>>,
    cache: HashMap<(String, String), (V, V)>,
}
static STORE: LazyLock<Mutex<Store>> = LazyLock::new(Default::default);
static METRICS: Mutex<(u64, u64, u128)> = Mutex::new((0, 0, 0));
fn history(route: &str, b: &V) -> Reply {
    let mut st = STORE.lock().map_err(|_| err("OPERATION", ""))?;
    let ws = s(&b["workspace"]).to_owned();
    if route == "history/read" {
        let versions = st
            .versions
            .get(&(ws, s(&b["id"]).to_owned()))
            .ok_or_else(|| err("REFERENCE", ""))?;
        let rev = b["revision"]
            .as_u64()
            .unwrap_or(*versions.keys().last().unwrap());
        let d = versions.get(&rev).ok_or_else(|| err("REVISION", ""))?;
        return Ok(json!({"document":d,"revisions":versions.keys().collect::<Vec<_>>()}));
    }
    let req = (ws.clone(), s(&b["requestId"]).to_owned());
    let batch = &b["batch"];
    if let Some((old, result)) = st.cache.get(&req) {
        return if old == batch {
            Ok(result.clone())
        } else {
            Err(err("REVISION", "/requestId"))
        };
    }
    let d = &batch["document"];
    let key = (ws, s(&d["id"]).to_owned());
    if let Some(versions) = st.versions.get(&key) {
        if versions.values().last() != Some(d) {
            return Err(err("REVISION", ""));
        }
    }
    let result = core("operations", batch)?;
    if batch["dryRun"] == false {
        if st.cache.len() >= 256 {
            return Err(err("LIMIT", ""));
        }
        let versions = st.versions.entry(key).or_default();
        versions.insert(f(&d["revision"]) as u64, d.clone());
        versions.insert(
            f(&result["document"]["revision"]) as u64,
            result["document"].clone(),
        );
        st.cache.insert(req, (batch.clone(), result.clone()));
    }
    Ok(result)
}
pub fn dispatch(route: &str, b: &V) -> Reply {
    #[cfg(not(target_arch = "wasm32"))]
    let start = std::time::Instant::now();
    let result = run(route, b);
    let mut m = METRICS.lock().unwrap();
    m.0 += 1;
    m.1 += result.is_err() as u64;
    #[cfg(not(target_arch = "wasm32"))]
    {
        m.2 += start.elapsed().as_micros();
    }
    result
}
static VALIDATORS: LazyLock<Mutex<HashMap<String, jsonschema::Validator>>> =
    LazyLock::new(Default::default);
pub(crate) fn run(route: &str, b: &V) -> Reply {
    if matches!(route, "documents" | "operations" | "validate") {
        return core(route, b);
    }
    {
        let mut validators = VALIDATORS.lock().unwrap();
        if !validators.contains_key(route) {
            let api: V =
                serde_json::from_str(include_str!("../specification/openapi.json")).unwrap();
            let name = api["paths"][format!("/v1/{route}")]["post"]["requestBody"]["content"]
                ["application/json"]["schema"]["$ref"]
                .as_str()
                .ok_or_else(|| err("REFERENCE", ""))?
                .rsplit('/')
                .next()
                .unwrap();
            let mut schema: V = serde_json::from_str(SCHEMA).unwrap();
            schema["$ref"] = format!("#/$defs/{name}").into();
            validators.insert(route.into(), jsonschema::validator_for(&schema).unwrap());
        }
        if !validators[route].is_valid(b) {
            return Err(err("SHAPE", ""));
        }
    }
    let d = &b["document"];
    if !d.is_null() {
        valid(d)?
    }
    if route == "export" {
        if (b.get("pdfMode").is_some() || b.get("pdfBleed").is_some()) && b["format"] != "pdf" {
            return Err(err("SHAPE", "/pdfMode"));
        }
        if matches!(b["pdfMode"].as_str(), Some("vector" | "vector-cmyk")) {
            return crate::vector_pdf::output(b, &expand(d)?);
        }
        if b.get("pdfBleed").is_some() {
            return Err(err("SHAPE", "/pdfBleed"));
        }
    }
    match route {
        "audit/run" | "audit/preview" | "audit/apply" => crate::audit::run(route, b),
        "frames/coverage" => crate::frames::coverage(b),
        "elements/insert" | "frames/replace" | "frames/adjust" => crate::frames::change(route, b),
        "guidelines/resolve" => crate::workflows::resolve(b),
        "guidelines/evidence" => crate::workflows::evidence(b),
        "templates/apply" => crate::template::apply_slots(b),
        "campaign/csv" => crate::workflows::csv_rows(b),
        "campaign/run" => crate::workflows::campaign(b),
        "agent/context" => crate::agent::context(b),
        "agent/tools" => Ok(crate::agent::registry()),
        "rules/compile" => crate::policy::compile_tokens(b),
        "components/identify" => crate::identity::identify(b),
        "geometry/measure" => Ok(json!({"objects":crate::measure::measure(b)?})),
        "metrics" => {
            let m = METRICS.lock().unwrap();
            Ok(json!({"engine":"rust","requests":m.0+1,"errors":m.1,"elapsedMs":m.2 as f64/1000.}))
        }
        "import" if b["format"] == "svg" => core(route, b),
        "import" if matches!(s(&b["format"]), "jpeg" | "png" | "jpg" | "webp") => {
            media::import_raster(b)
        }
        "import" => {
            let out = portable::read(b)?;
            valid(&out["document"])?;
            Ok(out)
        }
        "export" if !b["region"].is_null() || (!b["layer"].is_null() && b["format"] == "json") => {
            let mut payload = b.clone();
            let board = payload["document"]["artboards"]
                .as_array_mut()
                .unwrap()
                .iter_mut()
                .find(|x| x["id"] == b["artboard"])
                .ok_or_else(|| err("REFERENCE", "/artboard"))?;
            if let Some([x, y, w, h]) = crate::measure::rect(&b["region"]) {
                if w <= 0. || h <= 0. {
                    return Err(err("SHAPE", "/region"));
                }
                board["width"] = json!(w);
                board["height"] = json!(h);
                for n in board["children"].as_array_mut().unwrap() {
                    n["transform"][4] = json!(f(&n["transform"][4]) - x);
                    n["transform"][5] = json!(f(&n["transform"][5]) - y);
                }
            }
            if b["format"] == "json" {
                if let Some(layer) = b["layer"].as_str() {
                    board["children"] = json!([crate::engine::isolate(&board["children"], layer)
                        .ok_or_else(|| err("REFERENCE", "/layer"))?]);
                }
                payload["document"]["artboards"] = json!([board]);
                payload.as_object_mut().unwrap().remove("layer");
                payload["document"]["losses"]
                    .as_array_mut()
                    .unwrap()
                    .retain(|x| x["target"].is_null());
            }
            payload.as_object_mut().unwrap().remove("region");
            payload["embedModel"] = json!(false);
            run(route, &payload)
        }
        "export" if b["format"] == "json" => core(route, b),
        "export" => {
            let mut payload = b.clone();
            payload["document"] = expand(d)?;
            if b["format"] == "svg" {
                core(route, &payload)
            } else {
                media::output(b, &payload)
            }
        }
        "compare" => media::compare(b),
        "assets/extract" => inventory(d),
        "components/extract" => extract(b),
        "components/instantiate" => instantiate(b),
        "guidelines/infer" => infer(b),
        "guidelines/approve" => {
            let mut g = b["guide"].clone();
            if f(&b["baseVersion"]) != f(&g["version"]) {
                return Err(err("REVISION", ""));
            }
            g["approved"] = true.into();
            g["version"] = (f(&g["version"]) as u64 + 1).into();
            Ok(g)
        }
        "guidelines/preview" => preview(&b["guide"]),
        "guidelines/check" => audit(d, &b["guide"]),
        "compose" => compose(b),
        "batch" => {
            let mut results = vec![];
            for job in a(&b["jobs"]) {
                let name = s(&job["route"]);
                let result = if name == "batch" {
                    Err(err("NESTING", ""))
                } else {
                    dispatch(name, &job["payload"])
                };
                results.push(match result {
                    Ok(v) => json!({"result":v}),
                    Err(e) => json!({"error":e}),
                });
            }
            Ok(json!({"results":results}))
        }
        _ => history(route, b),
    }
}
