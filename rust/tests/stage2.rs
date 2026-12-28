use design_contract::execute;
use serde_json::{json, Value};

fn import(data: &str, strict: bool) -> Result<Value, Value> {
    execute(
        "import",
        &json!({"format":"svg","data":data,"strict":strict}),
    )
}
#[test]
fn costa_round_trip() {
    let raw = include_str!("../../examples/costa.svg");
    let loaded = import(raw, true).unwrap();
    assert_eq!(loaded["layers"], json!(["art", "type"]));
    let doc = &loaded["document"];
    let req =
        json!({"format":"svg","document":doc,"artboard":doc["artboards"][0]["id"],"strict":true});
    assert_eq!(execute("export", &req).unwrap()["data"], raw);
}
#[test]
fn isolated_layer_keeps_reference_and_position() {
    let loaded = import(include_str!("../../fixtures/inkscape.svg"), true).unwrap();
    let doc = &loaded["document"];
    let req = json!({"format":"svg","document":doc,"artboard":doc["artboards"][0]["id"],"layer":"lettering","strict":true});
    let out = execute("export", &req).unwrap();
    let svg = out["data"].as_str().unwrap();
    assert!(svg.contains("matrix(2 0 0 2 -20 -40)"));
    assert!(svg.contains("id=\"mark\""));
    assert!(!svg.contains("id=\"bg\""));
}
#[test]
fn strict_loss_is_actionable() {
    let raw = r#"<svg><image id="photo" href="unknown.png"/></svg>"#;
    assert_eq!(
        import(raw, true).unwrap_err()["message"],
        "image#photo / image"
    );
    assert_eq!(
        import(raw, false).unwrap()["document"]["losses"][0]["detail"],
        "image#photo"
    );
}
#[test]
fn invalid_input_is_rejected() {
    for raw in [
        "<!DOCTYPE svg><svg/>",
        "<svg><script/></svg>",
        "<svg><path d='M0'/></svg>",
    ] {
        assert_eq!(import(raw, false).unwrap_err()["code"], "SHAPE");
    }
}
