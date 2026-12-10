/*
 * SpeakCircle front end: one page, plain JavaScript, no framework.
 *
 * The part after "#" in the address decides what is shown:
 *   #/home   #/solo   #/group   #/host   #/join   #/room/ABC123
 * Every page is a render...() function that fills <main id="view">.
 * Every server call goes through api(), which adds the sign-in token.
 */

const state = {
  token: localStorage.getItem("sc_token"),
  user: null,
  googleClientId: null,
  formats: [],         // practice formats from the server (open, debate, interview, pitch, story)
  categories: [],
  timers: [],          // intervals that belong to the current page; cleared when the page changes
};

const $ = (selector, root = document) => root.querySelector(selector);
const view = () => $("#view");

// Room titles and names come from other people: always escape them before putting them in HTML
function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}

// ---------------------------------------------------------------
// Talking to the server
// ---------------------------------------------------------------

async function api(path, { method = "GET", body } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;

  const response = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  let data = {};
  try { data = await response.json(); } catch { /* empty body */ }

  if (response.status === 401 && state.token) {
    forgetSignIn();
    throw new Error("Your session has ended. Please sign in again.");
  }
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.");
  }
  return data;
}

let toastTimer;
function toast(message, kind = "info") {
  const box = $("#toast");
  box.textContent = message;
  box.className = `toast ${kind}`;
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.hidden = true; }, 3500);
}

// Runs an async action, shows its error as a toast, and disables the button while it runs
async function busy(button, label, action) {
  const original = button?.textContent;
  if (button) { button.disabled = true; button.textContent = label; }
  try {
    return await action();
  } catch (error) {
    toast(error.message, "error");
  } finally {
    if (button && button.isConnected) {
      button.disabled = false;
      if (button.textContent === label) button.textContent = original;  // unless the action set a new label
    }
  }
}

function every(ms, fn) {
  state.timers.push(setInterval(fn, ms));
}

// ---------------------------------------------------------------
// Signing in and out
// ---------------------------------------------------------------

function rememberSignIn(data) {
  state.token = data.token;
  state.user = data.user;
  localStorage.setItem("sc_token", data.token);
  renderAccount();
  route();
}

function forgetSignIn() {
  state.token = null;
  state.user = null;
  localStorage.removeItem("sc_token");
  renderAccount();
  route();
}

async function signOut() {
  try { await api("/api/auth/logout", { method: "POST" }); } catch { /* signing out anyway */ }
  forgetSignIn();
}

function renderAccount() {
  const box = $("#account");
  if (!state.user) { box.innerHTML = ""; return; }
  box.innerHTML = `<span class="name">${esc(state.user.name)}</span>
    <button class="btn small ghost" id="sign-out">Sign out</button>`;
  $("#sign-out").onclick = signOut;
}

