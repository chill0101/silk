use design_contract::execute;
use serde_json::{json, Value};

fn fixture() -> Value {
    serde_json::from_str(include_str!("../../fixtures/workflow.json")).unwrap()
}

#[test]
fn create_correct_and_export() {
    let payload: Value =
        serde_json::from_str(include_str!("../../fixtures/stage1/create.json")).unwrap();
    let original = execute("documents", &payload["document"]).unwrap();
    let created = execute("operations", &payload).unwrap();
    assert_eq!(original["artboards"][0]["children"], json!([]));
    let correction: Value =
        serde_json::from_str(include_str!("../../fixtures/stage1/correct.json")).unwrap();
    assert_eq!(created["document"], correction["document"]);
    let changed = execute("operations", &correction).unwrap();
    let expected: Value =
        serde_json::from_str(include_str!("../../fixtures/stage1/document.json")).unwrap();
    assert_eq!(changed["document"], expected);
    let output = execute(
        "export",
        &json!({"document":expected,"format":"svg","artboard":"square","strict":true}),
    )
    .unwrap();
    assert_eq!(
        output["data"],
        include_str!("../../fixtures/stage1/campaign.svg")
    );
}

#[test]
fn atomicity() {
    let mut input = fixture()["Batch"].clone();
    input["operations"]
        .as_array_mut()
        .unwrap()
        .push(json!({"type":"remove","target":"absent"}));
    let before = input.clone();
    let error = execute("operations", &input).unwrap_err();
    assert_eq!(error["pointer"], "/operations/1");
    assert_eq!(input, before);
}
#[test]
fn margin() {
    let w = fixture();
    let mut query = w["Validation"].clone();
    let before = execute("validate", &query).unwrap();
    assert_eq!(before["findings"][0]["observed"], 24.);
    query["document"] = execute("operations", &w["Batch"]).unwrap()["document"].take();
    let after = execute("validate", &query).unwrap();
    assert_eq!(after["findings"][0]["status"], "pass");
    assert_eq!(after["findings"][0]["observed"], 48.);
}
