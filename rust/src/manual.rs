//! Local grammar for reviewable manual excerpts. Nothing is approved at extraction.
use crate::engine::*;
use base64::{engine::general_purpose::STANDARD, Engine};
use regex::Regex;
use serde_json::{json, Value as V};
use std::{collections::HashMap, sync::LazyLock};
static G: LazyLock<V> =
    LazyLock::new(|| serde_json::from_str(include_str!("../specification/manual.json")).unwrap());
const EDGES: [&str; 4] = ["left", "right", "top", "bottom"];
fn pattern(key: &str, group: &str) -> Regex {
    let aliases = G[group]
        .as_object()
        .unwrap()
        .values()
        .map(s)
        .collect::<Vec<_>>()
        .join("|");
    Regex::new(&s(&G[key]).replace(&format!("{{{group}}}"), &aliases)).unwrap()
}
fn aliases(group: &str) -> Vec<(&'static str, Regex)> {
    G[group]
        .as_object()
        .unwrap()
        .iter()
        .map(|(k, v)| (k.as_str(), Regex::new(&format!("^(?:{})$", s(v))).unwrap()))
        .collect()
}
static NUMERIC: LazyLock<Regex> = LazyLock::new(|| pattern("numeric", "labels"));
static QUADRANT: LazyLock<Regex> = LazyLock::new(|| pattern("quadrant", "corners"));
static CORNER: LazyLock<Regex> = LazyLock::new(|| pattern("corner", "corners"));
static LABELS: LazyLock<Vec<(&str, Regex)>> = LazyLock::new(|| aliases("labels"));
static CORNERS: LazyLock<Vec<(&str, Regex)>> = LazyLock::new(|| aliases("corners"));
static PALETTE: LazyLock<Regex> = LazyLock::new(|| Regex::new(s(&G["palette"])).unwrap());
static TEXT: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(&format!("(?i){}", s(&G["requiredText"]))).unwrap());
static FAMILY: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(&format!("(?i){}", s(&G["fontFamily"]))).unwrap());

pub fn extract(b: &V) -> Result<Vec<V>, V> {
    let mut rows = vec![];
    if let Some(file) = b.get("file") {
        let data = STANDARD
            .decode(s(&file["data"]))
            .map_err(|_| err("SHAPE", "/source"))?;
        rows = crate::excerpts(&data, s(&file["source"]), s(&file["format"]), None)
            .map_err(|e| e.0)?;
    }
    rows.extend_from_slice(a(&b["excerpts"]));
    if rows.len() > 64 {
        return Err(err("LIMIT", "/excerpts"));
    }
    Ok(rows)
}
fn number(text: &str) -> f64 {
    text.replace(',', ".").parse::<f64>().unwrap()
}
fn parse(raw: &str) -> Option<V> {
    let cleaned = raw.split_whitespace().collect::<Vec<_>>().join(" ");
    let text = cleaned.strip_suffix('.').unwrap_or(&cleaned);
    let low = text.to_lowercase();
    for (kind, items) in G["flags"].as_object().unwrap() {
        if a(items).iter().any(|v| v == &low) {
            return Some(json!({"check":kind}));
        }
    }
    if let Some(m) = TEXT.captures(raw.strip_suffix('.').unwrap_or(raw)) {
        return Some(json!({"check":"requiredText","value":&m[1]}));
    }
    if let Some(m) = FAMILY.captures(text) {
        return Some(json!({"check":"fontFamily","allowed":[m[1].trim()]}));
    }
    if let Some(m) = PALETTE.captures(&low) {
        return Some(
            json!({"check":"palette","allowed":m[1].split(',').map(|v|v.trim().to_uppercase()).collect::<Vec<_>>()}),
        );
    }
    if let Some(m) = QUADRANT.captures(&low) {
        let pair = CORNERS.iter().find(|(_, r)| r.is_match(&m[1]))?.0;
        let mut rule = json!({"check":"edgeDistances","units":"%"});
        for k in EDGES {
            rule[k] = json!({"min":if pair.split(',').any(|v|k==v){0}else{50}});
        }
        return Some(rule);
    }
    if let Some(m) = CORNER.captures(&low) {
        let pair = CORNERS.iter().find(|(_, r)| r.is_match(&m[1]))?.0;
        let mut rule = json!({"check":"edgeDistances","units":&m[3],"proposal":"translate"});
        for key in pair.split(',') {
            rule[key] = json!({"exact":number(&m[2])});
        }
        return Some(rule);
    }
    let m = NUMERIC.captures(&low)?;
    let kind = LABELS.iter().find(|(_, r)| r.is_match(&m[2]))?.0;
    let qualifiers = [1, 3, 4]
        .into_iter()
        .filter_map(|i| m.get(i).map(|x| x.as_str()))
        .collect::<Vec<_>>();
    if qualifiers.len() > 1 {
        return None;
    }
    let q = qualifiers.first().copied().unwrap_or("");
    let v = number(&m[5]);
    let unit = m
        .get(6)
        .or_else(|| m.get(8))
        .map(|x| x.as_str())
        .unwrap_or("");
    let mut bounds = if let Some(value) = m.get(7) {
        let hi = number(value.as_str());
        if !matches!(q, "" | "entre" | "between")
            || (m.get(6).is_some() && m.get(8).is_some() && m[6] != m[8])
            || hi < v
        {
            return None;
        }
        json!({"min":v,"max":hi})
    } else {
        if matches!(q, "entre" | "between") {
            return None;
        }
        let k = if a(&G["minimum"]).iter().any(|x| x == q) {
            "min"
        } else if a(&G["maximum"]).iter().any(|x| x == q) {
            "max"
        } else {
            "exact"
        };
        json!({(k):v})
    };
    if matches!(kind, "characters" | "count" | "fontWeight") {
        if !unit.is_empty() || bounds.as_object()?.values().any(|v| f(v).fract() != 0.) {
            return None;
        }
        bounds["check"] = json!(kind);
        return Some(bounds);
    }
    if kind == "effectiveDpi" {
        return (matches!(unit, "dpi" | "ppp") && bounds.get("min").is_some())
            .then(|| json!({"check":kind,"minimum":v}));
    }
    if !matches!(unit, "px" | "pt" | "mm" | "%") {
        return None;
    }
    if EDGES.contains(&kind) {
        return Some(
            json!({"check":"edgeDistances","units":unit,"proposal":"translate",(kind):bounds}),
        );
    }
    if unit == "%" && !matches!(kind, "width" | "height") {
        return None;
    }
    if kind == "grid" {
        return (bounds.get("exact").is_some() && v > 0.)
            .then(|| json!({"check":kind,"units":unit,"step":v}));
    }
    if kind == "bleed" {
        return bounds
            .get("min")
            .map(|_| json!({"check":kind,"units":unit,"minimum":v}));
    }
    bounds["check"] = json!(kind);
    bounds["units"] = json!(unit);
    Some(bounds)
}

