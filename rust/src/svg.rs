use crate::engine::*;
use serde_json::{json, Value as V};
use std::collections::{BTreeSet, HashMap};
fn xml(v: &V) -> Result<String, V> {
    let raw = s(v);
    if raw.chars().any(|c| {
        (c < ' ' && !matches!(c, '\t' | '\n' | '\r')) || matches!(c, '\u{ffff}' | '\u{fffe}')
    }) {
        return Err(err("SHAPE", ""));
    }
    Ok(raw
        .replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&#x27;"))
}
fn nums(v: &V) -> String {
    a(v).iter()
        .map(|n| {
            if f(n) == 0. {
                String::from("0")
            } else {
                f(n).to_string()
            }
        })
        .collect::<Vec<_>>()
        .join(" ")
}
struct Writer<'a> {
    styles: HashMap<&'a str, &'a V>,
    losses: Vec<V>,
    used: BTreeSet<String>,
    needed: BTreeSet<String>,
    images: HashMap<&'a str, &'a V>,
    image_bytes: usize,
    filters: String,
}
impl Writer<'_> {
    fn loss(&mut self, n: &V, feature: &str) {
        self.losses
            .push(json!({"target":n["id"],"feature":feature,"status":"discarded","detail":"SVG"}))
    }
    fn paint(&mut self, n: &V, color: &V) -> String {
        if color.is_null() {
            return "none".into();
        }
        if color["type"] == "gradient" {
            let id = s(&color["ref"]);
            self.needed.insert(id.to_owned());
            return format!("url(#{id})");
        }
        if color["type"] == "cmyk"
            && matches!(n["origin"]["method"].as_str(), Some("native" | "pdf"))
        {
            self.losses.push(json!({"target":n["id"],"feature":"CMYK-approximation","status":"approximated","detail":"SVG"}));
            let ch = a(&color["channels"]);
            let k = f(&ch[3]);
            return format!(
                "rgb({})",
                ch[..3]
                    .iter()
                    .map(|x| format!("{}%", (1. - f(x)) * (1. - k) * 100.))
                    .collect::<Vec<_>>()
                    .join(",")
            );
        }
        if color["type"] != "srgb" {
            self.loss(n, "color");
            return "none".into();
        }
        format!(
            "rgb({})",
            a(&color["channels"])
                .iter()
                .map(|x| format!("{}%", f(x) * 100.))
                .collect::<Vec<_>>()
                .join(",")
        )
    }
    fn children(&mut self, nodes: &V) -> Result<String, V> {
        a(nodes).iter().map(|n| self.draw(n)).collect()
    }
    fn resource(&mut self, r: &V) -> Result<String, V> {
        let kind = s(&r["type"]);
        let mut out = format!("<{kind} id=\"{}\"", s(&r["id"]));
        for (name, value) in r["attrs"].as_object().unwrap() {
            out += &format!(" {name}=\"{}\"", xml(value)?)
        }
        out.push('>');
        if r["stops"].is_array() {
            for stop in a(&r["stops"]) {
                out += &format!(
                    "<stop offset=\"{}\" stop-color=\"{}\" stop-opacity=\"{}\"/>",
                    f(&stop["offset"]),
                    self.paint(r, &stop["color"]),
                    f(&stop["opacity"])
                );
            }
        } else {
            out += &self.children(&r["children"])?
        }
        out += &format!("</{kind}>");
        Ok(out)
    }
    fn draw(&mut self, n: &V) -> Result<String, V> {
        let c = &n["content"];
        let k = s(&c["type"]);
        let mut attrs = format!(
            "id=\"{}\" data-kind=\"{k}\" data-name=\"{}\" transform=\"matrix({})\" opacity=\"{}\"",
            s(&n["id"]),
            xml(&n["name"])?,
            nums(&n["transform"]),
            f(&n["opacity"])
        );
        for key in ["rx", "ry"] {
            if let Some(v) = c[key].as_f64() {
                attrs += &format!(" {key}=\"{v}\"")
            }
        }
        if !a(&n["effects"]).is_empty() {
            attrs += &format!(r##" filter="url(#fx:{})""##, s(&n["id"]));
            self.filters += &crate::appearance::filters(n);
        }
        if k == "text" {
            attrs += &crate::appearance::typography(c)
        }
        for (field, prop) in [("mask", "mask"), ("clipPath", "clip-path")] {
            if let Some(id) = n[field].as_str() {
                self.needed.insert(id.to_owned());
                attrs += &format!(" {prop}=\"url(#{id})\"");
            }
        }
        if let Some(rule) = n["clipRule"].as_str() {
            attrs += &format!(" clip-rule=\"{rule}\"")
        }
        if n["visible"] == false {
            attrs.push_str(" display=\"none\"")
        }
        match k {
            "layer" | "group" => {
                return Ok(format!("<g {attrs}>{}</g>", self.children(&c["children"])?))
            }
            "instance" => {
                let id = s(&c["component"]);
                self.used.insert(id.to_owned());
                return Ok(format!("<use {attrs} href=\"#{id}\"/>"));
            }
            "image" if self.images.contains_key(s(&c["asset"])) => {
                let data = self.images[s(&c["asset"])];
                self.image_bytes += s(data).len();
                if self.image_bytes > 16777216 {
                    return Err(err("LIMIT", ""));
                }
                return Ok(format!("<image {attrs} width=\"{}\" height=\"{}\" preserveAspectRatio=\"{}\" href=\"{}\"/>",f(&c["width"]),f(&c["height"]),c["aspect"].as_str().unwrap_or("xMidYMid meet"),xml(data)?));
            }
            "opaque" | "image" => {
                self.loss(n, k);
                return Ok(String::new());
            }
            _ => (),
        }
        let style = self.styles[s(&c["style"])];
        attrs += &format!(" fill=\"{}\"", self.paint(n, &style["fill"]));
        for (field, prop) in [
            ("fillOpacity", "fill-opacity"),
            ("strokeOpacity", "stroke-opacity"),
        ] {
            if let Some(value) = style[field].as_f64() {
                attrs += &format!(" {prop}=\"{value}\"")
            }
        }
        let st = &style["stroke"];
        if !st.is_null() {
            attrs += &format!(
                " stroke=\"{}\" stroke-width=\"{}\" stroke-linecap=\"{}\" stroke-linejoin=\"{}\"",
                self.paint(n, &st["color"]),
                f(&st["width"]),
                st["cap"].as_str().unwrap_or("round"),
                st["join"].as_str().unwrap_or("round")
            )
        }
        Ok(match k{
 "rect"=>format!("<rect {attrs} width=\"{}\" height=\"{}\"/>",f(&c["width"]),f(&c["height"])),
 "text"=>format!("<text {attrs} font-family=\"{}\" font-size=\"{}\" xml:space=\"preserve\">{}</text>",xml(&c["family"])?,f(&c["fontSize"]),xml(&c["value"])?),
 _=>{
 let path=a(&c["commands"]).iter().map(|cmd|format!("{}{}",s(&cmd["type"]),nums(&cmd["points"]))).collect::<Vec<_>>().join(" ");
 format!("<path {attrs} fill-rule=\"{}\" d=\"{path}\"/>",s(&c["fillRule"]))}
 })
    }
}
pub fn export(d: &V, b: &V, strict: bool) -> Reply {
    let mut writer = Writer {
        styles: a(&d["styles"]).iter().map(|v| (s(&v["id"]), v)).collect(),
        losses: a(&d["losses"]).to_vec(),
        used: BTreeSet::new(),
        needed: BTreeSet::new(),
        images: a(&d["assets"])
            .iter()
            .filter(|x| x["data"].is_string())
            .map(|x| (s(&x["id"]), &x["data"]))
            .collect(),
        image_bytes: 0,
        filters: String::new(),
    };
    let body = writer.children(&b["children"])?;
    let parts: HashMap<_, _> = a(&d["components"])
        .iter()
        .map(|v| (s(&v["id"]), &v["children"]))
        .collect();
    let mut defs = String::new();
    for id in std::mem::take(&mut writer.used) {
        defs += &format!(
            "<g id=\"{id}\">{}</g>",
            writer.children(parts[id.as_str()])?
        );
    }
    let mut effects = String::new();
    let mut gradients = String::new();
    for r in a(&d["resources"]) {
        if r["children"].is_array() && writer.needed.contains(s(&r["id"])) {
            effects += &writer.resource(r)?
        }
    }
    for r in a(&d["resources"]) {
        if r["stops"].is_array() && writer.needed.contains(s(&r["id"])) {
            gradients += &writer.resource(r)?
        }
    }
    let defs = gradients + &effects + &defs + &writer.filters;
    if strict && !writer.losses.is_empty() {
        return Err(err("LOSS", "/strict"));
    }
    let (w, h, u) = (f(&b["width"]), f(&b["height"]), s(&d["unit"]));
    let data=format!("<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"{w}{u}\" height=\"{h}{u}\" viewBox=\"0 0 {w} {h}\"><defs>{defs}</defs>{body}</svg>");
    Ok(json!({"mediaType":"image/svg+xml","data":data,"losses":writer.losses}))
}
