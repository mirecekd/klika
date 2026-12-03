// client/core/src/config.rs
//! Which KLIKA base URL to use. Order: env KLIKA_URL, config.json `{"url": "..."}`, the URL compiled in
//! from KLIKA_DEFAULT_URL at build time. When none is set the base is unknown and the client asks for it.

use crate::urls::parse_base;
use url::Url;

/// Compile-time default (`KLIKA_DEFAULT_URL` while building). Empty or unset means none.
pub const COMPILED_DEFAULT_URL: Option<&str> = option_env!("KLIKA_DEFAULT_URL");

fn non_blank(v: Option<&str>) -> Option<&str> {
    v.map(str::trim).filter(|v| !v.is_empty())
}

/// `Ok(None)` when no source names a URL yet; `Err` when a source holds an invalid one (fail closed).
pub fn resolve_base(
    env_url: Option<&str>,
    file_json: Option<&str>,
    compiled_default: Option<&str>,
) -> Result<Option<Url>, String> {
    if let Some(v) = non_blank(env_url) {
        return parse_base(v).map(Some);
    }
    if let Some(raw) = file_json {
        let doc: serde_json::Value =
            serde_json::from_str(raw).map_err(|e| format!("config.json is not valid JSON: {e}"))?;
        if let Some(v) = non_blank(doc.get("url").and_then(|v| v.as_str())) {
            return parse_base(v).map(Some);
        }
    }
    non_blank(compiled_default).map(parse_base).transpose()
}

/// Server URL typed into the token page: https only (no plain http, not even for localhost).
pub fn parse_user_url(raw: &str) -> Result<Url, String> {
    let url = parse_base(raw)?;
    if url.scheme() != "https" {
        return Err("The server URL must start with https://".into());
    }
    Ok(url)
}

/// New config.json text with `url` set and every other key of the existing file kept.
pub fn config_json_with_url(existing: Option<&str>, url: &Url) -> Result<String, String> {
    let mut doc = match existing.map(str::trim).filter(|t| !t.is_empty()) {
        None => serde_json::Value::Object(Default::default()),
        Some(raw) => serde_json::from_str(raw).map_err(|e| format!("config.json is not valid JSON: {e}"))?,
    };
    let obj = doc.as_object_mut().ok_or("config.json must hold a JSON object")?;
    obj.insert("url".into(), serde_json::Value::String(url.as_str().to_string()));
    serde_json::to_string_pretty(&doc).map_err(|e| e.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    const COMPILED: Option<&str> = Some("https://compiled.example");

    fn host(u: Result<Option<Url>, String>) -> Option<String> {
        u.unwrap().and_then(|u| u.host_str().map(str::to_string))
    }

    #[test]
    fn env_wins_over_file_and_compiled() {
        let r = resolve_base(Some("https://a.example"), Some(r#"{"url":"https://b.example"}"#), COMPILED);
        assert_eq!(host(r).as_deref(), Some("a.example"));
    }

    #[test]
    fn file_used_when_env_blank() {
        let r = resolve_base(Some("  "), Some(r#"{"url":"https://b.example"}"#), COMPILED);
        assert_eq!(host(r).as_deref(), Some("b.example"));
    }

    #[test]
    fn compiled_default_used_last() {
        assert_eq!(host(resolve_base(None, None, COMPILED)).as_deref(), Some("compiled.example"));
        assert_eq!(host(resolve_base(None, Some("{}"), COMPILED)).as_deref(), Some("compiled.example"));
    }

    #[test]
    fn unknown_when_nothing_set() {
        assert_eq!(resolve_base(None, None, None).unwrap(), None);
        assert_eq!(resolve_base(None, Some("{}"), Some("")).unwrap(), None);
        assert_eq!(resolve_base(None, Some(r#"{"url":" "}"#), Some("  ")).unwrap(), None);
    }

    #[test]
    fn bad_values_fail_closed() {
        assert!(resolve_base(Some("http://evil.example"), None, None).is_err());
        assert!(resolve_base(None, Some("{oops"), None).is_err());
        assert!(resolve_base(None, None, Some("http://evil.example")).is_err());
    }

    #[test]
    fn user_url_is_https_only() {
        assert_eq!(parse_user_url(" https://k.example/x?a=1 ").unwrap().as_str(), "https://k.example/");
        assert!(parse_user_url("http://k.example").is_err());
        assert!(parse_user_url("http://localhost:8690").is_err());
        assert!(parse_user_url("https://user:pw@k.example").is_err());
        assert!(parse_user_url("k.example").is_err());
        assert!(parse_user_url("").is_err());
    }

    #[test]
    fn config_json_keeps_other_keys() {
        let url = parse_user_url("https://k.example").unwrap();
        let out = config_json_with_url(Some(r#"{"url":"https://old.example","x":1}"#), &url).unwrap();
        let doc: serde_json::Value = serde_json::from_str(&out).unwrap();
        assert_eq!(doc["url"], "https://k.example/");
        assert_eq!(doc["x"], 1);
        let fresh: serde_json::Value = serde_json::from_str(&config_json_with_url(None, &url).unwrap()).unwrap();
        assert_eq!(fresh["url"], "https://k.example/");
    }

    #[test]
    fn config_json_rejects_non_object() {
        let url = parse_user_url("https://k.example").unwrap();
        assert!(config_json_with_url(Some("[1]"), &url).is_err());
        assert!(config_json_with_url(Some("{oops"), &url).is_err());
    }
}
