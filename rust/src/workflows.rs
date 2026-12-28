//! Deterministic guide resolution and paginated template runs.
use crate::{
    audit::{evaluate, valid_date},
    engine::*,
    pipeline::{run, valid},
};
use serde_json::{json, Value as V};
use std::collections::{BTreeMap, BTreeSet, HashSet};
pub fn resolve(b: &V) -> Reply {
    let mut versions = vec![];
    let mut sources = json!({});
    let mut resolved = json!({});
    let mut order = vec![];
    let mut tokens = json!({});
    let mut priorities = json!({});
    let mut conflicts = vec![];
    let mut seen = HashSet::new();
    let today = s(&b["date"]);
    if !valid_date(today) {
        return Err(err("SHAPE", "/date"));
    }
    let mut guides: Vec<_> = a(&b["guides"]).iter().collect();
    guides.sort_by_key(|g| (f(&g["precedence"]) as u64, s(&g["id"])));
    for g in guides {
        let key = s(&g["id"]);
        if !seen.insert(key) {
            return Err(err("DUPLICATE", "/guides"));
        }
        if g["approved"] != true {
            return Err(err("LOCKED", "/guides"));
        }
        if let Some(day) = g["effective"].as_str() {
            if !valid_date(day) {
                return Err(err("SHAPE", "/date"));
            }
            if day > today {
                continue;
            }
        }
        let version = json!({"id":key,"version":g["version"],"precedence":g["precedence"],"source":g["source"]});
        versions.push(version.clone());
        let mut scope = HashSet::new();
        for rule in a(&g["controls"]) {
            let rid = s(&rule["id"]);
            if !scope.insert(rid) {
                return Err(err("DUPLICATE", "/guides/controls"));
            }
            if !resolved[rid].is_null() {
                if !a(&g["overrides"]).contains(&rule["id"])
                    || f(&sources[rid]["precedence"]) == f(&g["precedence"])
                {
                    conflicts
                        .push(json!({"rule":rid,"previous":sources[rid]["id"],"incoming":key}));
                    continue;
                }
            } else {
                order.push(rid)
            }
            sources[rid] = version.clone();
            resolved[rid] = rule.clone();
            if rule["reference"].is_null() {
                resolved[rid]["reference"] = g["source"].clone()
            }
        }
        if let Some(map) = g["tokens"].as_object() {
            for (k, v) in map {
                if tokens.get(k).is_some()
                    && tokens[k] != *v
                    && (!a(&g["overrides"]).contains(&json!(k)) || priorities[k] == g["precedence"])
                {
                    conflicts.push(json!({"token":k,"incoming":key}))
                } else {
                    tokens[k] = v.clone();
                    priorities[k] = g["precedence"].clone()
                }
            }
        }
    }
    if order.is_empty() || order.len() > 256 {
        return Err(err("LIMIT", "/controls"));
    }
    let mut book = json!({"version":"draft-1","id":b["id"],"rules":order.iter().map(|k|&resolved[*k]).collect::<Vec<_>>()});
    book["publication"] = json!({"effective":today,"versions":versions});
    for k in ["units", "scope"] {
        if !b[k].is_null() {
            book[k] = b[k].clone()
        }
    }
    conflicts.extend(crate::manual::contradictions(&book));
    let manual: Vec<_> = order
        .iter()
        .map(
            |k| json!({"id":k,"control":resolved[*k],"check":resolved[*k]["check"],"reference":resolved[*k]["reference"]}),
        )
        .collect();
    Ok(
        json!({"rules":if conflicts.is_empty(){book}else{V::Null},"tokens":tokens,"conflicts":conflicts,"versions":versions,"effective":today,"sources":sources,"manual":manual}),
    )
}
pub fn evidence(b: &V) -> Reply {
    let rows = crate::manual::extract(b)?;
    let (drafts, pending) = crate::manual::interpret(&rows, &b["selector"])?;
    let mut colors: BTreeMap<String, BTreeSet<usize>> = BTreeMap::new();
    let mut lengths = vec![];
    let hex = regex::Regex::new(r"#[0-9A-Fa-f]{6}\b").unwrap();
    let measure = regex::Regex::new(r"\b([0-9]{1,6}(?:[.,][0-9]{1,4})?) *(mm|px|pt)\b").unwrap();
    for (i, item) in rows.iter().enumerate() {
        let text = s(&item["text"]);
        for color in hex.find_iter(text) {
            colors
                .entry(color.as_str().to_uppercase())
                .or_default()
                .insert(i);
        }
        for x in measure.captures_iter(text) {
            lengths.push(json!({"value":x[1].replace(',',".").parse::<f64>().unwrap(),"unit":&x[2],"excerpt":i}))
        }
        if lengths.len() + colors.len() > 2048 {
            return Err(err("LIMIT", "/excerpts"));
        }
    }
    let values: Vec<_> = colors
        .into_iter()
        .map(|(k, v)| json!({"value":k,"excerpts":v}))
        .collect();
    Ok(
        json!({"id":b["id"],"version":0,"approved":false,"colors":values,"measurements":lengths,"excerpts":rows,"drafts":drafts,"pending":pending,"observations":crate::manual::learn(b)?}),
    )
}
pub fn campaign(b: &V) -> Reply {
    let identity = crate::campaign::fingerprint(b);
    if b.get("resume").is_some_and(|v| v != &identity) {
        return Err(err("REVISION", "/resume"));
    }
    let templates = a(&b["templates"]);
    let rows = a(&b["rows"]);
    for group in [templates, rows] {
        if group
            .iter()
            .map(|v| s(&v["id"]))
            .collect::<HashSet<_>>()
            .len()
            != group.len()
        {
            return Err(err("DUPLICATE", ""));
        }
    }
    let total = templates.len() * rows.len();
    let start = b["offset"].as_f64().unwrap_or(0.) as usize;
    let mut end = total.min(start + b["limit"].as_f64().unwrap_or(20.) as usize);
    let mut results = vec![];
    let mut budget = 24 * 1024 * 1024usize;
    let mut remaining = 256usize;
    for i in start..end {
        let (t, row) = (&templates[i % templates.len()], &rows[i / templates.len()]);
        let attempts = if t["layout"].is_object() {
            t["layout"]["attempts"].as_f64().unwrap_or(32.) as usize
        } else {
            1
        };
        if attempts > remaining {
            end = i;
            break;
        }
        remaining -= attempts;
        let mut item = json!({"id":format!("{}/{}",s(&row["id"]),s(&t["id"])),"seed":b["seed"].as_f64().unwrap_or(0.)});
        let result = (|| -> Result<(), V> {
            let mut doc = t["document"].clone();
            valid(&doc)?;
            let mut ops = vec![];
            for v in a(&row["values"]) {
                if !a(&t["slots"]).contains(&v["target"]) {
                    return Err(err("LOCKED", "/slots"));
                }
                ops.push(json!({"type":"setText","target":v["target"],"value":v["value"]}));
            }
            if !ops.is_empty() {
                doc=core("operations",&json!({"document":doc,"baseRevision":doc["revision"],"dryRun":false,"operations":ops}))?["document"].take();
            }
            let mut req = json!({"document":doc,"rules":t["rules"]});
            if !t["semantics"].is_null() {
                req["semantics"] = t["semantics"].clone()
            }
            if let Some(ctx) = t.get("context") {
                req["context"] = ctx.clone();
            }
            let report = if let Some(layout) = t.get("layout") {
                let (design, audit, summary) =
                    crate::layout::search(&req, layout, f(&item["seed"]) as usize)?;
                doc = design;
                item["layout"] = summary;
                audit
            } else {
                evaluate(&req)?
            };
            let approved = report["decision"] == "approved";
            item["audit"] = report;
            item["document"] = doc.clone();
            if approved && !b["format"].is_null() {
                if a(&doc["artboards"]).len() > 1
                    && !a(&item["audit"]["findings"]).iter().any(|f| {
                        f["status"] == "pass" && f["artboard"] == doc["artboards"][0]["id"]
                    })
                {
                    return Err(err("LOCKED", "/artboard"));
                }
                item["export"] = run(
                    "export",
                    &json!({"document":doc,"format":b["format"],"strict":true,"artboard":doc["artboards"][0]["id"],"width":b["width"].as_f64().unwrap_or(1024.) as u64}),
                )?;
            }
            Ok(())
        })();
        if let Err(e) = result {
            item["error"] = e
        }
        let size = item.to_string().len();
        if size > budget {
            if results.is_empty() {
                return Err(err("LIMIT", "/rows"));
            }
            end = i;
            break;
        }
        budget -= size;
        results.push(item);
    }
    Ok(
        json!({"total":total,"completed":end,"fingerprint":identity,"results":results,"next":(end<total).then_some(end)}),
    )
}