function renderAuth() {
  view().innerHTML = `
    <section class="auth">
      <div>
        <svg class="hero-art" viewBox="0 0 120 120" aria-hidden="true">
          <circle class="ring" cx="60" cy="60" r="44" />
          <circle class="wave" cx="60" cy="60" r="13" />
          <circle class="wave late" cx="60" cy="60" r="13" />
          <circle class="person" cx="60" cy="16" r="8" />
          <circle class="person" cx="101.85" cy="46.4" r="8" />
          <circle class="person listening" cx="85.86" cy="95.6" r="8" />
          <circle class="person" cx="34.14" cy="95.6" r="8" />
          <circle class="person listening" cx="18.15" cy="46.4" r="8" />
          <circle class="voice" cx="60" cy="60" r="13" />
        </svg>
        <h1>Speak up, in good company.</h1>
        <p class="lead">SpeakCircle is a practice room for the moments that make you nervous: meetings, interviews, class presentations, pitches.</p>
        <ul class="points">
          <li>Join small group calls with a clear format: debate, mock interview, pitch or storytelling.</li>
          <li>Get a private role card, so you always know what to say next.</li>
          <li>Warm up alone first, with a topic and a timer.</li>
        </ul>
      </div>
      <div class="card auth-card">
        <div class="tabs" role="tablist">
          <button class="active" data-tab="login" role="tab">Sign in</button>
          <button data-tab="signup" role="tab">Create account</button>
        </div>
        <form id="auth-form">
          <label class="field" id="name-field" hidden>Your name
            <input name="name" autocomplete="name" maxlength="80">
          </label>
          <label class="field">Email
            <input name="email" type="email" autocomplete="email" required>
          </label>
          <label class="field">Password
            <input name="password" type="password" autocomplete="current-password" required minlength="8">
            <span class="hint" id="password-hint" hidden>At least 8 characters.</span>
          </label>
          <button class="btn primary wide" type="submit">Sign in</button>
        </form>
        <div id="google-area" hidden>
          <div class="divider">or</div>
          <div id="google-btn"></div>
        </div>
      </div>
    </section>`;

  let mode = "login";
  const form = $("#auth-form");

  view().querySelectorAll(".tabs button").forEach((tab) => {
    tab.onclick = () => {
      mode = tab.dataset.tab;
      view().querySelectorAll(".tabs button").forEach((t) => t.classList.toggle("active", t === tab));
      const signup = mode === "signup";
      $("#name-field").hidden = !signup;
      $("#password-hint").hidden = !signup;
      form.elements.name.required = signup;
      form.elements.password.autocomplete = signup ? "new-password" : "current-password";
      form.querySelector("button[type=submit]").textContent = signup ? "Create account" : "Sign in";
    };
  });

  form.onsubmit = (event) => {
    event.preventDefault();
    const body = { email: form.elements.email.value, password: form.elements.password.value };
    if (mode === "signup") body.name = form.elements.name.value;
    busy(form.querySelector("button[type=submit]"), "One moment...", async () => {
      rememberSignIn(await api(`/api/auth/${mode}`, { method: "POST", body }));
    });
  };

  if (state.googleClientId) showGoogleButton();
}

function showGoogleButton() {
  const draw = () => {
    if (!$("#google-btn")) return;
    google.accounts.id.initialize({
      client_id: state.googleClientId,
      callback: async ({ credential }) => {
        try {
          rememberSignIn(await api("/api/auth/google", { method: "POST", body: { credential } }));
        } catch (error) {
          toast(error.message, "error");
        }
      },
    });
    google.accounts.id.renderButton($("#google-btn"), { theme: "outline", size: "large", text: "continue_with", width: 320 });
    $("#google-area").hidden = false;
  };

  if (window.google?.accounts) return draw();
  const script = document.createElement("script");
  script.src = "https://accounts.google.com/gsi/client";
  script.async = true;
  script.onload = draw;
  document.head.appendChild(script);
}

// ---------------------------------------------------------------
// Small pieces used by several pages
// ---------------------------------------------------------------

const ICONS = {
  person: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.6-7 8-7s8 3 8 7"/></svg>`,
  group: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6"/><circle cx="17" cy="9" r="2.8"/><path d="M16 14.2c3.2-.4 5.5 1.9 5.5 5.3"/></svg>`,
  plus: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/></svg>`,
  enter: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4"/><path d="M10 16l4-4-4-4M14 12H4"/></svg>`,
};

function choice(href, icon, title, text, warm = false) {
  return `<a class="choice" href="${href}">
    <span class="choice-icon ${warm ? "warm" : ""}">${ICONS[icon]}</span>
    <h2>${title}</h2><p>${text}</p></a>`;
}

function segmented(name, options, selected) {
  return `<div class="segmented" role="radiogroup" data-name="${name}">
    ${options.map(([value, label]) => `
      <button type="button" role="radio" data-value="${value}" aria-checked="${String(value) === String(selected)}">${label}</button>`).join("")}
  </div>`;
}

// Makes every segmented control inside `root` clickable; onChange(name, value)
function wireSegmented(root, onChange) {
  root.querySelectorAll(".segmented").forEach((group) => {
    group.addEventListener("click", (event) => {
      const button = event.target.closest("button");
      if (!button) return;
      group.querySelectorAll("button").forEach((b) => b.setAttribute("aria-checked", String(b === button)));
      onChange(group.dataset.name, button.dataset.value);
    });
  });
}

function categorySelect(id) {
  return `<select class="select" id="${id}" aria-label="Topic category">
    <option value="">Any category</option>
    ${state.categories.map((c) => `<option>${esc(c)}</option>`).join("")}
  </select>`;
}

