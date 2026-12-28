use crate::{
    engine::*,
    pipeline::{find, nodes, valid},
};
use base64::{engine::general_purpose::STANDARD, Engine};
use flate2::{write::ZlibEncoder, Compression};
use lopdf::{content::Content, Document, Object};
use resvg::tiny_skia::Pixmap;
use serde_json::{json, Value as V};
use sha2::{Digest, Sha256};
use std::{collections::HashSet, io::Write};

fn stream(meta: &str, data: Vec<u8>) -> Vec<u8> {
    let mut buf = format!("<< {meta} /Length {} >>\nstream\n", data.len()).into_bytes();
    buf.extend(data);
    buf.extend(b"\nendstream");
    buf
}
pub fn write(b: &V, pix: &Pixmap) -> Result<Vec<u8>, V> {
    let d = &b["document"];
    let sheet = find(&d["artboards"], &b["artboard"])?;
    let unit = match s(&d["unit"]) {
        "px" => 0.75,
        "mm" => 72. / 25.4,
        _ => 1.,
    };
    let w = format!("{:.5}", f(&sheet["width"]) * unit);
    let h = format!("{:.5}", f(&sheet["height"]) * unit);
    let mut enc = ZlibEncoder::new(vec![], Compression::fast());
    for row in pix.data().chunks_exact(pix.width() as usize * 4) {
        let mut bytes = Vec::with_capacity(row.len() / 4 * 3);
        for p in row.chunks_exact(4) {
            for v in &p[..3] {
                bytes.push(v.saturating_add(255 - p[3]))
            }
        }
        enc.write_all(&bytes).map_err(|_| err("OPERATION", ""))?;
    }
    let extra = if b["layer"].is_null() && b["region"].is_null() && b["embedModel"] == true {
        " /DesignModel 6 0 R"
    } else {
        ""
    };
    let mut objects=vec![
 format!("<< /Type /Catalog /Pages 2 0 R{extra} >>").into_bytes(),
 b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>".to_vec(),
 format!("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w} {h}] /Contents 4 0 R /Resources << /XObject << /Im 5 0 R >> >> >>").into_bytes(),
 stream("",format!("q {w} 0 0 {h} 0 0 cm /Im Do Q").into_bytes()),
 stream(&format!("/Type /XObject /Subtype /Image /Width {} /Height {} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode",pix.width(),pix.height()),enc.finish().map_err(|_|err("OPERATION",""))?)];
    if !extra.is_empty() {
        objects.push(stream("/Type /DesignModel", d.to_string().into_bytes()))
    }
    Ok(serialize(&objects))
}

