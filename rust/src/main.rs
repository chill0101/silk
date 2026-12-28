use design_contract::{validate, SCHEMA};
use serde_json::Value;
fn main() {
    if let Some(path) = std::env::args().nth(1) {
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