const formatByKey = (key) => state.formats.find((f) => f.key === key) || state.formats[0];

function listHTML(label, items = []) {
  if (!items.length) return "";
  return `<p class="list-label">${esc(label)}</p>
    <ul>${items.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>`;
}

// A suggestion as the host sees it before creating the call (they see everything, roles come later)
function suggestionHTML(s) {
  const fmt = formatByKey(s.format);
  let details;
  if (s.format === "debate") {
    details = `<div class="sides"><div>${listHTML("For", s.plan.for)}</div><div>${listHTML("Against", s.plan.against)}</div></div>`;
  } else if (s.format === "interview") {
    details = listHTML("Panel questions", s.talking_points) + listHTML("Tips for the candidate", s.plan.tips);
  } else if (s.format === "pitch") {
    details = listHTML("Tips for speakers", s.plan.tips) + listHTML(fmt.points_label, s.talking_points);
  } else {
    details = listHTML(fmt.points_label, s.talking_points);
  }
  return `<p class="list-label">${esc(fmt.topic_label)}</p><strong>${esc(s.topic)}</strong>${details}`;
}

const AVATAR_COLOURS = ["#3b2a91", "#a85a0c", "#0f6e66", "#a8366f", "#2f5f9a", "#5c4a8a"];  // all readable with white initials
function avatar(member) {
  const initials = member.name.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  return `<span class="avatar" style="background:${AVATAR_COLOURS[member.id % AVATAR_COLOURS.length]}">${esc(initials)}</span>`;
}

async function copy(text, button) {
  try {
    await navigator.clipboard.writeText(text);
    const original = button.textContent;
    button.textContent = "Copied";
    setTimeout(() => { button.textContent = original; }, 1500);
  } catch {
    toast(`Copy this: ${text}`);
  }
}

// ---------------------------------------------------------------
// Pages
// ---------------------------------------------------------------

async function renderHome() {
  const firstName = state.user.name.split(" ")[0];
  view().innerHTML = `
    <p class="eyebrow">Welcome</p>
    <h1>Hi ${esc(firstName)}, how do you want to practice today?</h1>
    <div id="current-call"></div>
    <div class="choice-grid">
      ${choice("#/solo", "person", "Warm up alone", "Get a topic, start the timer and speak out loud until it runs out.")}
      ${choice("#/group", "group", "Practice with others", "Debate, interview, pitch or tell stories in a small group call with real people.", true)}
    </div>`;

  try {
    const { code } = await api("/api/rooms/current");
    if (code && $("#current-call")) {
      const room = await api(`/api/rooms/${code}`);
      $("#current-call").innerHTML = `<div class="banner">
        <p>You are in <strong>${esc(room.title)}</strong> (${room.status === "live" ? "live now" : "waiting to start"}).</p>
        <a class="btn primary small" href="#/room/${room.code}">Go back to the call</a></div>`;
    }
  } catch { /* the banner is optional */ }
}

function renderGroup() {
  view().innerHTML = `
    <a class="back" href="#/home">Home</a>
    <h1>Practice with others</h1>
    <p class="lead">Meet other members, share your opinions and practice communicating with real people.</p>
    <div class="choice-grid">
      ${choice("#/host", "plus", "Host a call", "Pick a format, the group size and who can join. Invite people with a code.")}
      ${choice("#/join", "enter", "Join a call", "Enter a code from a friend, or pick an open public call.", true)}
    </div>`;
}

