// client/core/src/urls.rs
//! Base URL validation, panel URLs and the navigation (origin) lock.

pub use url::Url;
use url::Host;

/// The panel share_target reads `text`; the server caps it as well.
pub const MAX_SELECTION_CHARS: usize = 8000;

/// Parses the configured KLIKA URL. https only; plain http is allowed for loopback (local dev).
pub fn parse_base(raw: &str) -> Result<Url, String> {
    let mut url = Url::parse(raw.trim()).map_err(|e| format!("invalid KLIKA url: {e}"))?;
    let loopback = match url.host() {
        Some(Host::Domain(d)) => d == "localhost",
        Some(Host::Ipv4(ip)) => ip.is_loopback(),
        Some(Host::Ipv6(ip)) => ip.is_loopback(),
        None => return Err("KLIKA url has no host".into()),
    };
    match url.scheme() {
        "https" => {}
        "http" if loopback => {}
        other => return Err(format!("KLIKA url must be https (got {other})")),
    }
    if !url.username().is_empty() || url.password().is_some() {
        return Err("KLIKA url must not contain credentials".into());
    }
    url.set_path("/");
    url.set_query(None);
    url.set_fragment(None);
    Ok(url)
}

/// Trims the selection, caps it at `MAX_SELECTION_CHARS` characters; blank means no selection.
pub fn cap_selection(text: &str) -> Option<String> {
    let trimmed = text.trim();
    if trimmed.is_empty() {
        return None;
    }
    Some(trimmed.chars().take(MAX_SELECTION_CHARS).collect())
}

/// `<base>/?text=<encoded selection>`, or plain `<base>/` without a selection.
pub fn panel_url(base: &Url, selection: Option<&str>) -> Url {
    let mut url = base.clone();
    if let Some(text) = selection.and_then(cap_selection) {
        url.query_pairs_mut().append_pair("text", &text);
    }
    url
}

/// `<base>/login?t=<token>`: the server answers 303 and sets the HttpOnly cookie.
pub fn login_url(base: &Url, token: &str) -> Url {
    let mut url = base.clone();
    url.set_path("/login");
    url.query_pairs_mut().append_pair("t", token);
    url
}

/// True when `target` has the same scheme, host and port as the KLIKA base.
pub fn is_allowed_origin(base: &Url, target: &Url) -> bool {
    target.scheme() == base.scheme()
        && target.host() == base.host()
        && target.port_or_known_default() == base.port_or_known_default()
}

/// True for the bundled local page (token entry): Tauri serves it as `tauri://localhost`
/// or `http(s)://tauri.localhost` on Windows.
pub fn is_local_page(target: &Url) -> bool {
    match target.scheme() {
        "tauri" => target.host_str() == Some("localhost"),
        "http" | "https" => target.host_str() == Some("tauri.localhost"),
        _ => false,
    }
}

/// Query string of the local token page. `msg` is a hint key for token.js; `url` is present (maybe
/// empty) when the page must ask for the server URL, and then holds the current one for prefilling.
pub fn token_page_query(msg: Option<&str>, url: Option<&str>) -> String {
    let mut scratch = Url::parse("http://scratch.invalid/").expect("static url");
    {
        let mut pairs = scratch.query_pairs_mut();
        if let Some(m) = msg {
            pairs.append_pair("msg", m);
        }
        if let Some(u) = url {
            pairs.append_pair("url", u);
        }
    }
    scratch.query().unwrap_or("").to_string()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn base() -> Url {
        parse_base("https://klika.example.org").unwrap()
    }

    #[test]
    fn base_accepts_https_and_normalizes() {
        let u = parse_base(" https://klika.example.org/x?a=1#f ").unwrap();
        assert_eq!(u.as_str(), "https://klika.example.org/");
    }

    #[test]
    fn base_rejects_plain_http_credentials_and_junk() {
        assert!(parse_base("http://klika.example.org").is_err());
        assert!(parse_base("https://user:pw@klika.example.org").is_err());
        assert!(parse_base("file:///etc/passwd").is_err());
        assert!(parse_base("not a url").is_err());
        assert!(parse_base("http://127.0.0.1:8690").is_ok());
        assert!(parse_base("http://localhost:8690").is_ok());
    }

    #[test]
    fn selection_is_encoded() {
        let u = panel_url(&base(), Some("a b&c=d/é"));
        assert_eq!(u.query_pairs().next().unwrap().1, "a b&c=d/é");
        assert!(!u.as_str().contains("a b"));
        assert!(!u.as_str().contains("&c="));
    }

    #[test]
    fn no_selection_gives_plain_base() {
        assert_eq!(panel_url(&base(), None).as_str(), "https://klika.example.org/");
        assert_eq!(panel_url(&base(), Some("  \n ")).query(), None);
    }

    #[test]
    fn selection_capped_at_8000_chars_not_bytes() {
        let long = "é".repeat(9000);
        let capped = cap_selection(&long).unwrap();
        assert_eq!(capped.chars().count(), MAX_SELECTION_CHARS);
        let u = panel_url(&base(), Some(&long));
        assert_eq!(u.query_pairs().next().unwrap().1.chars().count(), 8000);
    }

    #[test]
    fn login_url_carries_token_only_there() {
        let u = login_url(&base(), "abc");
        assert_eq!(u.as_str(), "https://klika.example.org/login?t=abc");
        assert!(!panel_url(&base(), Some("x")).as_str().contains("login"));
    }

    #[test]
    fn token_page_query_encodes_hint_and_url() {
        assert_eq!(token_page_query(None, None), "");
        assert_eq!(token_page_query(Some("login"), None), "msg=login");
        assert_eq!(token_page_query(None, Some("")), "url=");
        assert_eq!(
            token_page_query(Some("login"), Some("https://k.example/")),
            "msg=login&url=https%3A%2F%2Fk.example%2F"
        );
    }

    #[test]
    fn origin_check() {
        let b = base();
        assert!(is_allowed_origin(&b, &Url::parse("https://klika.example.org/v1/me?x=1").unwrap()));
        assert!(!is_allowed_origin(&b, &Url::parse("http://klika.example.org/").unwrap()));
        assert!(!is_allowed_origin(&b, &Url::parse("https://klika.example.org:8443/").unwrap()));
        assert!(!is_allowed_origin(&b, &Url::parse("https://evil.example/").unwrap()));
        assert!(!is_allowed_origin(&b, &Url::parse("https://klika.example.org.evil.example/").unwrap()));
        assert!(!is_allowed_origin(&b, &Url::parse("https://sub.klika.example.org/").unwrap()));
    }

    #[test]
    fn local_page_check() {
        assert!(is_local_page(&Url::parse("http://tauri.localhost/token.html").unwrap()));
        assert!(is_local_page(&Url::parse("tauri://localhost/token.html").unwrap()));
        assert!(!is_local_page(&Url::parse("http://localhost/token.html").unwrap()));
        assert!(!is_local_page(&Url::parse("https://tauri.localhost.evil.example/").unwrap()));
    }
}
