use silk_engine::Project;
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args().skip(1);
    let project = Project::open(args.next().unwrap())?;
    println!("{}", serde_json::to_string(&project.changed)?);
    project.save(args.next().unwrap())?;
    Ok(())
}