function renderHost() {
  const form = { format: "open", visibility: "public", size: 4, mode: "ai", suggestion: null };

  view().innerHTML = `
    <a class="back" href="#/group">Back</a>
    <h1>Host a call</h1>
    <p class="lead">Pick a practice format, then set up the call. You get a code to share when it is created.</p>
    <form class="card form-card" id="host-form">
      <div class="form-section">
        <span class="label">Practice format</span>
        <div class="format-grid" role="radiogroup" aria-label="Practice format">
          ${state.formats.map((f) => `
            <button type="button" class="format-option" role="radio" data-format="${f.key}" aria-checked="${f.key === form.format}">
              <strong>${esc(f.name)}</strong><span>${esc(f.summary)}</span>
            </button>`).join("")}
        </div>
      </div>
      <div class="form-section">
        <label class="field">Call title
          <input name="title" maxlength="80" placeholder="e.g. Friday debate club" required>
        </label>
      </div>
      <div class="form-section">
        <span class="label">Who can join?</span>
        ${segmented("visibility", [["public", "Public"], ["private", "Private"]], form.visibility)}
        <span class="hint" id="visibility-hint"></span>
      </div>
      <div class="form-section">
        <span class="label">How many people, including you?</span>
        ${segmented("size", [2, 3, 4, 5, 6].map((n) => [n, n]), form.size)}
      </div>
      <div class="form-section">
        <span class="label" id="topic-heading"></span>
        ${segmented("mode", [["ai", "Suggest one for us"], ["host", "I will write my own"]], form.mode)}
        <div id="ai-topic">
          <div class="suggest-row">
            ${categorySelect("category")}
            <button type="button" class="btn" id="suggest">Suggest</button>
          </div>
          <div id="preview"></div>
          <span class="hint">Nothing picked? We will choose one when you create the call.</span>
        </div>
        <label class="field" id="host-topic" hidden><span id="host-topic-label"></span>
          <textarea name="topic" maxlength="300"></textarea>
        </label>
      </div>
      <div class="form-section">
        <button class="btn primary" type="submit">Create call</button>
      </div>
    </form>`;

  const formEl = $("#host-form");

  const showVisibilityHint = () => {
    $("#visibility-hint").textContent = form.visibility === "public"
      ? "Anyone on SpeakCircle can find this call and join."
      : "Only people you give the call code to can join.";
  };

  // Labels follow the format: a debate has a "motion", an interview a "role being interviewed for"...
  const showFormat = () => {
    const fmt = formatByKey(form.format);
    $("#topic-heading").textContent = `${fmt.topic_label}: what will the group work with?`;
    $("#host-topic-label").textContent = fmt.topic_label;
    formEl.elements.topic.placeholder = fmt.topic_placeholder;
    form.suggestion = null;
    $("#preview").innerHTML = "";
    $("#suggest").textContent = `Suggest a ${fmt.topic_noun}`;
  };

  showVisibilityHint();
  showFormat();

  formEl.querySelectorAll(".format-option").forEach((option) => {
    option.onclick = () => {
      formEl.querySelectorAll(".format-option").forEach((o) => o.setAttribute("aria-checked", String(o === option)));
      form.format = option.dataset.format;
      showFormat();
    };
  });

  wireSegmented(formEl, (name, value) => {
    form[name] = name === "size" ? Number(value) : value;
    if (name === "visibility") showVisibilityHint();
    if (name === "mode") {
      $("#ai-topic").hidden = value !== "ai";
      $("#host-topic").hidden = value !== "host";
    }
  });

  $("#suggest").onclick = (event) => busy(event.currentTarget, "Thinking...", async () => {
    form.suggestion = await api("/api/topics/suggest", {
      method: "POST",
      body: { format: form.format, category: $("#category").value || null, avoid: form.suggestion?.topic || "" },
    });
    $("#preview").innerHTML = `<div class="topic-preview">${suggestionHTML(form.suggestion)}</div>`;
    $("#suggest").textContent = "Suggest another";
  });

  formEl.onsubmit = (event) => {
    event.preventDefault();
    const picked = form.mode === "ai" ? form.suggestion : null;
    const body = {
      title: formEl.elements.title.value,
      format: form.format,
      visibility: form.visibility,
      max_people: form.size,
      topic_mode: form.mode,
      topic: picked ? picked.topic : (form.mode === "host" ? formEl.elements.topic.value : ""),
      talking_points: picked ? picked.talking_points : [],
      plan: picked ? picked.plan : {},
      category: $("#category").value || null,
    };
    busy(formEl.querySelector("button[type=submit]"), "Creating...", async () => {
      const room = await api("/api/rooms", { method: "POST", body });
      location.hash = `#/room/${room.code}`;
    });
  };
}

