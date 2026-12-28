use super::label;
use serde_json::{json, Value as V};
pub fn catalog(lines: &[&str], legacy: bool) -> Result<Vec<V>, V> {
    let mut styles: Vec<V> = vec![];
    let mut active = false;
    for (i, line) in lines.iter().enumerate() {
        let t = line.trim();
        if t == "/KnownStyle :" {
            active = true;
            continue;
        }
        if !active {
            continue;
        }
        if t == "/Execution ;" || t.starts_with("%AI9_EndArtStyles") {
            active = false;
            continue;
        }
        if t.ends_with(" /Name ,") && t.contains('(') {
            if styles.len() >= 512 {
                break;
            }
            styles.push(json!({"name":label(t,legacy)?,"filters":[]}));
            continue;
        }
        if !t.starts_with("(Adobe ") || !t.ends_with(" /Filter ,") {
            continue;
        }
        let Some(style) = styles.last_mut() else {
            continue;
        };
        let filters = style["filters"].as_array_mut().unwrap();
        if filters.len() >= 32 {
            continue;
        }
        let name = label(t, legacy)?;
        let mut params = json!({});
        let mut enabled = true;
        for entry in lines[i + 1..].iter().take(80) {
            let e = entry.trim();
            if [" /Dict ;", " /Filter ,", " /Part ,"]
                .iter()
                .any(|k| e.ends_with(k))
                || e == "/KnownStyle :"
            {
                break;
            }
            if e == "0 /Visible ," {
                enabled = false
            }
            if e.len() > 1024 {
                continue;
            }
            let toks: Vec<_> = e.split_whitespace().collect();
            if toks.len() == 4
                && matches!(toks[1], "/Real" | "/Int" | "/Bool")
                && toks[2].len() < 40
            {
                if let Some(key) = toks[2].strip_prefix('(').and_then(|k| k.strip_suffix(')')) {
                    if let Ok(v) = toks[0].parse::<f64>() {
                        if v.is_finite() {
                            params[key] = v.into()
                        }
                    }
                }
            }
        }
        let mut item = json!({"name":name,"parameters":params,"enabled":enabled});
        let kind = match name.as_str() {
            "Adobe Drop Shadow" => "shadow",
            "Adobe Fuzzy Mask" => "feather",
            "Adobe Gaussian Blur" => "blur",
            "Adobe Outer Glow" => "glow",
            _ => "",
        };
        if !kind.is_empty() {
            let num = |key: &str, default: f64, lo: f64, hi: f64| {
                params[key].as_f64().unwrap_or(default).clamp(lo, hi)
            };
            item["effect"] = json!({"type":kind,"radius":num("blur",num("Radius",num("radius",0.,0.,128.),0.,128.),0.,128.),"dx":num("horz",0.,-4096.,4096.),"dy":num("vert",0.,-4096.,4096.),"opacity":num("opac",1.,0.,1.)});
        }
        filters.push(item)
    }
    styles.retain(|s| !s["filters"].as_array().unwrap().is_empty());
    Ok(styles)
}
