//! Deterministic search of authorized placements. Each trial starts from the same revision.
use crate::{audit::evaluate, engine::*, measure::measure};
use serde_json::{json, Value as V};
use std::collections::{HashMap, HashSet};

fn axis(n: usize, inset: f64, extent: f64) -> Vec<f64> {
    if extent < 2. * inset {
        return vec![];
    }
    if n == 1 {
        return vec![extent / 2.];
    }
    (0..n)
        .map(|i| inset + (extent - 2. * inset) * i as f64 / (n - 1) as f64)
        .collect()
}
fn choices(row: &V, spec: &V) -> Result<Vec<(V, f64)>, V> {
    if row["locked"] == true {
        return Err(err("LOCKED", "/layout/target"));
    }
    if row["visible"] != true || row["uncertain"] == true {
        return Err(err("OPERATION", "/layout/geometry"));
    }
    let [x, y, w, h] = std::array::from_fn(|i| f(&row["box"][i]));
    let [width, height] = std::array::from_fn(|i| f(&row["size"][i]));
    let [aa, b, c, d] = std::array::from_fn(|i| f(&row["parent"][i]));
    let det = aa * d - b * c;
    if det.abs() < 1e-6 || w.min(h) <= 0. {
        return Err(err("OPERATION", "/layout/geometry"));
    }
    let mut positions = vec![];
    if let Some(g) = spec.get("grid") {
        let xs = axis(f(&g["columns"]) as usize, f(&g["inset"]), width - w);
        for v in axis(f(&g["rows"]) as usize, f(&g["inset"]), height - h) {
            for &u in &xs {
                positions.push((u, v))
            }
        }
    } else {
        for pos in a(&spec["positions"]) {
            positions.push((f(&pos[0]), f(&pos[1])))
        }
    }
    if positions.is_empty() {
        return Err(err("OPERATION", "/layout/noSpace"));
    }
    let mut result = vec![];
    for (u, v) in positions {
        if u + w > width + 1e-6 || v + h > height + 1e-6 {
            return Err(err("OPERATION", "/layout/outside"));
        }
        let (dx, dy) = (u - x, v - y);
        let mut m = row["transform"].clone();
        m[4] = json!(f(&m[4]) + (d * dx - c * dy) / det);
        m[5] = json!(f(&m[5]) + (aa * dy - b * dx) / det);
        result.push((
            json!({"type":"setTransform","target":row["id"],"transform":m}),
            dx.abs() + dy.abs(),
        ));
    }
    Ok(result)
}
fn gcd(mut a: usize, mut b: usize) -> usize {
    while b != 0 {
        (a, b) = (b, a % b)
    }
    a
}
pub fn search(req: &V, layout: &V, seed: usize) -> Result<(V, V, V), V> {
    let doc = &req["document"];
    if a(&doc["artboards"]).len() != 1 {
        return Err(err("OPERATION", "/layout/artboards"));
    }
    let measured = measure(req)?;
    let rows: HashMap<_, _> = measured.iter().map(|r| (s(&r["id"]), r)).collect();
    let specs = a(&layout["movable"]);
    let targets: HashSet<_> = specs.iter().map(|v| s(&v["target"])).collect();
    if targets.len() != specs.len() {
        return Err(err("DUPLICATE", "/layout/target"));
    }
    let mut options = vec![];
    for spec in specs {
        let row = rows
            .get(s(&spec["target"]))
            .ok_or_else(|| err("REFERENCE", "/layout/target"))?;
        if a(&row["ancestors"]).iter().any(|v| targets.contains(s(v))) {
            return Err(err("OPERATION", "/layout/nested"));
        }
        options.push(choices(row, spec)?);
    }
    let total: usize = options.iter().map(Vec::len).product();
    let attempts = total.min(layout["attempts"].as_f64().unwrap_or(32.) as usize);
    let mut stride = seed % total + 1;
    while gcd(stride, total) != 1 {
        stride += 1
    }
    let prefer = layout["prefer"].as_str().unwrap_or("nearest");
    let mut ranked = vec![];
    let mut best = None;
    for i in 0..attempts {
        let index = (seed + i * stride) % total;
        let mut cursor = index;
        let mut ops = vec![];
        let mut travel = 0.;
        for group in &options {
            let (op, distance) = &group[cursor % group.len()];
            cursor /= group.len();
            travel += distance;
            ops.push(op);
        }
        let design = core(
            "operations",
            &json!({"document":doc,"baseRevision":doc["revision"],"operations":ops,"dryRun":false}),
        )?["document"]
            .take();
        let mut candidate = req.clone();
        candidate["document"] = design;
        let report = evaluate(&candidate)?;
        let issues: Vec<_> = a(&report["findings"])
            .iter()
            .filter(|v| matches!(s(&v["status"]), "fail" | "unknown"))
            .collect();
        let hard = issues.iter().filter(|v| v["severity"] == "error").count();
        let cost = (travel * 1000. + 0.5).floor() as u64;
        let score = (
            report["decision"] != "approved",
            hard,
            issues.len(),
            if prefer == "nearest" {
                cost
            } else {
                index as u64
            },
            i,
        );
        let conflicts: Vec<_> = issues.iter().take(16).map(|v| &v["id"]).collect();
        let summary = json!({"index":index,"decision":report["decision"],"blocking":hard,"issues":issues.len(),"travel":cost as f64/1000.,"operations":ops,"conflicts":conflicts});
        ranked.push((score, summary));
        if best.as_ref().is_none_or(|(old, _, _)| score < *old) {
            best = Some((score, candidate["document"].take(), report));
        }
    }
    ranked.sort_by_key(|p| p.0);
    let (_, design, report) = best.ok_or_else(|| err("SHAPE", "/layout/attempts"))?;
    let status = if report["decision"] == "approved" {
        "solved"
    } else if attempts == total {
        "exhausted"
    } else {
        "limited"
    };
    let alternatives: Vec<_> = ranked.iter().skip(1).take(3).map(|p| &p.1).collect();
    Ok((
        design,
        report,
        json!({"status":status,"prefer":prefer,"combinations":total,"evaluated":attempts,"selected":ranked[0].1,"alternatives":alternatives}),
    ))
}