function renderJoin() {
  view().innerHTML = `
    <a class="back" href="#/group">Back</a>
    <h1>Join a call</h1>
    <p class="lead">Got a code from a friend? Enter it below. Or jump into an open public call.</p>
    <form class="card join-code" id="join-form">
      <label class="field">Call code
        <input name="code" class="code-input" maxlength="6" placeholder="ABC234" autocomplete="off" required>
      </label>
      <button class="btn primary" type="submit">Join call</button>
    </form>
    <div class="section-head">
      <h2>Open public calls</h2>
      <button class="btn small ghost" id="refresh">Refresh</button>
    </div>
    <div id="public-list" class="room-list"><p class="loading">Loading calls...</p></div>`;

  const form = $("#join-form");
  form.onsubmit = (event) => {
    event.preventDefault();
    joinAndOpen(form.elements.code.value.trim().toUpperCase(), form.querySelector("button"));
  };

  const load = async () => {
    try {
      const { rooms } = await api("/api/rooms/public");
      const list = $("#public-list");
      if (!list) return;
      list.innerHTML = rooms.length ? rooms.map((room) => `
        <div class="card room-item">
          <div class="row between">
            <p class="eyebrow">${esc(room.format.name)}</p>
            <span class="pill ${room.status}">${room.status === "live" ? "Live" : "Waiting"}</span>
          </div>
          <h3>${esc(room.title)}</h3>
          <p class="topic">${esc(room.topic)}</p>
          <div class="meta">
            <span>Host: ${esc(room.host.name)} &middot; ${room.member_count} of ${room.max_people}</span>
            <button class="btn small primary" data-code="${room.code}" ${room.is_full ? "disabled" : ""}>${room.is_full ? "Full" : "Join"}</button>
          </div>
        </div>`).join("")
        : `<div class="empty">No public calls right now. Why not <a href="#/host">host one</a>?</div>`;
      list.querySelectorAll("button[data-code]").forEach((b) => { b.onclick = () => joinAndOpen(b.dataset.code, b); });
    } catch (error) {
      toast(error.message, "error");
    }
  };

  $("#refresh").onclick = load;
  load();
  every(10_000, load);
}

function joinAndOpen(code, button) {
  return busy(button, "Joining...", async () => {
    await api(`/api/rooms/${encodeURIComponent(code)}/join`, { method: "POST" });
    location.hash = `#/room/${code}`;
  });
}

function renderRoom(code) {
  view().innerHTML = `<p class="loading">Opening the call...</p>`;
  let lastSeen = "";

  const load = async () => {
    let room;
    try {
      room = await api(`/api/rooms/${encodeURIComponent(code)}`);
    } catch (error) {
      view().innerHTML = `<a class="back" href="#/home">Home</a>
        <div class="empty"><h2>Call not found</h2><p>${esc(error.message)}</p>
        <a class="btn primary" href="#/join">Enter another code</a></div>`;
      stopTimers();
      return;
    }
    // Only redraw when something changed, so buttons don't flicker every few seconds
    const snapshot = JSON.stringify(room);
    if (snapshot !== lastSeen) {
      lastSeen = snapshot;
      drawRoom(room);
    }
    if (room.status === "ended") stopTimers();
  };

  load();
  every(3000, load);  // checking in also tells the server we're still here
}

function roomMessage(room) {
  if (room.status === "ended") return "This call has ended. Thanks for practicing.";
  if (!room.is_member) return room.is_full ? "This call is full." : "Take a seat to join the conversation.";
  if (room.status === "live") {
    return "The call is live. Follow the steps under \"How this round works\". Live audio arrives in the next version of SpeakCircle.";
  }
  if (room.is_host) {
    return room.member_count < 2
      ? "Share the code or the invite link, then wait for at least one more person to start."
      : "Everyone ready? Start the call when you are.";
  }
  return "Waiting for the host to start the call.";
}

function roleCardHTML(room) {
  if (room.status === "ended" || !room.is_member || !room.format.next_label) return "";
  if (!room.role_card) {
    return `<div class="card role-card pending"><p class="eyebrow">Your role</p>
      <p>Roles are handed out when the host starts the call.</p></div>`;
  }
  return `<div class="card role-card">
    <p class="eyebrow">Your role card &middot; only you see this</p>
    <h2>${esc(room.role_card.title)}</h2>
    <ul>${room.role_card.lines.map((line) => `<li>${esc(line)}</li>`).join("")}</ul>
  </div>`;
}

