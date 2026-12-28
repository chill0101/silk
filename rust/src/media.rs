use crate::{
    engine::*,
    pipeline::{expand, find, nodes, valid},
    portable,
};
use base64::{engine::general_purpose::STANDARD, Engine};
use resvg::{
    tiny_skia::{Color, Pixmap, Transform},
    usvg,
};
use serde_json::{json, Value as V};
use std::{
    collections::{BTreeSet, HashMap},
    sync::LazyLock,
};

static OPTIONS: LazyLock<std::sync::RwLock<usvg::Options<'static>>> = LazyLock::new(|| {
    let mut opts = usvg::Options::default();
    #[cfg(not(target_arch = "wasm32"))]
    opts.fontdb_mut().load_system_fonts();
    opts.fontdb_mut().set_sans_serif_family("Liberation Sans");
    std::sync::RwLock::new(opts)
});
fn native(d: &V, b: &V, pix: &mut Pixmap) -> bool {
    let (w, h) = (pix.width(), pix.height());
    if f(&b["width"]) != w as f64 || f(&b["height"]) != h as f64 {
        return false;
    }
    for n in a(&b["children"]) {
        if n["visible"] == false {
            continue;
        }
        let c = &n["content"];
        let t = &n["transform"];
        if c["type"] != "rect"
            || c["rx"].is_number()
            || c["ry"].is_number()
            || !a(&n["effects"]).is_empty()
            || !n["mask"].is_null()
            || !n["clipPath"].is_null()
            || f(&n["opacity"]) != 1.
            || (0..4).any(|i| f(&t[i]) != [1., 0., 0., 1.][i])
        {
            return false;
        }
        let Ok(st) = find(&d["styles"], &c["style"]) else {
            return false;
        };
        if !st["stroke"].is_null()
            || st["fillOpacity"].as_f64().unwrap_or(1.) != 1.
            || st["fill"]["type"] != "srgb"
        {
            return false;
        }
        let [x, y, ww, hh] = [f(&t[4]), f(&t[5]), f(&c["width"]), f(&c["height"])];
        if [x, y, ww, hh].iter().any(|v| v.fract() != 0.) {
            return false;
        }
        let left = x.max(0.) as usize;
        let right = (x + ww).min(w as f64) as usize;
        if left >= right {
            continue;
        }
        let rgb = &st["fill"]["channels"];
        let color = [
            (f(&rgb[0]) * 255.).round() as u8,
            (f(&rgb[1]) * 255.).round() as u8,
            (f(&rgb[2]) * 255.).round() as u8,
            255,
        ];
        for j in y.max(0.) as usize..(y + hh).min(h as f64) as usize {
            let off = j * w as usize;
            for pixel in pix.data_mut()[(off + left) * 4..(off + right) * 4].chunks_exact_mut(4) {
                pixel.copy_from_slice(&color)
            }
        }
    }
    true
}
pub(crate) fn render(b: &V) -> Result<(Pixmap, V, &'static str), V> {
    let d = &b["document"];
    let board = find(&d["artboards"], &b["artboard"])?;
    let units = match s(&d["unit"]) {
        "mm" => 96. / 25.4,
        "pt" => 96. / 72.,
        _ => 1.,
    };
    let w = b["width"]
        .as_f64()
        .unwrap_or((f(&board["width"]) * units).round().max(1.)) as u32;
    let h = (w as f64 * f(&board["height"]) / f(&board["width"]))
        .round()
        .max(1.) as u32;
    if w.max(h) > 4096 || w * h > 8388608 {
        return Err(err("LIMIT", ""));
    }
    let mut req = b.clone();
    req["format"] = "svg".into();
    let svg = core("export", &req)?;
    let mut pix = Pixmap::new(w, h).ok_or_else(|| err("LIMIT", ""))?;
    let bg = if let Some(value) = b["background"].as_str() {
        let rgb = u32::from_str_radix(&value[1..], 16).map_err(|_| err("SHAPE", ""))?;
        Color::from_rgba8((rgb >> 16) as u8, (rgb >> 8) as u8, rgb as u8, 255)
    } else {
        Color::TRANSPARENT
    };
    pix.fill(bg);
    if b["layer"].is_null() && native(d, board, &mut pix) {
        return Ok((pix, svg["losses"].clone(), "native"));
    }
    pix.fill(bg);
    static FAMILY: LazyLock<regex::Regex> =
        LazyLock::new(|| regex::Regex::new(r#" font-family="([^"]*)""#).unwrap());
    let xml = FAMILY.replace_all(
        s(&svg["data"]),
        r#" font-family="${1}, Liberation Sans, sans-serif""#,
    );
    let tree = usvg::Tree::from_str(&xml, &OPTIONS.read().unwrap())
        .map_err(|_| err("OPERATION", "/render"))?;
    let t = Transform::from_scale(
        w as f32 / tree.size().width(),
        h as f32 / tree.size().height(),
    );
    resvg::render(&tree, t, &mut pix.as_mut());
    Ok((pix, svg["losses"].clone(), "resvg"))
}
pub fn import_raster(b: &V) -> Reply {
    use image::{ImageFormat, ImageReader};
    use std::io::Cursor;
    let bad = || err("SHAPE", "/data");
    let mut bytes = STANDARD.decode(s(&b["data"])).map_err(|_| bad())?;
    let fmt = match s(&b["format"]) {
        "jpeg" | "jpg" => ImageFormat::Jpeg,
        "webp" => ImageFormat::WebP,
        _ => ImageFormat::Png,
    };
    if image::guess_format(&bytes).map_err(|_| bad())? != fmt {
        return Err(bad());
    }
    let (w, h) = ImageReader::with_format(Cursor::new(&bytes), fmt)
        .into_dimensions()
        .map_err(|_| bad())?;
    if w.max(h) > 8192 || w * h > 16777216 {
        return Err(err("LIMIT", "/data"));
    }
    if (fmt == ImageFormat::WebP
        && bytes.get(12..16) == Some(b"VP8X")
        && bytes.get(20).is_some_and(|v| v & 2 != 0))
        || (fmt == ImageFormat::Png
            && bytes
                .windows(4)
                .take_while(|w| *w != b"IDAT")
                .any(|w| w == b"acTL"))
    {
        return Err(err("OPERATION", "/data"));
    }
    let im = image::load_from_memory_with_format(&bytes, fmt).map_err(|_| bad())?;
    if fmt == ImageFormat::WebP {
        bytes.clear();
        im.write_to(&mut Cursor::new(&mut bytes), ImageFormat::Png)
            .map_err(|_| bad())?;
    }
    let mime = if fmt == ImageFormat::Jpeg {
        "jpeg"
    } else {
        "png"
    };
    let uri = format!("data:image/{mime};base64,{}", STANDARD.encode(&bytes));
    if uri.len() > 2097152 {
        return Err(err("LIMIT", "/data"));
    }
    let mut doc = crate::Design::new(w as f64, h as f64)
        .map_err(|x| x.0)?
        .document;
    doc["assets"] =
        json!([{"id":"pixels","kind":"image","sha256":crate::project::digest(&bytes),"data":uri}]);
    let img = crate::pipeline::node(
        "image",
        json!({"type":"image","asset":"pixels","width":w,"height":h}),
        0.,
        0.,
    );
    doc["artboards"][0]["children"] = json!([crate::pipeline::node(
        "raster",
        json!({"type":"layer","children":[img]}),
        0.,
        0.
    )]);
    valid(&doc)?;
    Ok(
        json!({"document":doc,"layers":["raster"],"inspection":{"source":"raster","inventory":"flattened","recoveredLayers":0}}),
    )
}
pub fn output(b: &V, payload: &V) -> Reply {
    let (pix, losses, backend) = render(payload)?;
    #[cfg(target_arch = "wasm32")]
    let losses = {
        let mut out = losses;
        if OPTIONS.read().unwrap().fontdb.len() == 0
            && nodes(&payload["document"])
                .iter()
                .any(|n| n["content"]["type"] == "text")
        {
            if b["strict"] == true {
                return Err(err("LOSS", "/fonts"));
            }
            out.as_array_mut().unwrap().push(json!({"feature":"fonts","status":"discarded","detail":"Register a font before rendering text in WASM"}));
        }
        out
    };
    let (mime, data) = if b["format"] == "pdf" {
        ("application/pdf", portable::write(b, &pix)?)
    } else if matches!(s(&b["format"]), "webp" | "jpg" | "jpeg") {
        let mut bytes = vec![];
        if b["format"] == "webp" {
            let raw: Vec<_> = pix
                .pixels()
                .iter()
                .flat_map(|p| {
                    let c = p.demultiply();
                    [c.red(), c.green(), c.blue(), c.alpha()]
                })
                .collect();
            image::codecs::webp::WebPEncoder::new_lossless(&mut bytes)
                .encode(
                    &raw,
                    pix.width(),
                    pix.height(),
                    image::ExtendedColorType::Rgba8,
                )
                .map_err(|_| err("OPERATION", ""))?;
            ("image/webp", bytes)
        } else {
            let rgb: Vec<_> = pix
                .data()
                .chunks_exact(4)
                .flat_map(|p| [p[0], p[1], p[2]].map(|v| v.saturating_add(255 - p[3])))
                .collect();
            image::codecs::jpeg::JpegEncoder::new_with_quality(&mut bytes, 92)
                .encode(
                    &rgb,
                    pix.width(),
                    pix.height(),
                    image::ExtendedColorType::Rgb8,
                )
                .map_err(|_| err("OPERATION", ""))?;
            ("image/jpeg", bytes)
        }
    } else {
        (
            "image/png",
            pix.encode_png().map_err(|_| err("OPERATION", ""))?,
        )
    };
    if data.len() > 12582912 {
        return Err(err("LIMIT", ""));
    }
    Ok(
        json!({"data":STANDARD.encode(data),"mediaType":mime,"width":pix.width(),"height":pix.height(),"losses":losses,"encoding":"base64","backend":backend}),
    )
}
pub fn compare(b: &V) -> Reply {
    let image = |doc: &V| -> Result<Pixmap, V> {
        valid(doc)?;
        Ok(render(&json!({"document":expand(doc)?,"artboard":b["artboard"],"format":"png","strict":true,"width":b["width"].as_u64().unwrap_or(512)}))?.0)
    };
    let before = image(&b["before"])?;
    let after = image(&b["after"])?;
    if before.width() != after.width() || before.height() != after.height() {
        return Err(err("OPERATION", ""));
    }
    let mut diff = Pixmap::new(before.width(), before.height()).unwrap();
    let (mut count, mut max) = (0, 0);
    for ((x, y), z) in before
        .pixels()
        .iter()
        .zip(after.pixels())
        .zip(diff.data_mut().chunks_exact_mut(4))
    {
        let (l, r) = (x.demultiply(), y.demultiply());
        let delta = l
            .red()
            .abs_diff(r.red())
            .max(l.green().abs_diff(r.green()))
            .max(l.blue().abs_diff(r.blue()))
            .max(l.alpha().abs_diff(r.alpha()));
        if delta > 0 {
            count += 1
        }
        max = max.max(delta);
        z.copy_from_slice(&[delta, delta, delta, 255]);
    }
    let old: HashMap<_, _> = nodes(&b["before"])
        .into_iter()
        .map(|n| (s(&n["id"]), n))
        .collect();
    let new: HashMap<_, _> = nodes(&b["after"])
        .into_iter()
        .map(|n| (s(&n["id"]), n))
        .collect();
    let changed: BTreeSet<_> = old
        .keys()
        .chain(new.keys())
        .filter(|k| old.get(*k) != new.get(*k))
        .collect();
    Ok(
        json!({"totalPixels":before.width()*before.height(),"changedPixels":count,"maxDelta":max,"changed":changed,"preview":STANDARD.encode(diff.encode_png().unwrap())}),
    )
}

pub fn measure(value: &str, font: &str) -> Result<f64, V> {
    let esc = |x: &str| {
        x.replace('&', "&amp;")
            .replace('<', "&lt;")
            .replace('>', "&gt;")
            .replace('"', "&quot;")
    };
    let xml = format!(
        r#"<svg xmlns="http://www.w3.org/2000/svg" width="8192" height="96"><text x="4" y="70" font-size="48" font-family="{}, sans-serif">{}</text></svg>"#,
        esc(font),
        esc(value)
    );
    let tree = usvg::Tree::from_str(&xml, &OPTIONS.read().unwrap())
        .map_err(|_| err("OPERATION", "/headline"))?;
    let mut pix = Pixmap::new(8192, 96).unwrap();
    resvg::render(&tree, Transform::identity(), &mut pix.as_mut());
    let right = pix
        .pixels()
        .chunks_exact(8192)
        .filter_map(|row| row.iter().rposition(|p| p.alpha() > 0))
        .max()
        .map_or(0, |i| i + 1);
    if right == 0 || right >= 8191 {
        return Ok(1000000.);
    }
    Ok(((right as f64 - 4.) / 48. + 0.04).max(0.4))
}

#[cfg(target_arch = "wasm32")]
#[wasm_bindgen::prelude::wasm_bindgen]
pub fn register_font(data: &[u8]) -> bool {
    if data.len() > 16 * 1024 * 1024 {
        return false;
    }
    let mut opts = OPTIONS.write().unwrap();
    let db = opts.fontdb_mut();
    let before = db.len();
    db.load_font_data(data.to_vec());
    db.len() > before
}
