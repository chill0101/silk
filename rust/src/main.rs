use serde_json::Value;
use silk_engine::{validate, SCHEMA};
fn legacy() {
    if let Some(path) = std::env::args().nth(1).filter(|x| x != "self-test") {
        let raw = std::fs::read_to_string(path).expect("file");
        let doc = serde_json::from_str(raw.trim_start_matches('\u{feff}')).expect("JSON");
        let result = validate(&doc);
        println!("{}", result.err().unwrap_or("OK"));
        std::process::exit(i32::from(result.is_err()))
    }
    let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .unwrap();
    let read = |path: &str| -> Value {
        serde_json::from_slice(&std::fs::read(root.join(path)).unwrap()).unwrap()
    };
    for case in read("conformance/cases.json").as_array().unwrap() {
        let code = validate(&case["document"]).err().unwrap_or("OK");
        println!("{} {}", case["name"].as_str().unwrap(), code);
        assert_eq!(case["expected"], code);
    }
    let mut schema: Value = serde_json::from_str(SCHEMA).unwrap();
    for (name, data) in read("fixtures/workflow.json").as_object().unwrap() {
        schema["$ref"] = format!("#/$defs/{name}").into();
        assert!(
            jsonschema::validator_for(&schema).unwrap().is_valid(data),
            "{name}"
        );
        println!("{name} OK");
    }
}

use serde_json::json;
use silk_engine::{execute, load_rules, Design, Project};
use std::{io::Read, path::Path};
fn command(args: &[String]) -> Result<Value, Box<dyn std::error::Error>> {
    let cmd = args[0].as_str();
    let arg = |i: usize| args.get(i).map(String::as_str).ok_or("missing argument");
    if cmd == "tools" {
        return Ok(silk_engine::agent::registry());
    }
    if cmd == "call" {
        let route = arg(1)?;
        let input = arg(2).unwrap_or("-");
        let mut data = vec![];
        if input == "-" {
            std::io::stdin().take(50331649).read_to_end(&mut data)?;
        } else {
            data = std::fs::read(input)?;
        }
        if data.len() > 50331648 {
            return Err("LIMIT".into());
        }
        return Ok(execute(route, &serde_json::from_slice(&data)?).map_err(silk_engine::Error)?);
    }
    let path = Path::new(arg(1)?);
    let mut p = if path.is_dir()
        || path
            .extension()
            .is_some_and(|x| x.eq_ignore_ascii_case("zip"))
    {
        Project::open(path)?
    } else {
        Project::new(Design::open(path)?)
    };
    let mut pos = if matches!(cmd, "pack" | "export") {
        3
    } else {
        2
    };
    while pos < args.len() {
        let file = Path::new(arg(pos + 1)?);
        let bytes = std::fs::read(file)?;
        match arg(pos)? {
            "--rules" => {
                p.metadata["rules"] = load_rules(
                    &bytes,
                    file.extension().and_then(|v| v.to_str()).unwrap_or("json"),
                )?
            }
            "--semantics" => p.metadata["semantics"] = serde_json::from_slice(&bytes)?,
            _ => return Err("invalid option".into()),
        }
        p.metadata.as_object_mut().unwrap().remove("audit");
        pos += 2;
    }
    match cmd {
        "inspect" => Ok(p.design.inspect()?),
        "pack" => {
            p.save(arg(2)?)?;
            Ok(json!({"revision":p.design.revision()}))
        }
        "export" => {
            let out = p.design.export(arg(2)?)?;
            Ok(json!({"mediaType":out.media_type,"losses":out.losses}))
        }
        "audit" | "context" => {
            let mut req = json!({"document":p.design.document()});
            for key in ["rules", "semantics"] {
                if !p.metadata[key].is_null() {
                    req[key] = p.metadata[key].clone()
                }
            }
            Ok(execute(
                if cmd == "audit" {
                    "audit/run"
                } else {
                    "agent/context"
                },
                &req,
            )
            .map_err(silk_engine::Error)?)
        }
        _ => Err("invalid command".into()),
    }
}
fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.is_empty() || matches!(args[0].as_str(), "--help" | "-h") {
        println!("silu tools | call ROUTE [JSON|-] | inspect FILE | audit|context FILE [--rules FILE] [--semantics FILE] | export|pack FILE OUTPUT");
        return;
    }
    if args[0] == "self-test" {
        legacy();
        return;
    }
    if args.len() == 1 && Path::new(&args[0]).is_file() {
        legacy();
        return;
    }
    match command(&args) {
        Ok(v) => {
            println!("{v}");
            if args[0] == "audit" && v["decision"] != "approved" {
                std::process::exit(2)
            }
        }
        Err(e) => {
            if let Some(fault) = e.downcast_ref::<silk_engine::Error>() {
                eprintln!("{fault}")
            } else {
                eprintln!("{}", json!({"code":"IO","message":e.to_string()}))
            };
            std::process::exit(1)
        }
    }
}