function drawRoom(room) {
  const fmt = room.format;
  const ended = room.status === "ended";
  const statusLabel = { waiting: "Waiting", live: "Live", ended: "Ended" }[room.status];
  const inviteLink = `${location.origin}/#/room/${room.code}`;
  const emptySeats = ended ? 0 : room.max_people - room.member_count;

  let actions = "";
  if (ended) {
    actions = `<a class="btn primary" href="#/home">Back home</a>`;
  } else if (!room.is_member) {
    actions = `<button class="btn primary" id="join" ${room.is_full ? "disabled" : ""}>Join this call</button>`;
  } else if (room.is_host) {
    if (room.status === "waiting") {
      actions += `<button class="btn primary" id="start" ${room.member_count < 2 ? "disabled" : ""}>Start the call</button>`;
    }
    if (room.status === "live" && fmt.next_label) {
      actions += `<button class="btn primary" id="next-roles">${esc(fmt.next_label)}</button>`;
    }
    actions += `<button class="btn danger" id="end">End call for everyone</button>`;
  } else {
    actions = `<button class="btn danger" id="leave">Leave call</button>`;
  }

  view().innerHTML = `
    <a class="back" href="#/home">Home</a>
    <div class="room-head">
      <div>
        <p class="eyebrow">${esc(fmt.name)} &middot; ${room.visibility} call &middot; hosted by ${esc(room.host.name)}</p>
        <h1>${esc(room.title)}</h1>
      </div>
      <span class="pill ${room.status}">${statusLabel}</span>
    </div>

    <div class="room-grid">
      <div class="stack">
        <div class="card topic-card">
          <p class="eyebrow">${esc(fmt.topic_label)}</p>
          <h2>${esc(room.topic)}</h2>
          ${listHTML(fmt.points_label, room.talking_points)}
          ${room.is_host && !ended ? `<button class="btn small" id="new-topic">Suggest another ${esc(fmt.topic_noun)}</button>` : ""}
        </div>
        ${roleCardHTML(room)}
      </div>

      <div class="stack">
        <div class="card">
          <div class="row between"><h3>People</h3><span class="note">${room.member_count} of ${room.max_people}</span></div>
          <ul class="seats">
            ${room.members.map((m) => `<li class="seat">${avatar(m)}<span>${esc(m.name)}${m.id === state.user.id ? " (you)" : ""}</span>
              ${m.role ? `<span class="tag role">${esc(m.role)}</span>` : ""}
              ${m.is_host ? `<span class="tag">Host</span>` : ""}</li>`).join("")}
            ${Array.from({ length: emptySeats }, () => `<li class="seat empty-seat"><span class="avatar"></span>Open seat</li>`).join("")}
          </ul>
        </div>
        ${ended ? "" : `
        <div class="card agenda">
          <h3>How this round works</h3>
          <ol>${fmt.agenda.map((step) => `<li>${esc(step)}</li>`).join("")}</ol>
        </div>`}
      </div>
    </div>

    ${ended ? "" : `
    <div class="card share">
      <div>
        <p class="eyebrow">Call code</p>
        <span class="code">${room.code}</span>
      </div>
      <div class="row">
        <button class="btn small" id="copy-code">Copy code</button>
        <button class="btn small" id="copy-link">Copy invite link</button>
      </div>
    </div>`}

    <div class="room-actions">${actions}</div>
    <p class="note room-message">${roomMessage(room)}</p>`;

  const on = (id, fn) => { const el = $(`#${id}`); if (el) el.onclick = fn; };
  const post = (button, label, path, body) => busy(button, label, async () => {
    drawRoom(await api(`/api/rooms/${room.code}/${path}`, { method: "POST", body }));
  });

  on("copy-code", (e) => copy(room.code, e.currentTarget));
  on("copy-link", (e) => copy(inviteLink, e.currentTarget));
  on("join", (e) => post(e.currentTarget, "Joining...", "join"));
  on("start", (e) => post(e.currentTarget, "Starting...", "start"));
  on("next-roles", (e) => post(e.currentTarget, "Changing...", "roles/next"));
  on("new-topic", (e) => post(e.currentTarget, "Thinking...", "topic", {}));
  on("end", (e) => { if (confirm("End this call for everyone?")) post(e.currentTarget, "Ending...", "end"); });
  on("leave", (e) => busy(e.currentTarget, "Leaving...", async () => {
    await api(`/api/rooms/${room.code}/leave`, { method: "POST" });
    location.hash = "#/home";
  }));
}

