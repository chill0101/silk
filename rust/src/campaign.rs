//! Immutable campaign identity and a lazy, cancellable page iterator.
use crate::{execute, sdk::Result};
use serde_json::Value as V;
use sha2::{Digest, Sha256};

pub(crate) fn fingerprint(job: &V) -> String {
    fn text(d: &mut Sha256, s: &str) {
        d.update(b"s");
        d.update((s.len() as u64).to_be_bytes());
        d.update(s.as_bytes());
    }
    fn add(d: &mut Sha256, v: &V, root: bool) {
        match v {
            V::Object(map) => {
                d.update(b"{");
                let mut keys: Vec<_> = map.keys().collect();
                keys.sort();
                for k in keys {
                    if root && matches!(k.as_str(), "offset" | "limit" | "resume") {
                        continue;
                    }
                    text(d, k);
                    add(d, &map[k], false);
                }
                d.update(b"}");
            }
            V::Array(values) => {
                d.update(b"[");
                for value in values {
                    add(d, value, false);
                }
                d.update(b"]");
            }
            V::String(s) => text(d, s),
            V::Null => d.update(b"n"),
            V::Bool(value) => d.update(if *value { b"t" } else { b"f" }),
            V::Number(n) => {
                d.update(b"d");
                let x = n.as_f64().unwrap();
                d.update((if x == 0. { 0. } else { x }).to_be_bytes());
            }
        }
    }
    let mut d = Sha256::new();
    d.update(b"campaign/1");
    add(&mut d, job, true);
    format!("{:x}", d.finalize())
}

pub struct CampaignPages {
    job: V,
    done: bool,
}
impl CampaignPages {
    pub fn new(job: V) -> Self {
        Self { job, done: false }
    }
    pub fn cancel(&mut self) {
        self.done = true;
    }
}
impl Iterator for CampaignPages {
    type Item = Result<V>;
    fn next(&mut self) -> Option<Self::Item> {
        if self.done {
            return None;
        }
        self.done = true;
        Some(
            execute("campaign/run", &self.job)
                .map(|page| {
                    if !page["next"].is_null() {
                        self.job["offset"] = page["next"].clone();
                        self.job["resume"] = page["fingerprint"].clone();
                        self.done = false;
                    }
                    page
                })
                .map_err(Into::into),
        )
    }
}