pub fn interpret(rows: &[V], selector: &V) -> Result<(Vec<V>, Vec<V>), V> {
    let mut drafts = vec![];
    let mut pending = vec![];
    for (i, row) in rows.iter().enumerate() {
        for (line, raw) in s(&row["text"])
            .replace("\r\n", "\n")
            .replace('\r', "\n")
            .split('\n')
            .enumerate()
        {
            let j = line + 1;
            let text = raw.trim();
            if text.is_empty() {
                continue;
            }
            if drafts.len() + pending.len() >= 4096 {
                return Err(err("LIMIT", "/lines"));
            }
            let example = matches!(s(&row["kind"]), "approved" | "rejected");
            let control = if !example && text.chars().count() <= 512 {
                parse(text)
            } else {
                None
            };
            if let Some(mut control) = control.filter(|_| drafts.len() < 128) {
                let mut reference = s(&row["source"]).chars().take(192).collect::<String>();
                if let Some(page) = row["page"].as_f64() {
                    reference += &format!(" · p. {}", page as u64)
                }
                reference += &format!(" · L{j}");
                control["id"] = json!(format!("source{}line{j}", i + 1));
                control["reference"] = json!(reference);
                control["selector"] = if selector.is_null() {
                    json!({})
                } else {
                    selector.clone()
                };
                drafts.push(
                    json!({"excerpt":i,"line":j,"kind":row["kind"],"text":text,"control":control}),
                );
            } else {
                let reason = if example {
                    "example"
                } else if drafts.len() == 128
                    && text.chars().count() <= 512
                    && parse(text).is_some()
                {
                    "capacity"
                } else {
                    "unrecognized"
                };
                pending.push(json!({"excerpt":i,"line":j,"reason":reason}));
            }
        }
    }
    Ok((drafts, pending))
}

pub fn contradictions(book: &V) -> Vec<V> {
    let mut groups: HashMap<String, Vec<(f64, f64, bool, &V)>> = HashMap::new();
    let mut problems = vec![];
    for rule in a(&book["rules"]) {
        if ["when", "dependsOn", "exception"]
            .iter()
            .any(|k| rule.get(*k).is_some())
        {
            continue;
        }
        let label = s(&rule["check"]);
        let edges: &[&str] = if label == "edgeDistances" {
            &EDGES
        } else {
            &[""]
        };
        for &edge in edges {
            let interval = if edge.is_empty() { rule } else { &rule[edge] };
            if !["min", "max", "exact"]
                .iter()
                .any(|k| interval.get(*k).is_some())
            {
                continue;
            }
            let mut identity = json!([
                label,
                edge,
                rule.get("selector").cloned().unwrap_or_else(|| json!({})),
                rule.get("units").unwrap_or(&book["units"]),
                rule["precision"].as_str().unwrap_or("box"),
                rule["bounds"].as_str().unwrap_or("painted")
            ]);
            identity.sort_all_objects();
            let group = groups.entry(identity.to_string()).or_default();
            let mut lo = interval["exact"]
                .as_f64()
                .or(interval["min"].as_f64())
                .unwrap_or(f64::NEG_INFINITY);
            let mut hi = interval["exact"]
                .as_f64()
                .or(interval["max"].as_f64())
                .unwrap_or(f64::INFINITY);
            let closed = rule["inclusive"] != false || lo == hi;
            let tol = rule["tolerance"].as_f64().unwrap_or(0.) + if closed { 1e-6 } else { 0. };
            lo -= tol;
            hi += tol;
            for &(a, b, inclusive, old) in group.iter() {
                if lo.max(a) > hi.min(b) || (lo.max(a) == hi.min(b) && !(closed && inclusive)) {
                    problems.push(json!({"reason":"incompatible_bounds","previous":old,"incoming":rule["id"],"field":if edge.is_empty(){label}else{edge}}));
                    if problems.len() >= 256 {
                        return problems;
                    }
                }
            }
            group.push((lo, hi, closed, &rule["id"]));
        }
    }
    problems
}