pub fn csv_rows(b: &V) -> Reply {
    let bad = || err("SHAPE", "/csv");
    let mut reader = csv::Reader::from_reader(s(&b["csv"]).as_bytes());
    let headers = reader.headers().map_err(|_| bad())?.clone();
    if headers.get(0) != Some("id")
        || headers.len() > 33
        || headers.iter().collect::<HashSet<_>>().len() != headers.len()
    {
        return Err(bad());
    }
    let key = regex::Regex::new("^[A-Za-z][A-Za-z0-9_.-]{0,63}$").unwrap();
    if headers.iter().any(|k| !key.is_match(k)) {
        return Err(bad());
    }
    let mut rows = vec![];
    for row in reader.records() {
        let fields = row.map_err(|_| bad())?;
        if !key.is_match(&fields[0]) || fields.iter().any(|v| v.chars().count() > 65536) {
            return Err(bad());
        }
        let values: Vec<_> = headers
            .iter()
            .zip(fields.iter())
            .skip(1)
            .map(|(k, v)| json!({"target":k,"value":v}))
            .collect();
        rows.push(json!({"id":&fields[0],"values":values}));
        if rows.len() > 100 {
            return Err(err("LIMIT", "/csv"));
        }
    }
    if rows.is_empty() {
        return Err(bad());
    }
    Ok(json!({"rows":rows}))
}
