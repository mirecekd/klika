// client/core/src/token_check.rs
//! Sanity check of a pasted device token before it goes to the credential store.

/// The server refuses tokens shorter than 32 characters.
pub const MIN_LEN: usize = 32;
pub const MAX_LEN: usize = 512;

/// Returns the trimmed token, or a message that never contains the token itself.
pub fn validate(raw: &str) -> Result<String, String> {
    let token = raw.trim();
    if token.len() < MIN_LEN {
        return Err(format!("Token is too short (minimum {MIN_LEN} characters)."));
    }
    if token.len() > MAX_LEN {
        return Err("Token is too long.".into());
    }
    if token.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return Err("Token must not contain whitespace.".into());
    }
    Ok(token.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_and_trims_a_normal_token() {
        let t = "a".repeat(43);
        assert_eq!(validate(&format!("  {t}\r\n")).unwrap(), t);
    }

    #[test]
    fn rejects_short_long_and_inner_whitespace() {
        assert!(validate("short").is_err());
        assert!(validate(&"a".repeat(MAX_LEN + 1)).is_err());
        assert!(validate(&format!("{} {}", "a".repeat(20), "b".repeat(20))).is_err());
    }

    #[test]
    fn error_text_does_not_leak_the_token() {
        let secret = "s3cr3t with space and enough length to pass 32";
        assert!(!validate(secret).unwrap_err().contains("s3cr3t"));
    }
}
