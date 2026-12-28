use crate::svg_geometry::{num, BAD, R};
use base64::{engine::general_purpose::STANDARD, Engine};
use regex::Regex;
use sha2::{Digest, Sha256};
use std::{collections::BTreeMap, sync::LazyLock};

pub fn embedded(uri: &str) -> R<String> {
    let (prefix, data) = uri.split_once(',').ok_or("UNSUPPORTED")?;
    let sig: &[u8] = match prefix {
        "data:image/png;base64" => b"\x89PNG\r\n\x1a\n",
        "data:image/jpeg;base64" => b"\xff\xd8\xff",
        _ => return Err("UNSUPPORTED"),
    };
    let raw = STANDARD.decode(data).map_err(|_| BAD)?;
    if !raw.starts_with(sig) {
        return Err(BAD);
    }
    Ok(format!("{:x}", Sha256::digest(raw)))
}
pub fn fraction(v: &str) -> R<f64> {
    if let Some(t) = v.trim().strip_suffix('%') {
        Ok(num(t)? / 100.)
    } else {
        num(v)
    }
}
pub fn reference(v: &str) -> R<String> {
    static RE: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r#"^url\(\s*['"]?#([a-zA-Z][a-zA-Z0-9_.-]{0,63})['"]?\s*\)$"#).unwrap()
    });
    Ok(RE.captures(v.trim()).ok_or("UNSUPPORTED")?[1].to_owned())
}
type Props = Vec<(String, String, bool)>;
pub struct Rule {
    kind: String,
    parts: Vec<String>,
    rank: (usize, usize, bool),
    values: std::sync::Arc<Props>,
}
fn declarations(text: &str, lost: &mut Vec<String>) -> R<Props> {
    let mut out = vec![];
    for pair in text.split(';').filter(|s| !s.trim().is_empty()) {
        let (k, v) = pair.split_once(':').ok_or(BAD)?;
        let k = k.trim().to_ascii_lowercase();
        let v = v.trim();
        if k.is_empty() || v.is_empty() {
            return Err(BAD);
        }
        if !crate::svg_reader::css_property(&k) {
            lost.push(k);
            continue;
        }
        if v.len() > 1024 {
            return Err("LIMIT");
        }
        out.push((
            k,
            v.strip_suffix("!important").unwrap_or(v).trim().to_owned(),
            v.ends_with("!important"),
        ))
    }
    Ok(out)
}
pub fn stylesheet(text: &str, lost: &mut Vec<String>) -> R<Vec<Rule>> {
    static COMMENT: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?s)/\*.*?\*/").unwrap());
    static SELECTOR: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"^([a-zA-Z][a-zA-Z0-9-]*|\*)?((?:[.#][a-zA-Z_][a-zA-Z0-9_-]*)*)$").unwrap()
    });
    static PART: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"[.#][a-zA-Z0-9_-]+").unwrap());
    let mut rules = vec![];
    for block in COMMENT
        .replace_all(text, "")
        .split('}')
        .filter(|s| !s.trim().is_empty())
    {
        let Some((selectors, body)) = block.split_once('{').filter(|(_, b)| !b.contains('{'))
        else {
            lost.push("css".into());
            continue;
        };
        let props = std::sync::Arc::new(declarations(body, lost)?);
        for sel in selectors.split(',').map(str::trim) {
            let Some(cap) = SELECTOR.captures(sel).filter(|_| !sel.is_empty()) else {
                lost.push("selector".into());
                continue;
            };
            let kind = cap.get(1).map_or("", |m| m.as_str());
            let parts: Vec<_> = PART
                .find_iter(&cap[2])
                .map(|m| m.as_str().to_owned())
                .collect();
            if rules.len() >= 256 || parts.len() > 16 {
                return Err("LIMIT");
            }
            let rank = (
                sel.matches('#').count(),
                sel.matches('.').count(),
                !matches!(kind, "" | "*"),
            );
            rules.push(Rule {
                kind: kind.into(),
                parts,
                rank,
                values: props.clone(),
            });
        }
    }
    rules.sort_by_key(|r| r.rank);
    Ok(rules)
}
pub fn cascade(
    rules: &[Rule],
    tag: &str,
    raw: &mut BTreeMap<String, String>,
    lost: &mut Vec<String>,
) -> R<()> {
    let inline = declarations(raw.get("style").map_or("", String::as_str), lost)?;
    let mut important = BTreeMap::new();
    let id = raw.get("id").cloned().unwrap_or_default();
    let classes = raw.get("class").cloned().unwrap_or_default();
    let mut apply = |props: &Props| {
        for (k, v, high) in props {
            if *high {
                important.insert(k.clone(), v.clone());
            } else {
                raw.insert(k.clone(), v.clone());
            }
        }
    };
    for rule in rules {
        if !matches!(rule.kind.as_str(), "" | "*") && rule.kind != tag {
            continue;
        }
        if rule.parts.iter().all(|p| {
            if p.starts_with('#') {
                p[1..] == id
            } else {
                classes.split_whitespace().any(|v| v == &p[1..])
            }
        }) {
            apply(&rule.values)
        }
    }
    apply(&inline);
    raw.extend(important);
    Ok(())
}
