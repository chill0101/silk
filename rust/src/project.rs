//! Portable SVG + JSON project directories and zip archives.
use crate::{
    engine::{a, err, s},
    sdk::{Design, Error, Format, Result},
};
use base64::{engine::general_purpose::STANDARD, Engine};
use serde_json::{json, Value as V};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, HashMap, HashSet},
    io::{Cursor, Read, Write},
};
use zip::{write::SimpleFileOptions, ZipArchive, ZipWriter};

const LIMIT: usize = 96 * 1024 * 1024;
const ENTRIES: usize = 2048;
const SIDES: [(&str, &str); 6] = [
    ("rules", "guidelines/rules.json"),
    ("semantics", "guidelines/semantics.json"),
    ("tokens", "guidelines/brand.tokens.json"),
    ("template", "templates/default.json"),
    ("audit", "reports/audit.json"),
    ("inspection", "reports/import.json"),
];
pub type Files = BTreeMap<String, Vec<u8>>;
pub fn digest(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}
fn bad() -> Error {
    err("SHAPE", "/files").into()
}
fn limit() -> Error {
    err("LIMIT", "/files").into()
}
fn safe(name: &str) -> Result<()> {
    if name.len() > 256
        || name.contains(['\\', ':'])
        || name.chars().any(|c| c.is_control())
        || name
            .split('/')
            .any(|p| matches!(p, "" | "." | "..") || p.ends_with([' ', '.']))
    {
        return Err(bad());
    }
    Ok(())
}
fn check(files: &Files) -> Result<()> {
    let mut names = HashSet::new();
    if files.len() > ENTRIES || files.values().map(Vec::len).sum::<usize>() > LIMIT {
        return Err(limit());
    }
    for key in files.keys() {
        safe(key)?;
        if !names.insert(key.to_lowercase()) {
            return Err(err("DUPLICATE", "/files").into());
        }
    }
    Ok(())
}
fn data<'a>(files: &'a Files, path: &str) -> Result<&'a [u8]> {
    files
        .get(path)
        .map(Vec::as_slice)
        .ok_or_else(|| err("REFERENCE", "/files").into())
}
fn decode(files: &Files, path: &str) -> Result<V> {
    let v: V = serde_json::from_slice(data(files, path)?).map_err(|_| bad())?;
    if !v.is_object() {
        return Err(bad());
    }
    Ok(v)
}
pub fn namespace(d: &mut V, prefix: &str) {
    fn scan(v: &V, ids: &mut HashMap<String, String>, prefix: &str) {
        if let Some(id) = v["id"].as_str() {
            ids.insert(id.into(), format!("{prefix}{}", ids.len()));
        }
        if let Some(o) = v.as_object() {
            for x in o.values() {
                scan(x, ids, prefix)
            }
        }
        for x in a(v) {
            scan(x, ids, prefix)
        }
    }
    fn remap(v: &mut V, key: &str, ids: &HashMap<String, String>, prefix: &str) {
        match v {
            V::Object(o) => {
                for (k, mut value) in std::mem::take(o) {
                    if key != "values" {
                        remap(&mut value, &k, ids, prefix);
                    }
                    let k = if matches!(key, "overrides" | "values") {
                        ids.get(&k).cloned().unwrap_or(k)
                    } else {
                        k
                    };
                    o.insert(k, value);
                }
            }
            V::Array(xs) => {
                for x in xs {
                    remap(x, key, ids, prefix)
                }
            }
            V::String(x) if key == "story" => {
                *x = format!("{prefix}{}", &digest(x.as_bytes())[..20])
            }
            V::String(x)
                if matches!(
                    key,
                    "id" | "style"
                        | "component"
                        | "clipPath"
                        | "mask"
                        | "source"
                        | "asset"
                        | "target"
                        | "ref"
                        | "fields"
                ) =>
            {
                if let Some(new) = ids.get(x) {
                    *x = new.clone()
                }
            }
            _ => (),
        }
    }
    let mut ids = HashMap::new();
    scan(d, &mut ids, prefix);
    remap(d, "", &ids, prefix);
}
fn combine(mut inputs: Vec<Design>) -> Result<Design> {
    let mut d = inputs.remove(0).document;
    for (i, mut next) in inputs.into_iter().enumerate() {
        if d["unit"] != next.document["unit"] {
            return Err(err("SHAPE", "/unit").into());
        }
        namespace(&mut next.document, &format!("import{}_", i + 1));
        for key in [
            "artboards",
            "styles",
            "assets",
            "resources",
            "components",
            "losses",
        ] {
            if d[key].is_null() {
                d[key] = json!([])
            }
            d[key]
                .as_array_mut()
                .ok_or_else(bad)?
                .extend_from_slice(a(&next.document[key]));
        }
    }
    Design::from_document(d)
}
#[derive(Clone, Debug)]
pub struct Project {
    pub design: Design,
    pub metadata: V,
    pub changed: Vec<String>,
}
impl Project {
    pub fn new(design: Design) -> Self {
        let mut metadata = json!({});
        if design.inspection.as_object().is_some_and(|v| !v.is_empty()) {
            metadata["inspection"] = design.inspection.clone();
        }
        Self {
            design,
            metadata,
            changed: vec![],
        }
    }
    pub fn files(&self) -> Result<Files> {
        let d = self.design.document();
        let mut files = Files::new();
        files.insert("document.json".into(), d.to_string().into_bytes());
        let mut manifest =
            json!({"profile":"open-design/1","artboards":[],"sidecars":{},"files":{}});
        for b in a(&d["artboards"]) {
            let path = format!("artboards/{}.svg", s(&b["id"]));
            files.insert(
                path.clone(),
                self.design
                    .render(Format::Svg, &json!({"artboard":b["id"]}))?
                    .data,
            );
            manifest["artboards"]
                .as_array_mut()
                .unwrap()
                .push(json!({"id":b["id"],"name":b["name"],"file":path}));
        }
        for part in a(&d["components"]) {
            let b = &d["artboards"][0];
            let mut standalone = d.clone();
            let mut sheet = json!({"id":part["id"],"name":"Preview","width":b["width"],"height":b["height"],"children":part["children"]});
            if part["bounds"].is_array() {
                sheet["width"] = part["bounds"][0].clone();
                sheet["height"] = part["bounds"][1].clone()
            }
            standalone["artboards"] = json!([sheet]);
            standalone["components"] = json!([]);
            standalone["losses"] = json!([]);
            files.insert(
                format!("components/{}.svg", s(&part["id"])),
                Design::from_document(standalone)?
                    .render(Format::Svg, &V::Null)?
                    .data,
            );
        }
        for asset in a(&d["assets"]) {
            if let Some(uri) = asset["data"].as_str() {
                let ext = if uri.starts_with("data:image/png;") {
                    "png"
                } else {
                    "jpg"
                };
                let bytes = STANDARD
                    .decode(uri.split_once(',').ok_or_else(bad)?.1)
                    .map_err(|_| bad())?;
                files.insert(format!("assets/{}.{ext}", s(&asset["id"])), bytes);
            }
        }
        for (k, v) in self.metadata.as_object().ok_or_else(bad)? {
            if !v.is_object() {
                return Err(bad());
            }
            let path = SIDES.iter().find(|(key, _)| *key == k).ok_or_else(bad)?.1;
            files.insert(path.into(), v.to_string().into_bytes());
            manifest["sidecars"][k] = path.into();
        }
        for (path, bytes) in &files {
            manifest["files"][path] = digest(bytes).into()
        }
        files.insert("project.json".into(), manifest.to_string().into_bytes());
        check(&files)?;
        Ok(files)
    }
    pub fn from_files(files: &Files) -> Result<Self> {
        check(files)?;
        let m = decode(files, "project.json")?;
        let boards = a(&m["artboards"]);
        if m["profile"] != "open-design/1" || boards.is_empty() || boards.len() > 128 {
            return Err(bad());
        }
        let paths = boards
            .iter()
            .map(|b| b["file"].as_str().ok_or_else(bad))
            .collect::<Result<Vec<_>>>()?;
        if paths.iter().collect::<HashSet<_>>().len() != paths.len() {
            return Err(bad());
        }
        let hashes = m["files"].as_object().ok_or_else(bad)?;
        if !hashes.contains_key("document.json") || paths.iter().any(|p| !hashes.contains_key(*p)) {
            return Err(err("REFERENCE", "/files").into());
        }
        let mut changed = Vec::new();
        for (key, hash) in hashes {
            if hash != &digest(data(files, key)?) {
                if !paths.contains(&key.as_str()) && !SIDES.iter().any(|(_, p)| *p == key) {
                    return Err(err("REVISION", "/files").into());
                }
                changed.push(key.clone());
            }
        }
        let mut meta = json!({});
        for (k, name) in m["sidecars"].as_object().ok_or_else(bad)? {
            let path = name.as_str().ok_or_else(bad)?;
            if !SIDES.contains(&(k.as_str(), path)) || !hashes.contains_key(path) {
                return Err(bad());
            }
            meta[k] = decode(files, path)?;
        }
        if !changed.is_empty() {
            meta.as_object_mut().unwrap().remove("audit");
        }
        let design = if changed.iter().any(|key| paths.contains(&key.as_str())) {
            for key in ["semantics", "template", "inspection"] {
                meta.as_object_mut().unwrap().remove(key);
            }
            combine(
                paths
                    .iter()
                    .map(|p| Design::from_bytes(data(files, p)?, Format::Svg))
                    .collect::<Result<Vec<_>>>()?,
            )?
        } else {
            let mut d = Design::from_document(decode(files, "document.json")?)?;
            if meta["inspection"].is_object() {
                d.inspection = meta["inspection"].clone()
            }
            d
        };
        Ok(Self {
            design,
            metadata: meta,
            changed,
        })
    }
    pub fn to_bytes(&self) -> Result<Vec<u8>> {
        let mut z = ZipWriter::new(Cursor::new(vec![]));
        for (key, value) in self.files()? {
            z.start_file(
                key,
                SimpleFileOptions::default().compression_method(zip::CompressionMethod::Deflated),
            )
            .map_err(|_| bad())?;
            z.write_all(&value)?;
        }
        Ok(z.finish().map_err(|_| bad())?.into_inner())
    }
    pub fn from_bytes(raw: &[u8]) -> Result<Self> {
        if raw.len() > LIMIT {
            return Err(limit());
        }
        let mut archive = ZipArchive::new(Cursor::new(raw)).map_err(|_| bad())?;
        if archive.len() > ENTRIES {
            return Err(limit());
        }
        let mut files = Files::new();
        let mut remaining = LIMIT;
        for i in 0..archive.len() {
            let mut entry = archive.by_index(i).map_err(|_| bad())?;
            if entry.is_dir() {
                continue;
            }
            let name = entry.name().to_owned();
            safe(&name)?;
            if entry.is_symlink() || entry.encrypted() {
                return Err(bad());
            }
            if entry.size() > remaining as u64 {
                return Err(limit());
            }
            let mut value = vec![];
            (&mut entry)
                .take(remaining as u64 + 1)
                .read_to_end(&mut value)?;
            if value.len() > remaining {
                return Err(limit());
            }
            remaining -= value.len();
            if files.insert(name, value).is_some() {
                return Err(err("DUPLICATE", "/files").into());
            }
        }
        Self::from_files(&files)
    }
    #[cfg(not(target_arch = "wasm32"))]
    pub fn open(path: impl AsRef<std::path::Path>) -> Result<Self> {
        use std::fs;
        use std::path::Path;
        let path = path.as_ref();
        if path.is_file() {
            if path.metadata()?.len() > LIMIT as u64 {
                return Err(limit());
            }
            return Self::from_bytes(&fs::read(path)?);
        }
        fn read(dir: &Path, root: &Path, files: &mut Files, remaining: &mut usize) -> Result<()> {
            for item in fs::read_dir(dir)? {
                let p = item?.path();
                let key = p
                    .strip_prefix(root)
                    .map_err(|_| bad())?
                    .to_str()
                    .ok_or_else(bad)?
                    .replace('\\', "/");
                safe(&key)?;
                if p.is_symlink() || !p.canonicalize()?.starts_with(root) {
                    return Err(bad());
                }
                if p.is_dir() {
                    read(&p, root, files, remaining)?
                } else {
                    if !p.is_file()
                        || p.metadata()?.len() > *remaining as u64
                        || files.len() >= ENTRIES
                    {
                        return Err(limit());
                    }
                    let bytes = fs::read(&p)?;
                    *remaining = remaining.checked_sub(bytes.len()).ok_or_else(limit)?;
                    files.insert(key, bytes);
                }
            }
            Ok(())
        }
        let root = path.canonicalize()?;
        let mut files = Files::new();
        let mut remaining = LIMIT;
        read(&root, &root, &mut files, &mut remaining)?;
        Self::from_files(&files)
    }
    #[cfg(not(target_arch = "wasm32"))]
    pub fn save(&self, path: impl AsRef<std::path::Path>) -> Result<()> {
        use std::fs;
        let path = path.as_ref();
        if path
            .extension()
            .is_some_and(|e| e.eq_ignore_ascii_case("zip"))
        {
            let bytes = self.to_bytes()?;
            fs::OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(path)?
                .write_all(&bytes)?;
        } else {
            let files = self.files()?;
            fs::create_dir(path)?;
            for (name, bytes) in files {
                let p = path.join(name);
                fs::create_dir_all(p.parent().ok_or_else(bad)?)?;
                fs::write(p, bytes)?;
            }
        }
        Ok(())
    }
}
