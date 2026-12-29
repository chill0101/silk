use serde_json::{json, Value};
use silk_engine::{execute, CampaignPages, Design, Format};

#[test]
fn cancel_and_resume() {
    let mut template: Value =
        serde_json::from_str(include_str!("../../examples/layout/template.json")).unwrap();
    template["document"] =
        Design::from_bytes(include_bytes!("../../examples/layout/art.svg"), Format::Svg)
            .unwrap()
            .document()
            .clone();
    let mut job = json!({"templates":[template],"rows":[{"id":"a","values":[]},{"id":"b","values":[]}],"limit":1,"seed":0});
    let mut pages = CampaignPages::new(job.clone());
    let first = pages.next().unwrap().unwrap();
    assert_eq!(first["results"][0]["layout"]["selected"]["index"], 1);
    assert_eq!(first["completed"], 1);
    pages.cancel();
    assert!(pages.next().is_none());
    job["offset"] = first["next"].clone();
    job["resume"] = first["fingerprint"].clone();
    let second = execute("campaign/run", &job).unwrap();
    assert_eq!(second["completed"], 2);
    assert!(second["next"].is_null());
    job["seed"] = 1.into();
    assert_eq!(
        execute("campaign/run", &job).unwrap_err()["code"],
        "REVISION"
    );
}