pub fn learn(b: &V) -> Reply {
    let samples = a(&b["samples"]);
    let selector = &b["selector"];
    if !samples.is_empty()
        && (!selector.as_object().is_some_and(|o| !o.is_empty())
            || selector.get("brand").is_some()
            || selector.get("format").is_some())
    {
        return Err(err("SHAPE", "/selector"));
    }
    let mut groups: Vec<V> = vec![];
    let mut missing = vec![];
    let approved = samples.iter().filter(|x| x["kind"] == "approved").count();
    let mut seen = std::collections::HashSet::new();
    for (i, item) in samples.iter().enumerate() {
        let doc = &item["document"];
        crate::pipeline::valid(doc)?;
        if !seen.insert(crate::campaign::fingerprint(&json!({"document":doc}))) {
            return Err(err("DUPLICATE", "/samples"));
        }
        let rows: Vec<_> = crate::measure::measure(item)?
            .into_iter()
            .filter(|r| {
                selector
                    .as_object()
                    .unwrap()
                    .iter()
                    .all(|(k, v)| r[k] == *v)
            })
            .collect();
        if rows.len() != 1
            || rows[0]["visible"] != true
            || (["role", "component", "variant"]
                .iter()
                .any(|k| selector.get(*k).is_some())
                && rows[0]["verification"] != "confirmed")
        {
            missing.push(i);
            continue;
        }
        let row = &rows[0];
        let mut record = |control: V| {
            let idx = groups
                .iter()
                .position(|x| x["control"] == control)
                .unwrap_or_else(|| {
                    groups.push(json!({"control":control,"approved":[],"rejected":[]}));
                    groups.len() - 1
                });
            groups[idx][s(&item["kind"])]
                .as_array_mut()
                .unwrap()
                .push(json!(i));
        };
        if row["family"].is_string() {
            record(json!({"check":"fontFamily","allowed":[row["family"]]}))
        }
        if row["component"].is_string() && row["verification"] == "confirmed" {
            record(json!({"check":"approvedComponent","allowed":[row["component"]]}))
        }
        let colors = a(&row["colors"]);
        if !colors.is_empty() && colors.iter().all(V::is_string) {
            let unique: std::collections::BTreeSet<_> = colors.iter().map(s).collect();
            if unique.len() <= 128 {
                record(json!({"check":"palette","allowed":unique}))
            }
        }
        if row["uncertain"] == true {
            continue;
        }
        let [x, y, w, h] = std::array::from_fn(|j| f(&row["box"][j]));
        let [width, height] = std::array::from_fn(|j| f(&row["size"][j]));
        for (key, v) in [
            ("width", w),
            ("height", h),
            ("left", x),
            ("right", width - x - w),
            ("top", y),
            ("bottom", height - y - h),
        ] {
            if !(0.0..=1e8).contains(&v) {
                continue;
            }
            let rounded = (v * 1000. + 0.5).floor() / 1000.;
            if EDGES.contains(&key) {
                record(
                    json!({"check":"edgeDistances","units":doc["unit"],"tolerance":0.0005,(key):{"exact":rounded}}),
                )
            } else {
                record(json!({"check":key,"units":doc["unit"],"exact":rounded,"tolerance":0.0005}))
            }
        }
        if x > 0. && y > 0. {
            for step in [32, 24, 16, 12, 10, 8, 6, 5, 4, 2] {
                if x % step as f64 == 0. && y % step as f64 == 0. {
                    record(json!({"check":"grid","units":doc["unit"],"step":step}));
                    break;
                }
            }
        }
    }
    for (i, fact) in groups.iter_mut().enumerate() {
        let count = a(&fact["approved"]).len();
        fact["suggested"] = json!(approved >= 2 && count == approved);
        fact["control"]["id"] = json!(format!("observed{}", i + 1));
        fact["control"]["selector"] = selector.clone();
        fact["control"]["reference"] = json!(format!("{} · {count}/{approved}", s(&b["id"])));
    }
    let sources: Vec<_> = samples
        .iter()
        .map(|x| json!({"source":x["source"],"kind":x["kind"]}))
        .collect();
    Ok(json!({"groups":groups,"missing":missing,"approvedCount":approved,"sources":sources}))
}
