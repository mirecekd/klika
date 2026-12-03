// client/ui/token.js
const msg = document.getElementById("msg");
const notes = {
  login: "Login failed. Check the token and the server, then enter it again.",
};
const query = new URLSearchParams(location.search);
const hint = query.get("msg");
if (hint && notes[hint]) msg.textContent = notes[hint];

// The `url` parameter is present only while the server URL is unknown (or a login failed):
// then the page asks for the URL too, prefilled with the current one.
const askUrl = query.has("url");
const urlInput = document.getElementById("url");
if (askUrl) {
  document.getElementById("url-row").hidden = false;
  urlInput.value = query.get("url");
  urlInput.required = true;
}

document.getElementById("form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const input = document.getElementById("token");
  try {
    await window.__TAURI__.core.invoke("set_token", {
      token: input.value,
      url: askUrl ? urlInput.value : null,
    });
    input.value = "";
    msg.textContent = "";
  } catch (err) {
    msg.textContent = String(err);
  }
});