function renderSolo() {
  let seconds = 120;
  let left = seconds;
  let running = null;

  view().innerHTML = `
    <a class="back" href="#/home">Home</a>
    <h1>Warm up alone</h1>
    <p class="lead">Pick a topic, set the timer and speak out loud until it runs out. Use the follow-up questions to give your answer a shape.</p>
    <div class="stack">
      <div class="card">
        <div class="suggest-row">
          ${categorySelect("solo-category")}
          <button class="btn primary" id="solo-topic-btn">Give me a topic</button>
        </div>
        <div id="solo-topic"></div>
      </div>
      <div class="card timer-card">
        ${segmented("length", [[60, "1 min"], [120, "2 min"], [180, "3 min"], [300, "5 min"]], seconds)}
        <div class="timer" id="timer">2:00</div>
        <button class="btn primary" id="timer-btn">Start speaking</button>
      </div>
    </div>`;

  const show = () => {
    const el = $("#timer");
    el.textContent = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
    el.className = `timer ${running ? "running" : left === 0 ? "done" : ""}`;
  };
  const stop = () => { clearInterval(running); running = null; };

  wireSegmented(view(), (_, value) => { stop(); seconds = left = Number(value); show(); $("#timer-btn").textContent = "Start speaking"; });

  $("#timer-btn").onclick = (event) => {
    const button = event.currentTarget;
    if (running) { stop(); button.textContent = "Resume"; show(); return; }
    if (left === 0) { left = seconds; button.textContent = "Start speaking"; show(); return; }
    button.textContent = "Pause";
    running = setInterval(() => {
      left -= 1;
      if (left <= 0) {
        left = 0;
        stop();
        button.textContent = "Reset";
        toast("Time is up. How did it go?");
      }
      show();
    }, 1000);
    state.timers.push(running);
    show();
  };

  $("#solo-topic-btn").onclick = (event) => busy(event.currentTarget, "Thinking...", async () => {
    const current = $("#solo-topic strong")?.textContent || "";
    const s = await api("/api/topics/suggest", {
      method: "POST",
      body: { format: "open", category: $("#solo-category").value || null, avoid: current },
    });
    $("#solo-topic").innerHTML = `<div class="topic-preview">${suggestionHTML(s)}</div>`;
    $("#solo-topic-btn").textContent = "Another topic";
  });
}

// ---------------------------------------------------------------
// Router and start-up
// ---------------------------------------------------------------

function stopTimers() {
  state.timers.forEach(clearInterval);
  state.timers = [];
}

function route() {
  stopTimers();
  if (!state.user) return renderAuth();   // the address (e.g. an invite link) is kept for after sign-in

  const [, page, arg] = (location.hash.slice(1) || "/home").split("/");
  const pages = {
    home: renderHome,
    solo: renderSolo,
    group: renderGroup,
    host: renderHost,
    join: renderJoin,
    room: () => renderRoom(arg || ""),
  };
  (pages[page] || renderHome)();
  window.scrollTo(0, 0);
}

async function start() {
  try {
    const [config, options] = await Promise.all([
      api("/api/auth/config"),
      api("/api/topics/options"),
    ]);
    state.googleClientId = config.google_client_id;
    state.formats = options.formats;
    state.categories = options.categories;
  } catch { /* the page still works without these */ }

  if (state.token) {
    try { state.user = (await api("/api/auth/me")).user; } catch { /* token expired: show sign-in */ }
  }
  renderAccount();
  route();
}

window.addEventListener("hashchange", route);
start();

// "Add to Home Screen": the service worker lets the installed app open even with a bad connection
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => { /* the site works fine without it */ });
}