pub(crate) fn serialize(objects: &[Vec<u8>]) -> Vec<u8> {
    let mut raw = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n".to_vec();
    let mut offsets = vec![];
    for (i, obj) in objects.iter().enumerate() {
        offsets.push(raw.len());
        raw.extend(format!("{} 0 obj\n", i + 1).bytes());
        raw.extend(obj);
        raw.extend(b"\nendobj\n")
    }
    let pos = raw.len();
    let size = objects.len() + 1;
    raw.extend(format!("xref\n0 {size}\n0000000000 65535 f \n").bytes());
    for off in offsets {
        raw.extend(format!("{off:010} 00000 n \n").bytes())
    }
    raw.extend(
        format!("trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{pos}\n%%EOF\n").bytes(),
    );
    raw
}
fn bad() -> V {
    err("SHAPE", "/data")
}
fn numbers(xs: &[Object]) -> Result<Vec<f64>, V> {
    xs.iter()
        .map(|x| match x {
            Object::Integer(n) => Ok(*n as f64),
            Object::Real(n) => Ok(*n as f64),
            _ => Err(bad()),
        })
        .collect()
}
#[derive(Clone)]
struct Graphics {
    m: [f64; 6],
    fill: Vec<f64>,
    stroke: Vec<f64>,
    width: f64,
    cap: &'static str,
    join: &'static str,
}
pub fn read(b: &V) -> Reply {
    let raw = STANDARD.decode(s(&b["data"])).map_err(|_| bad())?;
    let ai = b["format"] == "ai";
    if ai && b["aiSource"] != "pdf" && raw.starts_with(b"%!PS-") {
        return crate::illustrator::read(&raw, &raw, b, false);
    }
    if !raw.starts_with(b"%PDF-") {
        return Err(if ai { err("LOSS", "/data") } else { bad() });
    }
    let file = Document::load_mem(&raw).map_err(|_| bad())?;
    if file.is_encrypted() {
        return Err(err("LOSS", "/data"));
    }
    if ai && b["aiSource"] != "pdf" {
        match crate::illustrator::private(&file) {
            Ok(Some(bytes)) => match crate::illustrator::read(&raw, &bytes, b, true) {
                Err(e)
                    if e["code"] == "LOSS" && b["aiSource"] != "native" && b["strict"] != true =>
                {
                    ()
                }
                r => return r,
            },
            Ok(None) if b["aiSource"] == "native" => return Err(err("LOSS", "/data")),
            Err(e) => return Err(e),
            _ => (),
        }
    }
    let pages = file.get_pages();
    if pages.is_empty() || pages.len() > 32 {
        return Err(err("LIMIT", ""));
    }
    let private = raw.windows(12).any(|x| x == b"/Illustrator")
        || raw.windows(14).any(|x| x == b"/AIPrivateData");
    let mut info = json!({"format":b["format"],"nativeRead":false,"privateMarkers":private,"pages":pages.len(),"source":"pdf"});
    if let Ok(reference) = file.catalog().and_then(|c| c.get(b"DesignModel")) {
        let id = reference.as_reference().map_err(|_| bad())?;
        let data = &file
            .get_object(id)
            .map_err(|_| bad())?
            .as_stream()
            .map_err(|_| bad())?
            .content;
        if data.len() > 25165824 {
            return Err(err("LIMIT", ""));
        }
        let d: V = serde_json::from_slice(data).map_err(|_| bad())?;
        valid(&d)?;
        info["source"] = "design-model".into();
        let layers: Vec<_> = nodes(&d)
            .into_iter()
            .filter(|n| n["content"]["type"] == "layer")
            .map(|n| &n["id"])
            .collect();
        return Ok(json!({"document":d,"layers":layers,"inspection":info}));
    }
    let mut losses = vec![];
    let mut seen = HashSet::new();
    let mut loss = |name: &str| -> Result<(), V> {
        if b["strict"] == true {
            return Err(err("LOSS", "/data"));
        }
        if seen.insert(name.to_owned()) {
            losses.push(json!({"feature":name.chars().take(100).collect::<String>(),"status":"unknown","detail":"PDF"}))
        }
        Ok(())
    };
    if ai {
        loss("illustrator-native")?
    }
    let mut boards = vec![];
    let mut layers: Vec<String> = vec![];
    let mut styles = vec![];
    for (index, id) in pages {
        let mut page = file.get_dictionary(id).map_err(|_| bad())?;
        for _ in 0..32 {
            if page.has(b"MediaBox") {
                break;
            }
            let parent = page
                .get(b"Parent")
                .and_then(Object::as_reference)
                .map_err(|_| bad())?;
            page = file.get_dictionary(parent).map_err(|_| bad())?;
        }
        let bounds = numbers(
            page.get(b"MediaBox")
                .and_then(Object::as_array)
                .map_err(|_| bad())?,
        )?;
        let [left, bottom, right, top]: [f64; 4] = bounds.try_into().map_err(|_| bad())?;
        if page.get(b"Rotate").and_then(Object::as_i64).unwrap_or(0) != 0 {
            loss("Rotate")?
        }
        let mut state = Graphics {
            m: [1., 0., 0., -1., -left, top],
            fill: vec![0.; 3],
            stroke: vec![0.; 3],
            width: 1.,
            cap: "butt",
            join: "miter",
        };
        let mut stack = vec![];
        let mut cmds: Vec<V> = vec![];
        let mut parents: Vec<Option<(Vec<V>, V)>> = vec![];
        let mut children = vec![];
        let bytes = file.get_page_content(id).map_err(|_| bad())?;
        if bytes.len() > 8388608 {
            return Err(err("LIMIT", ""));
        }
        let stream = Content::decode(&bytes).map_err(|_| bad())?;
        if stream.operations.len() > 50000 {
            return Err(err("LIMIT", ""));
        }
        for op in stream.operations {
            let code = op.operator.as_str();
            let args = || numbers(&op.operands);
            match code{
 "q"=>stack.push(state.clone()),"Q"=>state=stack.pop().ok_or_else(bad)?,
 "cm"=>{state.m=crate::svg_geometry::mul(state.m,args()?.try_into().map_err(|_|bad())?)},
 "BMC"|"BDC"=>{
 if parents.len()>=32{return Err(err("LIMIT",""))}
 let mut parent=None;
 if let [Object::Name(tag),Object::Name(label)]=op.operands.as_slice(){
 if code=="BDC" && tag==b"OC"{
 let key=format!("oc{}",layers.len()+1);
 let name:String=String::from_utf8_lossy(label).chars().take(100).collect();
 let group=json!({"id":key,"name":if name.is_empty(){&key}else{&name},"transform":[1,0,0,1,0,0],"visible":true,"locked":false,"opacity":1,"content":{"type":"layer","children":[]}});
 layers.push(key);
 parent=Some((std::mem::take(&mut children),group));
 }}
 loss(if parent.is_some(){"OC-visibility"}else{code})?;
 parents.push(parent);
 },
 "EMC"=>if let Some((mut old,mut group))=parents.pop().ok_or_else(bad)?{
 group["content"]["children"]=V::Array(children);
 old.push(group);children=old;
 },
 "v"|"y" if !cmds.is_empty()=>{
 let [x,y,a,b]:[f64;4]=args()?.try_into().map_err(|_|bad())?;
 let prev=cmds.last().ok_or_else(bad)?["points"].as_array().filter(|p|p.len()>=2).ok_or_else(bad)?;
 let pts=if code=="v"{json!([prev[prev.len()-2],prev[prev.len()-1],x,y,a,b])}else{json!([x,y,a,b,a,b])};
 cmds.push(json!({"type":"C","points":pts}))
 },
 "k"|"K"|"SC"|"sc"|"scn"|"SCN"=>{
 let Ok(mut ch)=args() else{loss(code)?;continue};
 match ch.len(){
 1=>ch=vec![ch[0];3],
 3=>(),
 4 if matches!(code,"k"|"K")=>{
 // lopdf decodes real operands as f32. Keep the shortest decimal for
 // process ink percentages before storing them in our f64 document.
 for value in &mut ch {
     *value=(*value as f32).to_string().parse::<f64>().map_err(|_|bad())?;
 }
 },
 4=>{loss("CMYK-approximation")?;ch=ch[..3].iter().map(|c|(1.-c)*(1.-ch[3])).collect()},
 _=>{loss(code)?;continue}
 }
 if code.as_bytes()[0].is_ascii_lowercase(){state.fill=ch}else{state.stroke=ch}
 },
 "rg"|"RG"|"g"|"G"=>{
 let mut channels=args()?;
 if channels.len()==1{channels=vec![channels[0];3]}
 if matches!(code,"g"|"rg"){state.fill=channels}else{state.stroke=channels}
 },
 "J"|"j"=>{
 let [v]:[f64;1]=args()?.try_into().map_err(|_|bad())?;
 if ![0.,1.,2.].contains(&v){return Err(bad())}
 if code=="J"{state.cap=["butt","round","square"][v as usize]}else{state.join=["miter","round","bevel"][v as usize]}
 },
 "M"=>if args()?!=[4.]{loss("miter-limit")?},
 "w"=>state.width=*args()?.first().ok_or_else(bad)?,
 "m"|"l"|"c"|"h"=>cmds.push(json!({"type":if code=="h"{"Z".to_owned()}else{code.to_uppercase()},"points":args()?})),
 "re"=>{
 let [x,y,w,h]:[f64;4]=args()?.try_into().map_err(|_|bad())?;
 for(k,p)in ["M","L","L","L","Z"].iter().zip([vec![x,y],vec![x+w,y],vec![x+w,y+h],vec![x,y+h],vec![]]){cmds.push(json!({"type":k,"points":p}))}
 },
 "n"=>cmds.clear(),
 "S"|"s"|"f"|"F"|"f*"|"B"|"B*"|"b"|"b*" if !cmds.is_empty()=>{
 if code.starts_with(['s','b']){cmds.push(json!({"type":"Z","points":[]}))}
 let num=styles.len()+1;let key=format!("paint{num}");
 let mut ink=json!({"id":key,"fill":if matches!(code,"S"|"s"){V::Null}else{json!({"type":if state.fill.len()==4{"cmyk"}else{"srgb"},"channels":state.fill})}});
 if code.starts_with(['s','S','b','B']){ink["stroke"]=json!({"width":state.width.max(0.01),"cap":state.cap,"join":state.join,"color":{"type":if state.stroke.len()==4{"cmyk"}else{"srgb"},"channels":state.stroke}})}
 styles.push(ink);
 children.push(json!({"id":format!("path{num}"),"name":format!("path{num}"),"transform":state.m,"visible":true,"locked":false,"opacity":1,"content":{"type":"path","commands":cmds,"style":key,"fillRule":if code.ends_with('*'){"evenodd"}else{"nonzero"}},"origin":{"source":"src","method":"pdf","locator":format!("page{index}")}}));
 cmds.clear()
 },
 _=>loss(code)?
 }
        }
        if !parents.is_empty() {
            return Err(bad());
        }
        boards.push(json!({"id":format!("page{index}"),"name":format!("Page {index}"),"width":right-left,"height":top-bottom,"children":children}));
    }
    if styles.is_empty() {
        return Err(err("LOSS", "/data"));
    }
    let d = json!({"schemaVersion":"0.2.0","id":"pdf","revision":0,"unit":"pt","artboards":boards,"styles":styles,"components":[],"assets":[{"id":"src","kind":"source","sha256":format!("{:x}",Sha256::digest(&raw))}],"losses":losses});
    Ok(json!({"document":d,"layers":layers,"inspection":info}))
}
