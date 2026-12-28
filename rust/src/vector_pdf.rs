//! Opaque path graphics with physical dimensions, RGB/CMYK and no model attachments.
use crate::{engine::*, pipeline::find, portable::serialize};
use base64::{engine::general_purpose::STANDARD, Engine};
use serde_json::{json, Value as V};
use std::collections::HashMap;
type Result<T> = std::result::Result<T, V>;

fn number(v: f64) -> Result<String> {
    if v.abs() > 1e9 {
        return Err(err("LIMIT", "/pdf"));
    }
    let text = format!("{v:.9}");
    let value = text.trim_end_matches('0').trim_end_matches('.');
    if matches!(value, "0" | "-0") {
        if v.abs() >= 1e-13 {
            return Err(err("LOSS", "/pdf/precision"));
        }
        Ok("0".into())
    } else {
        Ok(value.into())
    }
}
struct Canvas<'a> {
    data: String,
    count: usize,
    styles: HashMap<&'a str, &'a V>,
    parts: HashMap<&'a str, &'a V>,
    cmyk: bool,
}
impl<'a> Canvas<'a> {
    fn emit(&mut self, op: &str, args: &[f64]) -> Result<()> {
        if self.data.len() > 12_000_000 {
            return Err(err("LIMIT", "/pdf"));
        }
        for x in args {
            self.data.push_str(&number(*x)?);
            self.data.push(' ');
        }
        self.data.push_str(op);
        self.data.push('\n');
        Ok(())
    }
    fn paint(&mut self, value: &V, stroke: bool, key: &str) -> Result<()> {
        let op = match s(&value["type"]) {
            "srgb" if !self.cmyk => {
                if stroke {
                    "RG"
                } else {
                    "rg"
                }
            }
            "cmyk" => {
                if stroke {
                    "K"
                } else {
                    "k"
                }
            }
            _ => return Err(err("LOSS", &format!("/nodes/{key}/color"))),
        };
        self.emit(op, &a(&value["channels"]).iter().map(f).collect::<Vec<_>>())
    }
    fn visit(&mut self, n: &V, depth: usize) -> Result<()> {
        self.count += 1;
        if self.count > 100000 || depth > 96 {
            return Err(err("LIMIT", "/pdf"));
        }
        if n["visible"] == false || f(&n["opacity"]) == 0. {
            return Ok(());
        }
        let key = s(&n["id"]);
        let c = &n["content"];
        let kind = s(&c["type"]);
        let loss = |field: &str| err("LOSS", &format!("/nodes/{key}/{field}"));
        if f(&n["opacity"]) != 1.
            || !a(&n["effects"]).is_empty()
            || !n["clipPath"].is_null()
            || !n["mask"].is_null()
        {
            return Err(loss("appearance"));
        }
        let m: Vec<_> = a(&n["transform"]).iter().map(f).collect();
        if (m[0] * m[3] - m[1] * m[2]).abs() < 1e-12 {
            return Err(loss("transform"));
        }
        self.emit("q", &[])?;
        self.emit("cm", &m)?;
        match kind {
            "layer" | "group" | "instance" => {
                let children = if kind == "instance" {
                    self.parts[s(&c["component"])]
                } else {
                    &c["children"]
                };
                for child in a(children) {
                    self.visit(child, depth + 1)?;
                }
            }
            "rect" | "path" => {
                let style = self.styles[s(&c["style"])];
                let fo = style["fillOpacity"].as_f64().unwrap_or(1.);
                let so = style["strokeOpacity"].as_f64().unwrap_or(1.);
                let fill = fo > 0. && !style["fill"].is_null();
                let stroke = so > 0. && !style["stroke"].is_null();
                if (fill && fo != 1.) || (stroke && so != 1.) {
                    return Err(loss("opacity"));
                }
                if fill {
                    self.paint(&style["fill"], false, key)?;
                }
                if stroke {
                    let pen = &style["stroke"];
                    self.paint(&pen["color"], true, key)?;
                    self.emit("w", &[f(&pen["width"])])?;
                    self.emit(
                        "J",
                        &[match pen["cap"].as_str() {
                            Some("butt") => 0.,
                            Some("square") => 2.,
                            _ => 1.,
                        }],
                    )?;
                    self.emit(
                        "j",
                        &[match pen["join"].as_str() {
                            Some("miter") => 0.,
                            Some("bevel") => 2.,
                            _ => 1.,
                        }],
                    )?;
                    self.emit("M", &[4.])?;
                }
                if fill || stroke {
                    if kind == "rect" {
                        if ["rx", "ry"]
                            .iter()
                            .any(|k| c[*k].as_f64().unwrap_or(0.) > 0.)
                        {
                            return Err(loss("radius"));
                        }
                        self.emit("re", &[0., 0., f(&c["width"]), f(&c["height"])])?;
                    } else {
                        for cmd in a(&c["commands"]) {
                            let op = match s(&cmd["type"]) {
                                "M" => "m",
                                "L" => "l",
                                "C" => "c",
                                "Z" => "h",
                                _ => return Err(loss("arc")),
                            };
                            self.emit(op, &a(&cmd["points"]).iter().map(f).collect::<Vec<_>>())?;
                        }
                    }
                    let op = match (fill, stroke, c["fillRule"] == "evenodd") {
                        (false, _, _) => "S",
                        (_, true, true) => "B*",
                        (_, true, false) => "B",
                        (_, false, true) => "f*",
                        _ => "f",
                    };
                    self.emit(op, &[])?;
                }
            }
            _ => return Err(loss(kind)),
        }
        self.emit("Q", &[])
    }
}
pub fn output(b: &V, d: &V) -> Reply {
    if b["embedModel"] == true
        || ["region", "width", "background"]
            .iter()
            .any(|k| b.get(*k).is_some())
    {
        return Err(err("SHAPE", "/pdfMode"));
    }
    if b["strict"] == true && !a(&d["losses"]).is_empty() {
        return Err(err("LOSS", "/strict"));
    }
    let board = find(&d["artboards"], &b["artboard"])?;
    let isolated;
    let children = if let Some(layer) = b["layer"].as_str() {
        isolated =
            vec![isolate(&board["children"], layer).ok_or_else(|| err("REFERENCE", "/layer"))?];
        &isolated[..]
    } else {
        a(&board["children"])
    };
    let scale = match s(&d["unit"]) {
        "pt" => 1.,
        "px" => 0.75,
        _ => 72. / 25.4,
    };
    let (width, height) = (f(&board["width"]) * scale, f(&board["height"]) * scale);
    let bleed = b["pdfBleed"].as_f64().unwrap_or(0.) * scale;
    if 2. * bleed >= width.min(height) || width.max(height) > 14400. {
        return Err(err("SHAPE", "/pdfBleed"));
    }
    let mut canvas = Canvas {
        data: String::new(),
        count: 0,
        styles: a(&d["styles"]).iter().map(|v| (s(&v["id"]), v)).collect(),
        parts: a(&d["components"])
            .iter()
            .map(|v| (s(&v["id"]), &v["children"]))
            .collect(),
        cmyk: b["pdfMode"] == "vector-cmyk",
    };
    canvas.emit("q", &[])?;
    canvas.emit("cm", &[scale, 0., 0., -scale, 0., height])?;
    for child in children {
        canvas.visit(child, 0)?;
    }
    canvas.emit("Q", &[])?;
    let (w, h) = (number(width)?, number(height)?);
    let trim = [bleed, bleed, width - bleed, height - bleed]
        .into_iter()
        .map(number)
        .collect::<Result<Vec<_>>>()?
        .join(" ");
    let objects=vec![
 b"<< /Type /Catalog /Pages 2 0 R >>".to_vec(),
 b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>".to_vec(),
 format!("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w} {h}] /BleedBox [0 0 {w} {h}] /TrimBox [{trim}] /Contents 4 0 R /Resources << >> >>").into_bytes(),
 format!("<< /Length {} >>\nstream\n{}\nendstream",canvas.data.len(),canvas.data).into_bytes()
 ];
    let raw = serialize(&objects);
    if raw.len() > 12582912 {
        return Err(err("LIMIT", "/pdf"));
    }
    Ok(
        json!({"mediaType":"application/pdf","encoding":"base64","backend":"vector-pdf","data":STANDARD.encode(raw),"losses":d["losses"]}),
    )
}
