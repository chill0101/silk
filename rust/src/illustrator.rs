//! Declarative Illustrator subset. Never interpret or run PostScript.
mod ate;
mod effects;
mod plus;
use crate::engine::{err, Reply};
use lopdf::{Dictionary, Document, Object};
use serde_json::{json, Value as V};
use sha2::{Digest, Sha256};
use std::{collections::HashMap, io::Read};
const MAX: usize = 48 * 1024 * 1024;
fn bad() -> V {
    err("SHAPE", "/data")
}
fn limit() -> V {
    err("LIMIT", "/data")
}
fn loss() -> V {
    err("LOSS", "/data")
}
fn bounded(r: impl Read) -> Result<Vec<u8>, V> {
    let mut out = vec![];
    r.take((MAX + 1) as u64)
        .read_to_end(&mut out)
        .map_err(|_| bad())?;
    if out.len() > MAX {
        return Err(limit());
    }
    Ok(out)
}
fn inflate(bytes: &[u8]) -> Result<Vec<u8>, V> {
    let mut r = flate2::read::ZlibDecoder::new(bytes);
    let out = bounded(&mut r)?;
    let end = r.total_in() as usize;
    if end < 6 {
        return Err(bad());
    }
    let (mut a, mut b) = (1u32, 0u32);
    for x in &out {
        a = (a + *x as u32) % 65521;
        b = (b + a) % 65521;
    }
    if bytes.get(end - 4..end) != Some(&((b << 16) | a).to_be_bytes()[..]) {
        return Err(bad());
    }
    Ok(out)
}
fn unpack(data: &[u8]) -> Result<(Vec<u8>, &'static str), V> {
    let head = &data[..data.len().min(1048576)];
    let marker = b"%AI12_CompressedData";
    if let Some(pos) = head.windows(marker.len()).position(|w| w == marker) {
        return Ok((inflate(&data[pos + marker.len()..])?, "deflate"));
    }
    if let Some(pos) = head.windows(4).position(|w| w == b"\x28\xb5\x2f\xfd") {
        let r = ruzstd::decoding::StreamingDecoder::new(&data[pos..]).map_err(|_| bad())?;
        return Ok((bounded(r)?, "zstd"));
    }
    if data.starts_with(b"%!PS-") || head.windows(15).any(|x| x == b"%AI5_BeginLayer") {
        return Ok((data.to_vec(), "plain"));
    }
    Err(loss())
}
fn dictionary<'a>(file: &'a Document, d: &'a Dictionary, k: &[u8]) -> Option<&'a Dictionary> {
    d.get_deref(k, file).ok()?.as_dict().ok()
}
pub fn private(file: &Document) -> Result<Option<Vec<u8>>, V> {
    for id in file.get_pages().values().take(32) {
        let Some(d) = file
            .get_dictionary(*id)
            .ok()
            .and_then(|p| dictionary(file, p, b"PieceInfo"))
            .and_then(|p| dictionary(file, p, b"Illustrator"))
            .and_then(|p| dictionary(file, p, b"Private"))
        else {
            continue;
        };
        if !d.has(b"AIPrivateData1") {
            continue;
        }
        let count = d
            .get(b"NumBlock")
            .and_then(Object::as_i64)
            .unwrap_or_else(|_| {
                (1..=257)
                    .take_while(|i| d.has(format!("AIPrivateData{i}").as_bytes()))
                    .count() as i64
            });
        if !(1..=256).contains(&count) {
            return Err(limit());
        }
        let mut data = Vec::new();
        for i in 1..=count {
            let st = d
                .get_deref(format!("AIPrivateData{i}").as_bytes(), file)
                .and_then(Object::as_stream)
                .map_err(|_| bad())?;
            if st.dict.has(b"Filter") {
                if st.dict.get(b"Filter").and_then(Object::as_name).ok() != Some(b"FlateDecode") {
                    return Err(loss());
                }
                data.extend(inflate(&st.content)?);
            } else {
                data.extend(&st.content)
            }
            if data.len() > MAX {
                return Err(limit());
            }
        }
        return Ok(Some(data));
    }
    Ok(None)
}
fn label(line: &str, legacy: bool) -> Result<String, V> {
    string(line, legacy, 256)
}
fn string(line: &str, legacy: bool, max: usize) -> Result<String, V> {
    let mut chars = line
        .split_once('(')
        .ok_or_else(bad)?
        .1
        .rsplit_once(')')
        .ok_or_else(bad)?
        .0
        .chars()
        .peekable();
    let mut buf = vec![];
    while let Some(c) = chars.next() {
        if c != '\\' {
            buf.extend(c.to_string().as_bytes());
            continue;
        }
        let mut c = chars.next().ok_or_else(bad)?;
        if c.is_digit(8) {
            let mut n = c.to_digit(8).unwrap();
            for _ in 0..2 {
                if let Some(x) = chars.peek().and_then(|v| v.to_digit(8)) {
                    n = n * 8 + x;
                    chars.next();
                } else {
                    break;
                }
            }
            buf.push(n as u8)
        } else {
            c = match c {
                'n' => '\n',
                't' => '\t',
                'r' => '\r',
                x => x,
            };
            buf.extend(c.to_string().as_bytes())
        }
    }
    let text = if buf.starts_with(&[254, 255]) {
        String::from_utf16_lossy(
            &buf[2..]
                .chunks_exact(2)
                .map(|p| u16::from_be_bytes([p[0], p[1]]))
                .collect::<Vec<_>>(),
        )
    } else {
        String::from_utf8(buf).unwrap_or_else(|e| {
            e.into_bytes()
                .iter()
                .map(|&b| {
                    if legacy && b >= 192 {
                        char::from_u32(1040 + (b - 192) as u32).unwrap()
                    } else {
                        b as char
                    }
                })
                .collect()
        })
    };
    Ok(text.chars().filter(|c| !c.is_control()).take(max).collect())
}
fn nums(line: &str, n: usize) -> Result<Vec<f64>, V> {
    let mut v = line
        .split_ascii_whitespace()
        .rev()
        .skip(1)
        .take(n)
        .map(|x| {
            x.parse::<f64>()
                .ok()
                .filter(|v| v.is_finite() && v.abs() <= 1e7)
                .ok_or_else(bad)
        })
        .collect::<Result<Vec<_>, _>>()?;
    if v.len() != n {
        return Err(bad());
    }
    v.reverse();
    Ok(v)
}
fn item(id: &str, content: V, line: usize) -> V {
    json!({"id":id,"name":id,"transform":[1,0,0,1,0,0],"visible":true,"locked":false,"opacity":1,"content":content,"origin":{"source":"src","method":"native","locator":format!("line:{line}")}})
}
fn kids(n: &mut V) -> Result<&mut Vec<V>, V> {
    n["content"]["children"].as_array_mut().ok_or_else(bad)
}
fn normalize(n: &mut V, candidates: &mut Vec<V>) -> Option<[f64; 4]> {
    if !matches!(
        n["content"]["type"].as_str(),
        Some("path" | "group" | "layer")
    ) {
        return Some(plus::bounds(n));
    }
    let mut bb = [
        f64::INFINITY,
        f64::INFINITY,
        f64::NEG_INFINITY,
        f64::NEG_INFINITY,
    ];
    let mut include = |x: f64, y: f64| {
        bb[0] = bb[0].min(x);
        bb[1] = bb[1].min(y);
        bb[2] = bb[2].max(x);
        bb[3] = bb[3].max(y)
    };
    let path = n["content"]["type"] == "path";
    if path {
        for cmd in n["content"]["commands"].as_array()? {
            for p in cmd["points"].as_array()?.chunks_exact(2) {
                include(p[0].as_f64()?, p[1].as_f64()?)
            }
        }
    } else {
        for c in kids(n).ok()? {
            if let Some([x, y, r, b]) = normalize(c, candidates) {
                include(x, y);
                include(r, b)
            }
        }
    }
    let [x, y, r, b] = bb;
    if !x.is_finite() {
        return None;
    }
    if path {
        for cmd in n["content"]["commands"].as_array_mut()? {
            for (i, p) in cmd["points"].as_array_mut()?.iter_mut().enumerate() {
                *p = (p.as_f64()? - bb[i % 2]).into()
            }
        }
    } else {
        for c in kids(n).ok()? {
            for i in 0..2 {
                let t = &mut c["transform"][4 + i];
                *t = (t.as_f64()? - bb[i]).into()
            }
        }
        if n["content"]["type"] == "group" {
            candidates.push(json!({"target":n["id"],"bounds":[(r-x).max(0.01),(b-y).max(0.01)]}))
        }
    }
    n["transform"] = json!([1, 0, 0, 1, x, y]);
    Some(bb)
}
pub fn read(raw: &[u8], data: &[u8], b: &V, private: bool) -> Reply {
    let (data, compression) = unpack(data)?;
    let text = String::from_utf8_lossy(&data);
    let lines: Vec<_> = text
        .split(['\r', '\n'])
        .filter(|x| !x.is_empty())
        .take(250001)
        .collect();
    if lines.len() > 250000 {
        return Err(limit());
    }
    let bbox = lines
        .iter()
        .find(|l| l.starts_with("%%BoundingBox:") && !l.contains("atend"))
        .ok_or_else(loss)?;
    let [left, bottom, right, top]: [f64; 4] = nums(&format!("{bbox} bbox"), 4)?
        .try_into()
        .map_err(|_| bad())?;
    let start = lines
        .iter()
        .position(|l| l.starts_with("%%EndSetup"))
        .map(|x| x + 1)
        .or_else(|| {
            lines
                .iter()
                .position(|l| l.starts_with("%AI5_BeginLayer") || l.ends_with(" Lb"))
        })
        .ok_or_else(loss)?;
    let mut stack = vec![item("root", json!({"type":"group","children":[]}), 0)];
    let (mut layers, mut styles, mut commands, mut losses) =
        (vec![], vec![], Vec::<V>::new(), Vec::<V>::new());
    let mut note = |name: &str| -> Result<(), V> {
        if b["strict"] == true {
            return Err(loss());
        }
        if losses.len() < 64 && !losses.iter().any(|v| v["feature"] == name) {
            losses.push(json!({"feature":name,"status":"unknown","detail":"Illustrator"}))
        }
        Ok(())
    };
    let appearances = effects::catalog(&lines[..start], b["legacyEncoding"] == "windows-1251")?;
    let (sheets, mut resources, gradients, indices) = plus::catalog(&lines[..start])?;
    if private && sheets.is_empty() {
        note("artboard-layout")?
    }
    let mut assets =
        vec![json!({"id":"src","kind":"source","sha256":format!("{:x}",Sha256::digest(raw))})];
    let mut components = vec![];
    let mut symbols = vec![];
    let (mut sym, mut sym_start, mut symbol_paths, mut symbol_groups) = (String::new(), 0, 0, 0);
    let (mut texts, mut font, mut size, mut matrix, mut opacity) = (
        0,
        "Arial".to_string(),
        12.,
        vec![1., 0., 0., 1., 0., 0.],
        1.,
    );
    let (mut cap, mut join) = ("butt", "miter");
    let mut pixel_bytes = 0;
    let mut saved = None;
    let mut raster_start = 0;
    let mut ignore_paint = false;
    let mut text_mode = false;
    let mut symbol_count = 0;

    let mut style_ids = HashMap::new();
    let mut fill = json!({"type":"srgb","channels":[0,0,0]});
    let mut stroke = fill.clone();
    let mut width = 1f64;
    let (mut locked, mut even, mut skip) = (false, false, false);
    let (mut paths, mut groups, mut count) = (0, 0, 0);
    let mut tables = [HashMap::new(), HashMap::new()];
    for (index, table) in tables.iter_mut().enumerate() {
        *table = match ate::read(&lines, left, top, index == 1) {
            Ok(entries) => entries,
            Err(e) if e["code"] == "LIMIT" => return Err(e),
            Err(_) => {
                note("ATE-dictionary")?;
                HashMap::new()
            }
        };
    }
    let story_count = tables[0].len() + tables[1].len();
    let mut secondary = false;
    let mut frame_id = 0;
    for i in indices.into_iter().chain(start..lines.len()) {
        let mut line = lines[i].trim();
        if i < start {
            if line.ends_with("_BeginSymbol") {
                sym_start = i + 1;
                symbol_count += 1;
                if symbol_count > 256 {
                    return Err(limit());
                }
                sym = label(lines.get(sym_start).ok_or_else(bad)?, false)?;
                stack.push(item(
                    &format!("art{symbol_count}"),
                    json!({"type":"group","children":[]}),
                    i + 1,
                ));
                continue;
            }
            if i == sym_start {
                continue;
            }
            if line.ends_with("_EndSymbol") {
                if stack.len() != 2 {
                    return Err(bad());
                }
                let mut root = stack.pop().ok_or_else(bad)?;
                if let Some([x, y, r, bot]) = normalize(&mut root, &mut vec![]) {
                    root["name"] = sym.clone().into();
                    root["transform"] = json!([1, 0, 0, 1, 0, 0]);
                    let key = format!("symbol{symbol_count}");
                    symbols.push(json!({"name":sym,"component":key}));
                    fn fields(v: &V, ids: &mut Vec<V>) {
                        if v["content"]["type"] == "text" && v["locked"] == false {
                            ids.push(v["id"].clone())
                        }
                        for c in crate::engine::a(&v["content"]["children"]) {
                            fields(c, ids)
                        }
                    }
                    let mut ids = vec![];
                    fields(&root, &mut ids);
                    components.push(json!({"id":key,"children":[root],"version":1,"fields":ids,"bounds":[(r-x).max(0.01),(bot-y).max(0.01)]}));
                } else {
                    note("symbol-empty")?
                }
                symbol_paths = paths;
                symbol_groups = groups;
                locked = false;
                even = false;
                opacity = 1.;
                width = 1.;
                cap = "butt";
                join = "miter";
                fill = json!({"type":"srgb","channels":[0,0,0]});
                stroke = fill.clone();
                saved = None;
                commands.clear();
                continue;
            }
        }

        if line.starts_with("%%PageTrailer") || line.starts_with("%%Trailer") || line == "%%EOF" {
            break;
        }
        if line.starts_with("%AI5_BeginRaster") {
            skip = true;
            raster_start = i;
            continue;
        }
        if line.starts_with("%AI5_EndRaster") {
            skip = false;
            match plus::raster(
                &lines[raster_start..i],
                assets.len(),
                left,
                top,
                raster_start + 1,
            ) {
                Ok((asset, mut v)) => {
                    pixel_bytes += asset["data"].as_str().unwrap().len();
                    if pixel_bytes > 15728640 {
                        return Err(limit());
                    }
                    v["locked"] = locked.into();
                    v["opacity"] = opacity.into();
                    locked = false;
                    assets.push(asset);
                    kids(stack.last_mut().ok_or_else(bad)?)?.push(v)
                }
                Err(e) if e["code"] == "LOSS" => note("raster")?,
                Err(e) => return Err(e),
            }
            ignore_paint = true;
            continue;
        }
        if skip || line.is_empty() {
            continue;
        }
        if line.starts_with("%_")
            && (line.ends_with("/FreeUndo ,")
                || line.ends_with("/StoryIndex ,")
                || line.ends_with("/FrameIndex ,"))
        {
            line = &line[2..];
        }
        if line.starts_with('%') {
            if !line.starts_with("%_") && stack.iter().any(|v| v["visible"] == false) {
                line = line.trim_start_matches('%').trim();
                if line.starts_with("AI") || line.is_empty() {
                    continue;
                }
            } else {
                continue;
            }
        }
        if line.len() > 65536 {
            return Err(limit());
        }
        let Some(op) = line.split_ascii_whitespace().last() else {
            continue;
        };
        let parent = stack.last_mut().ok_or_else(bad)?;
        if ignore_paint {
            ignore_paint = false;
            if op == "F" {
                continue;
            }
        }
        match op {
            "," if line.ends_with(" /FreeUndo ,") => {
                secondary = line.starts_with("1 ");
            }
            "," if line.ends_with(" /FrameIndex ,") => {
                frame_id = line
                    .split_whitespace()
                    .next()
                    .unwrap()
                    .parse::<usize>()
                    .map_err(|_| bad())?;
            }
            "," if line.ends_with(" /StoryIndex ,") => {
                let story_id = line
                    .split_whitespace()
                    .next()
                    .unwrap()
                    .parse::<usize>()
                    .map_err(|_| bad())?;
                let table = &mut tables[usize::from(secondary)];
                let prefix = if secondary { "undo/" } else { "" };
                secondary = false;
                let frame_id = std::mem::take(&mut frame_id);
                let Some(segments) = table.remove(&(story_id, frame_id)) else {
                    note("ATE-story")?;
                    continue;
                };
                note("ATE-layout")?;
                for run in segments {
                    texts += 1;
                    let key = format!("textStyle{texts}");
                    styles.push(json!({"id":key,"fill":{"type":"srgb","channels":run[4]}}));
                    let mut v = item(
                        &format!("text{texts}"),
                        json!({"type":"text","value":run[0],"family":run[1],"fontSize":run[2],"style":key}),
                        i + 1,
                    );
                    v["content"]["story"] = format!(
                        "{}{story_id}",
                        if prefix.is_empty() { "story" } else { "undo" }
                    )
                    .into();
                    v["content"]["frame"] = frame_id.into();
                    v["content"]["offset"] = run[5].clone();
                    v["content"]["capacity"] = crate::engine::s(&run[0]).chars().count().into();
                    v["content"]["typography"] = run[6].clone();
                    v["name"] = run[0]
                        .as_str()
                        .unwrap()
                        .trim()
                        .chars()
                        .take(128)
                        .collect::<String>()
                        .into();
                    if v["name"] == "" {
                        v["name"] = "Text".into()
                    }
                    v["transform"] = run[3].clone();
                    v["locked"] = locked.into();
                    v["opacity"] = opacity.into();
                    v["origin"]["locator"] =
                        format!("{prefix}story:{story_id}/frame:{frame_id}").into();
                    kids(parent)?.push(v)
                }
            }
            _ if matches!(line, "/AI11Text :" | "/Art :" | ";" | "X=" | "X+")
                || line.ends_with(" /FreeUndo ,")
                || line.ends_with(" /TextAntialiasing ,")
                || line.ends_with(" /ConfiningPath ,") =>
            {
                ()
            }
            "To" => {
                text_mode = true;
                matrix = vec![1., 0., 0., 1., 0., 0.]
            }
            "TO" => text_mode = false,
            "Tp" | "Tm" => {
                matrix = nums(
                    line,
                    if op == "Tp" && line.split_whitespace().count() >= 8 {
                        7
                    } else {
                        6
                    },
                )?;
                text_mode = true
            }
            "Tf" => {
                size = nums(line, 1)?[0];
                font = line
                    .split_whitespace()
                    .next()
                    .unwrap()
                    .trim_start_matches('/')
                    .trim_start_matches('_')
                    .chars()
                    .take(256)
                    .collect()
            }
            "Tx" | "Tj" if line.contains('(') => {
                let value = string(line, b["legacyEncoding"] == "windows-1251", 65536)?;
                if !value.is_empty() {
                    if !text_mode {
                        note("text-position")?
                    }
                    texts += 1;
                    let id = format!("textStyle{texts}");
                    styles.push(json!({"id":id,"fill":fill}));
                    let mut v = item(
                        &format!("text{texts}"),
                        json!({"type":"text","value":value,"family":font,"fontSize":size,"style":id}),
                        i + 1,
                    );
                    v["transform"] = json!([
                        matrix[0],
                        -matrix[1],
                        -matrix[2],
                        matrix[3],
                        matrix[4] - left,
                        top - matrix[5]
                    ]);
                    v["locked"] = locked.into();
                    v["opacity"] = opacity.into();
                    kids(parent)?.push(v);
                    matrix[4] += size * 0.6 * value.chars().count() as f64;
                }
            }
            "Xb" | "XB" | "Th" | "Tc" | "Tw" | "TX" | "TP" | "Tr" | "Ta" | "Ar" | "Tb" | "Tz"
            | "Tt" | "TA" | "TC" | "TW" | "Tl" | "Ts" | "Ti" | "Tq" | "TQ" | "TK" | "T+" | "T-" => {
                ()
            }
            "Xy" => {
                let v = nums(line, 5)?;
                opacity = v[1];
                if v[0] != 0. {
                    note("blend-mode")?
                }
            }
            "Bb" => saved = Some(fill.clone()),
            "Bg" => {
                let name = label(line, false)?;
                if let Some(key) = gradients.get(&name) {
                    fill = json!({"type":"gradient","ref":key});
                    let params: Vec<_> = line
                        .rsplit_once(')')
                        .ok_or_else(bad)?
                        .1
                        .split_whitespace()
                        .collect();
                    if params.len() >= 5 {
                        let angle = params[2].parse::<f64>().map_err(|_| bad())?;
                        if angle != 0. && angle.fract() == 0. && angle.abs() <= 360. {
                            let res =
                                &mut resources[key[8..].parse::<usize>().map_err(|_| bad())? - 1];
                            if res["type"] == "linearGradient"
                                && res["attrs"]["gradientTransform"].is_null()
                            {
                                res["attrs"]["gradientTransform"] =
                                    format!("rotate({} 0.5 0.5)", -angle as i32).into()
                            }
                        }
                    }
                    note("gradient-geometry")?
                } else {
                    note("gradient-reference")?
                }
            }
            "BB" => {
                if let Some(p) = saved.take() {
                    fill = p
                }
            }
            "Xm" | "Bc" | "Bm" | "Bh" => (),
            "*u" | "*U" => note("compound-path")?,
            "Lb" | "u" => {
                if stack.len() >= 32 {
                    return Err(limit());
                }
                let layer = op == "Lb";
                let id = if layer {
                    let k = format!("layer{}", layers.len() + 1);
                    layers.push(k.clone());
                    k
                } else {
                    groups += 1;
                    format!("group{groups}")
                };
                let mut v = item(
                    &id,
                    json!({"type":if layer{"layer"}else{"group"},"children":[]}),
                    i + 1,
                );
                if layer {
                    let flags: Vec<_> = line.split_ascii_whitespace().take(3).collect();
                    if flags.len() != 3 {
                        return Err(bad());
                    }
                    v["visible"] = (flags[0] != "0").into();
                    v["locked"] = (flags[2] == "0").into()
                } else {
                    v["locked"] = locked.into()
                }
                locked = false;
                stack.push(v)
            }
            "Ln" => {
                let name = label(line, b["legacyEncoding"] == "windows-1251")?;
                if !name.is_empty() {
                    parent["name"] = name.into()
                }
            }
            "LB" | "U" => {
                if stack.len() < 2 {
                    return Err(bad());
                }
                let child = stack.pop().ok_or_else(bad)?;
                if (op == "LB") != (child["content"]["type"] == "layer") {
                    return Err(bad());
                }
                kids(stack.last_mut().ok_or_else(bad)?)?.push(child)
            }
            "A" => locked = nums(line, 1)?[0] != 0.,
            "XR" => even = nums(line, 1)?[0] != 0.,
            "g" | "G" | "k" | "K" | "Xa" | "XA" | "rg" | "RG" => {
                let n = match op {
                    "g" | "G" => 1,
                    "k" | "K" => 4,
                    _ => 3,
                };
                let mut ch = nums(line, n)?;
                if n == 1 {
                    ch = vec![ch[0]; 3]
                }
                let ink = json!({"type":if n==4{"cmyk"}else{"srgb"},"channels":ch});
                if matches!(op, "g" | "k" | "Xa" | "rg") {
                    fill = ink
                } else {
                    stroke = ink
                }
            }
            "w" | "d" | "J" | "j" => {
                let mut prev = "";
                for word in line.split_ascii_whitespace() {
                    if word == "J" {
                        cap = match prev {
                            "1" => "round",
                            "2" => "square",
                            _ => "butt",
                        }
                    }
                    if word == "j" {
                        join = match prev {
                            "1" => "round",
                            "2" => "bevel",
                            _ => "miter",
                        }
                    }
                    if word == "w" {
                        width = prev.parse::<f64>().map_err(|_| bad())?
                    }
                    prev = word
                }
                if op == "d" && !line.contains("[]") {
                    note("dash")?
                }
            }
            "m" | "l" | "L" | "C" | "c" | "v" | "V" | "y" | "Y" => {
                let n = match op {
                    "m" | "l" | "L" => 2,
                    "C" | "c" => 6,
                    _ => 4,
                };
                let mut pts = nums(line, n)?;
                for p in pts.chunks_exact_mut(2) {
                    p[0] -= left;
                    p[1] = top - p[1]
                }
                if op != "m" && commands.is_empty() {
                    return Err(bad());
                }
                if matches!(op, "v" | "V") {
                    let prev = commands.last().ok_or_else(bad)?["points"]
                        .as_array()
                        .filter(|v| v.len() >= 2)
                        .ok_or_else(bad)?;
                    pts.insert(0, prev[prev.len() - 1].as_f64().ok_or_else(bad)?);
                    pts.insert(0, prev[prev.len() - 2].as_f64().ok_or_else(bad)?)
                } else if n == 4 {
                    pts.extend_from_within(2..)
                }
                commands
                    .push(json!({"type":if op=="m"{"M"}else if n==2{"L"}else{"C"},"points":pts}));
                count += 1;
                if count > 100000 || commands.len() > 10000 {
                    return Err(limit());
                }
            }
            "n" | "N" => commands.clear(),
            "f" | "F" | "s" | "S" | "b" | "B" if !commands.is_empty() => {
                if op.as_bytes()[0].is_ascii_lowercase() {
                    commands.push(json!({"type":"Z","points":[]}))
                }
                let mut st = json!({"fill":if matches!(op,"s"|"S"){V::Null}else{fill.clone()}});
                if !matches!(op, "f" | "F") {
                    st["stroke"] =
                        json!({"color":stroke,"width":width.max(0.01),"cap":cap,"join":join})
                }
                let key = style_ids.entry(st.to_string()).or_insert_with(|| {
                    let id = format!("style{}", styles.len() + 1);
                    st["id"] = id.clone().into();
                    styles.push(st);
                    id
                });
                paths += 1;
                let mut v = item(
                    &format!("path{paths}"),
                    json!({"type":"path","style":key,"commands":commands,"fillRule":if even{"evenodd"}else{"nonzero"}}),
                    i + 1,
                );
                v["locked"] = locked.into();
                v["opacity"] = opacity.into();
                locked = false;
                kids(parent)?.push(v);
                commands.clear()
            }
            "XW" => {
                if line.contains('(') {
                    let name = label(line, b["legacyEncoding"] == "windows-1251")?;
                    if !name.is_empty() {
                        if let Some(c) = kids(parent)?.last_mut() {
                            if line.starts_with("1 ") {
                                if let Some(record) = appearances.iter().find(|v| v["name"] == name)
                                {
                                    let fx = crate::engine::a(&record["filters"])
                                        .iter()
                                        .filter(|v| v["enabled"] == true && v["effect"].is_object())
                                        .take(8)
                                        .map(|v| v["effect"].clone())
                                        .collect::<Vec<_>>();
                                    if fx.is_empty() {
                                        note("unsupported-live-effect")?
                                    } else {
                                        note("live-effect-approximation")?;
                                        c["effects"] = fx.into()
                                    }
                                }
                            }
                            c["name"] = name.into()
                        }
                    }
                }
            }
            "O" | "R" | "AE" | "Ae" | "Xw" | "D" | "Ap" | "XT" | "M" => (),
            _ => note("unsupported-operators")?,
        }
        if paths + groups + layers.len() + texts + assets.len() - 1 > 10000 {
            return Err(limit());
        }
    }
    if stack.len() != 1 || skip || !commands.is_empty() {
        return Err(bad());
    }
    if layers.is_empty() && paths == 0 && texts == 0 && assets.len() == 1 && components.is_empty() {
        return Err(loss());
    }
    let mut root = stack.pop().ok_or_else(bad)?;
    let children = kids(&mut root)?;
    let mut candidates = vec![];

    let mut flags = [false; 2];
    let boards = plus::boards(
        sheets,
        std::mem::take(children),
        left,
        top,
        right - left,
        top - bottom,
        &mut candidates,
        &mut layers,
        &mut flags,
    )?;
    if flags[0] {
        note("outside-artboards")?
    }
    if flags[1] {
        note("artboard-overlap")?
    }
    let document = json!({"schemaVersion":"0.2.0","id":"illustrator","revision":0,"unit":"pt","artboards":boards,"styles":styles,"assets":assets,"components":components,"resources":resources,"losses":losses});
    Ok(
        json!({"document":document,"layers":layers,"inspection":{"format":"ai","nativeRead":true,"privateMarkers":private,"source":if private{"ai-private"}else{"ai-postscript"},"compression":compression,"paths":paths-symbol_paths,"groups":groups-symbol_groups,"ateFrames":story_count-tables[0].len()-tables[1].len(),"ai11TextDictionary":lines.iter().any(|l|l.starts_with("%AI11_BeginTextDocument")),"texts":texts,"symbols":symbols,"appearances":appearances,"images":assets.len()-1,"gradients":resources.len(),"artboards":boards.len(),"componentCandidates":candidates}}),
    )
}
