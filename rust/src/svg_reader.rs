use crate::svg_advanced::*;
use crate::{
    engine::{err, Reply},
    svg_geometry::*,
};
use regex::Regex;
pub fn css_property(k: &str) -> bool {
    has(&P["css"], k)
}
use roxmltree::Node;
use serde_json::{json, Value as V};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, HashMap, HashSet},
    sync::LazyLock,
};
type Attr = BTreeMap<String, String>;
static P: LazyLock<V> = LazyLock::new(|| {
    serde_json::from_str(include_str!("../specification/svg-profile.json")).unwrap()
});
static KEY: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^[a-zA-Z][a-zA-Z0-9_.-]{0,63}$").unwrap());
fn has(group: &V, k: &str) -> bool {
    group.as_array().is_some_and(|xs| xs.iter().any(|v| v == k))
}
fn get<'a>(a: &'a Attr, k: &str, default: &'a str) -> &'a str {
    a.get(k).map(String::as_str).unwrap_or(default)
}
fn tag<'a>(n: Node<'a, '_>) -> &'a str {
    match n.tag_name().namespace() {
        None | Some("http://www.w3.org/2000/svg") => n.tag_name().name(),
        _ => "foreign",
    }
}
fn color(value: &str) -> R<V> {
    if value.trim().starts_with("url(") {
        return Ok(json!({"type":"gradient","ref":reference(value)?}));
    }
    let v = value.trim().to_ascii_lowercase();
    if v == "none" {
        return Ok(V::Null);
    }
    let mut code = P["colors"][&v].as_str().unwrap_or("").to_string();
    if let Some(hex) = v.strip_prefix('#') {
        code = if hex.len() == 3 {
            hex.chars().flat_map(|c| [c, c]).collect()
        } else {
            hex.to_owned()
        };
    }
    let mut channels = vec![];
    if code.len() == 6 && code.bytes().all(|c| c.is_ascii_hexdigit()) {
        for i in [0, 2, 4] {
            channels.push(u8::from_str_radix(&code[i..i + 2], 16).unwrap() as f64 / 255.)
        }
    } else if let Some(rgb) = v.strip_prefix("rgb(").and_then(|x| x.strip_suffix(')')) {
        for t in rgb.replace(',', " ").split_whitespace() {
            channels
                .push(num(t.trim_end_matches('%'))? / if t.ends_with('%') { 100. } else { 255. })
        }
        if channels.len() != 3 {
            return Err(BAD);
        }
    } else {
        return Err("UNSUPPORTED");
    }
    Ok(json!({"type":"srgb","channels":channels}))
}
fn viewport(a: &Attr) -> R<(f64, f64, String, Mat)> {
    let v = numbers(get(a, "viewBox", ""))?;
    if !v.is_empty() && (v.len() != 4 || v[2].min(v[3]) <= 0.) {
        return Err(BAD);
    }
    let dim = |key: &str, default: f64| -> R<(f64, String)> {
        if let Some(value) = a.get(key) {
            let value = value.trim();
            for u in ["px", "mm", "pt", ""] {
                if let Some(q) = value.strip_suffix(u) {
                    return Ok((num(q)?, if u.is_empty() { "px" } else { u }.into()));
                }
            }
        }
        Ok((default, "px".into()))
    };
    let (w, u) = dim("width", *v.get(2).unwrap_or(&300.))?;
    let (h, b) = dim("height", *v.get(3).unwrap_or(&150.))?;
    if u != b || w.min(h) <= 0. {
        return Err(BAD);
    }
    let scale = match u.as_str() {
        "mm" => 96. / 25.4,
        "pt" => 96. / 72.,
        _ => 1.,
    };
    let (x, y, width, height) = if v.is_empty() {
        (0., 0., w * scale, h * scale)
    } else {
        (v[0], v[1], v[2], v[3])
    };
    let (mut sx, mut sy) = (w / width, h / height);
    match get(a, "preserveAspectRatio", "xMidYMid meet") {
        "xMidYMid" | "xMidYMid meet" => {
            sx = sx.min(sy);
            sy = sx
        }
        "none" => (),
        _ => return Err(BAD),
    }
    Ok((
        w,
        h,
        u,
        [
            sx,
            0.,
            0.,
            sy,
            (w - width * sx) / 2. - x * sx,
            (h - height * sy) / 2. - y * sy,
        ],
    ))
}
#[derive(Default)]
struct Reader {
    ids: HashSet<String>,
    serial: usize,
    rules: Vec<Rule>,
    resources: Vec<V>,
    images: Vec<V>,
    styles: Vec<V>,
    style_ids: HashMap<String, String>,
    parts: HashMap<String, String>,
    losses: Vec<V>,
    layers: Vec<String>,
    source: String,
    strict: bool,
    location: String,
    failed_feature: String,
}
impl Reader {
    fn new_id(&mut self, prefix: &str) -> String {
        loop {
            self.serial += 1;
            let id = format!("{prefix}{}", self.serial);
            if self.ids.insert(id.clone()) {
                return id;
            }
        }
    }
    fn loss(&mut self, k: &str, approx: bool) -> R<()> {
        if self.strict {
            self.failed_feature = k.to_owned();
            return Err("LOSS");
        }
        self.losses.push(json!({"feature":k.chars().take(256).collect::<String>(),"status":if approx{"approximated"}else{"discarded"},"detail":self.location.chars().take(256).collect::<String>()}));
        if self.losses.len() > 10000 {
            return Err("LIMIT");
        }
        Ok(())
    }
    fn attrs(&mut self, n: Node, parent: &Attr) -> R<Attr> {
        let mut a: Attr = parent
            .iter()
            .filter(|(k, _)| has(&P["inherited"], k) || k.as_str() == "space")
            .map(|(k, v)| (k.clone(), v.clone()))
            .collect();
        let mut raw: Attr = n
            .attributes()
            .map(|x| (x.name().to_owned(), x.value().to_owned()))
            .collect();
        let mut dropped = vec![];
        cascade(&self.rules, tag(n), &mut raw, &mut dropped)?;
        for prop in dropped {
            self.loss(&prop, false)?
        }
        for k in raw.keys() {
            if k.is_empty() {
                return Err(BAD);
            }
            if has(&P["inherited"], k) && raw[k].len() > 1024 {
                return Err("LIMIT");
            }
            if !has(&P["common"], k) && !has(&P["inherited"], k) && !has(&P["attrs"][tag(n)], k) {
                self.loss(k, false)?
            }
        }
        a.extend(raw);
        Ok(a)
    }
    fn style(&mut self, a: &Attr) -> R<String> {
        let mut val = json!({"fill":color(get(a,"fill","black"))?});
        let stroke = color(get(a, "stroke", "none"))?;
        if !stroke.is_null() {
            let width = length(get(a, "stroke-width", "1"))?;
            if width != 0. {
                val["stroke"] = json!({"color":stroke,"width":width,"cap":get(a,"stroke-linecap","butt"),"join":get(a,"stroke-linejoin","miter")});
            }
        }
        for (prop, field) in [
            ("fill-opacity", "fillOpacity"),
            ("stroke-opacity", "strokeOpacity"),
        ] {
            if let Some(value) = a.get(prop) {
                val[field] = fraction(value)?.into()
            }
        }
        let sig = val.to_string();
        if let Some(id) = self.style_ids.get(&sig) {
            return Ok(id.clone());
        }
        let id = self.new_id("style");
        val["id"] = id.clone().into();
        self.styles.push(val);
        self.style_ids.insert(sig, id.clone());
        Ok(id)
    }
    fn children(&mut self, n: Node, a: &Attr, base: Option<Mat>, definition: bool) -> R<Vec<V>> {
        let mut result = vec![];
        for child in n.children().filter(Node::is_element) {
            if let Some(v) = self.node(child, a, base, definition)? {
                result.push(v)
            }
        }
        Ok(result)
    }
    fn shape(&mut self, n: Node, k: &str, a: &Attr) -> R<V> {
        let q = |key: &str| length(get(a, key, "0"));
        let mut c = match k {
            "text" => {
                if n.children().any(|e| e.is_element()) {
                    return Err("UNSUPPORTED");
                }
                let value: String = n
                    .children()
                    .filter(Node::is_text)
                    .filter_map(|v| v.text())
                    .collect();
                let value = if get(a, "space", "default") == "preserve" {
                    value
                } else {
                    value.split_ascii_whitespace().collect::<Vec<_>>().join(" ")
                };
                json!({"type":"text","value":value,"family":get(a,"font-family","serif"),"fontSize":length(get(a,"font-size","16"))?})
            }
            "rect" => {
                let (w, h) = (q("width")?, q("height")?);
                let mut rect = json!({"type":"rect","width":w,"height":h});
                if a.contains_key("rx") || a.contains_key("ry") {
                    let rx = q(if a.contains_key("rx") { "rx" } else { "ry" })?;
                    let ry = q(if a.contains_key("ry") { "ry" } else { "rx" })?;
                    if rx.min(ry) < 0. {
                        return Err("SHAPE");
                    }
                    rect["rx"] = rx.min(w / 2.).into();
                    rect["ry"] = ry.min(h / 2.).into();
                }
                rect
            }
            _ => {
                let cmd = match k {
                    "path" => path(get(a, "d", ""))?,
                    "circle" | "ellipse" => ellipse(
                        q("cx")?,
                        q("cy")?,
                        q(if k == "circle" { "r" } else { "rx" })?,
                        q(if k == "circle" { "r" } else { "ry" })?,
                    )?,
                    _ => {
                        let pts = if k == "line" {
                            vec![q("x1")?, q("y1")?, q("x2")?, q("y2")?]
                        } else {
                            numbers(get(a, "points", ""))?
                        };
                        if pts.len() < 4 || pts.len() % 2 != 0 {
                            return Err(BAD);
                        }
                        let mut seq: Vec<V> = pts
                            .chunks_exact(2)
                            .enumerate()
                            .map(|(i, p)| json!({"type":if i==0{"M"}else{"L"},"points":p}))
                            .collect();
                        if k == "polygon" {
                            seq.push(json!({"type":"Z","points":[]}))
                        }
                        seq
                    }
                };
                json!({"type":"path","commands":cmd,"fillRule":get(a,"fill-rule","nonzero")})
            }
        };
        c["style"] = self.style(a)?.into();
        Ok(c)
    }
    fn node(
        &mut self,
        n: Node,
        parent: &Attr,
        base: Option<Mat>,
        definition: bool,
    ) -> R<Option<V>> {
        let k = tag(n);
        self.location = match n.attribute("id") {
            Some(id) if !id.is_empty() => format!("{k}#{id}"),
            _ => k.to_owned(),
        };
        if matches!(k, "style" | "defs" | "title" | "desc" | "metadata") {
            return Ok(None);
        }
        if P["attrs"][k].is_null() || matches!(k, "svg" | "stop") || !P["resources"][k].is_null() {
            self.loss(k, false)?;
            return Ok(None);
        }
        let a = self.attrs(n, parent)?;
        let oid = get(&a, "id", "");
        let key = if KEY.is_match(oid) {
            oid.to_owned()
        } else {
            self.new_id("node")
        };
        let name = ["label", "data-name", "id"]
            .iter()
            .map(|p| get(&a, p, ""))
            .find(|x| !x.is_empty())
            .unwrap_or(&key);
        let mut t = transform(get(&a, "transform", ""))?;
        if let Some(m) = base {
            t = mul(m, t)
        }
        if matches!(k, "image" | "rect" | "text" | "use") {
            t = mul(
                t,
                tr(length(get(&a, "x", "0"))?, length(get(&a, "y", "0"))?),
            )
        }
        let content = match k {
            "g" => {
                let layer =
                    get(&a, "groupmode", "") == "layer" || get(&a, "data-kind", "") == "layer";
                if layer && !definition {
                    self.layers.push(key.clone())
                }
                json!({"type":if layer{"layer"}else{"group"},"children":self.children(n,&a,None,definition)?})
            }
            "image" => {
                let data = get(&a, "href", "");
                let hash = match embedded(data) {
                    Ok(h) => h,
                    Err("UNSUPPORTED") => {
                        self.loss("image", false)?;
                        return Ok(None);
                    }
                    Err(e) => return Err(e),
                };
                let asset = if let Some(item) = self.images.iter().find(|v| v["sha256"] == hash) {
                    item["id"].clone()
                } else {
                    let key = self.new_id("image");
                    self.images
                        .push(json!({"id":key,"kind":"image","data":data,"sha256":hash}));
                    key.into()
                };
                json!({"type":"image","asset":asset,"width":length(get(&a,"width","0"))?,"height":length(get(&a,"height","0"))?,"aspect":get(&a,"preserveAspectRatio","xMidYMid meet")})
            }
            "use" => {
                if definition {
                    return Err("NESTING");
                }
                let id = get(&a, "href", "").strip_prefix('#').ok_or("REFERENCE")?;
                let part = self.parts.get(id).ok_or("REFERENCE")?.clone();
                if a.keys().any(|k| has(&P["inherited"], k)) {
                    self.loss("use-style", false)?
                }
                json!({"type":"instance","component":part})
            }
            _ => match self.shape(n, k, &a) {
                Err("UNSUPPORTED") => {
                    self.loss(k, false)?;
                    return Ok(None);
                }
                other => other?,
            },
        };
        let mut result = json!({"id":key,"name":name,"transform":t,"visible":get(&a,"display","")!="none"&&get(&a,"visibility","")!="hidden","opacity":fraction(get(&a,"opacity","1"))?,"locked":false,"content":content,"origin":{"source":self.source,"method":"native","locator":if oid.is_empty(){&key}else{oid}}});
        for (prop, field) in [("mask", "mask"), ("clip-path", "clipPath")] {
            let v = get(&a, prop, "none");
            if v != "none" {
                match reference(v) {
                    Ok(id) => result[field] = id.into(),
                    Err(_) => self.loss(prop, false)?,
                }
            }
        }
        if let Some(rule) = a.get("clip-rule") {
            result["clipRule"] = rule.clone().into()
        }
        Ok(Some(result))
    }
    fn resource(&mut self, n: Node) -> R<()> {
        let k = tag(n);
        let attrs = self.attrs(n, &Attr::new())?;
        let id = get(&attrs, "id", "");
        if !KEY.is_match(id) {
            return Err(BAD);
        }
        let props: Attr = attrs
            .iter()
            .filter(|(name, _)| has(&P["resources"][k], name))
            .map(|(k, v)| (k.clone(), v.clone()))
            .collect();
        let mut item = json!({"id":id,"type":k,"attrs":props});
        if k.ends_with("Gradient") {
            let mut stops = vec![];
            for child in n.children().filter(Node::is_element) {
                if tag(child) != "stop" {
                    self.loss(tag(child), false)?;
                    continue;
                }
                let values = self.attrs(child, &Attr::new())?;
                let paint = match color(get(&values, "stop-color", "black")) {
                    Ok(v) if v["type"] == "srgb" => v,
                    Ok(_) | Err("UNSUPPORTED") => {
                        self.loss("stop-color", false)?;
                        continue;
                    }
                    Err(e) => return Err(e),
                };
                stops.push(json!({"offset":fraction(get(&values,"offset","0"))?,"opacity":fraction(get(&values,"stop-opacity","1"))?,"color":paint}));
            }
            if stops.is_empty() {
                return Err(BAD);
            }
            item["stops"] = stops.into();
        } else {
            item["children"] = self.children(n, &attrs, None, true)?.into()
        }
        self.resources.push(item);
        Ok(())
    }
    fn read(&mut self, raw: &str) -> R<V> {
        if raw.len() > 2097152 {
            return Err("LIMIT");
        }
        if raw.contains("<!DOCTYPE") || raw.contains("<!ENTITY") {
            return Err(BAD);
        }
        let doc = roxmltree::Document::parse(raw).map_err(|_| BAD)?;
        let root = doc.root_element();
        if tag(root) != "svg" {
            return Err(BAD);
        }
        for (i, n) in root.descendants().filter(Node::is_element).enumerate() {
            if i >= 10000 || n.ancestors().take(35).count() > 34 {
                return Err("LIMIT");
            }
            if let Some(id) = n.attribute("id") {
                if !id.is_empty() && !self.ids.insert(id.into()) {
                    return Err("DUPLICATE");
                }
            }
            if matches!(tag(n), "script" | "foreignObject")
                || n.attributes()
                    .any(|x| x.name().to_ascii_lowercase().starts_with("on"))
            {
                return Err(BAD);
            }
        }
        let css = root
            .descendants()
            .filter(|e| e.is_element() && tag(*e) == "style")
            .map(|e| e.text().unwrap_or(""))
            .collect::<Vec<_>>()
            .join("\n");
        let mut dropped = vec![];
        self.rules = stylesheet(&css, &mut dropped)?;
        for name in dropped {
            self.loss(&name, false)?
        }
        self.source = self.new_id("source");
        let a = self.attrs(root, &Attr::new())?;
        let (w, h, u, m) = viewport(&a)?;
        let base = mul(m, transform(get(&a, "transform", ""))?);
        let mut components = vec![];
        for defs in root
            .children()
            .filter(|e| e.is_element() && tag(*e) == "defs")
        {
            for n in defs.children().filter(Node::is_element) {
                self.location = tag(n).to_owned();
                if !P["resources"][tag(n)].is_null() {
                    self.resource(n)?;
                    continue;
                }
                let oid = n.attribute("id").unwrap_or("");
                if oid.is_empty() || P["attrs"][tag(n)].is_null() {
                    self.loss(tag(n), false)?;
                    continue;
                }
                let key = if KEY.is_match(oid) {
                    oid.to_owned()
                } else {
                    self.new_id("part")
                };
                self.parts.insert(oid.into(), key.clone());
                let children = if tag(n) == "g" && n.attributes().len() == 1 {
                    self.children(n, &a, None, true)?
                } else if let Some(mut v) = self.node(n, &a, None, true)? {
                    v["id"] = self.new_id("shape").into();
                    vec![v]
                } else {
                    vec![]
                };
                if !children.is_empty() {
                    components.push(json!({"id":key,"version":1,"children":children}))
                } else {
                    self.parts.remove(oid);
                }
            }
        }
        let nodes = self.children(root, &a, Some(base), false)?;
        if a.contains_key("opacity") || a.contains_key("display") {
            self.location = "svg".into();
            self.loss("root-style", false)?
        }
        let id = self.new_id("doc");
        let board = self.new_id("board");
        let mut document = json!({"schemaVersion":"0.2.0","resources":self.resources,"id":id,"revision":0,"unit":u,"artboards":[{"id":board,"name":"SVG","width":w,"height":h,"children":nodes}],"styles":self.styles,"components":components,"losses":self.losses,"assets":[{"id":self.source,"kind":"source","sha256":format!("{:x}",Sha256::digest(raw.as_bytes()))}]});
        document["assets"]
            .as_array_mut()
            .unwrap()
            .append(&mut self.images);
        Ok(json!({"document":document,"layers":self.layers}))
    }
}
pub fn read(b: &V) -> Reply {
    let mut reader = Reader {
        location: "svg".into(),
        strict: b["strict"] == true,
        ..Default::default()
    };
    reader.read(b["data"].as_str().unwrap()).map_err(|code| {
        let mut e = err(code, "/data");
        if code == "LOSS" {
            e["message"] = format!("{} / {}", reader.location, reader.failed_feature)
                .chars()
                .take(256)
                .collect::<String>()
                .into()
        }
        e
    })
}
