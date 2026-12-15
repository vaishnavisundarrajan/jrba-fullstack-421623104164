// app.js - booking page. Uses relative URLs only and textContent for all user data.
// AI-assisted (Claude), checked by me

let currentUser = null;
let selectedHour = null;
let slotRequestId = 0;   // ignore slow responses from an older court/date choice
let quoteRequestId = 0;

const $ = (id) => document.getElementById(id);

function showMessage(text, isError) {
  const box = $("message");
  box.textContent = text;
  box.className = isError ? "error" : "ok";
}

function errorText(data, status) {
  // Turn the server's JSON error into one readable line
  if (!data || typeof data !== "object") return "Something went wrong (HTTP " + status + ")";
  let text = data.error || "Something went wrong (HTTP " + status + ")";
  if (data.details && typeof data.details === "object") {
    text += ": " + Object.values(data.details).join("; ");
  }
  return text;
}

async function api(path, options) {
  // Returns parsed JSON on success; throws Error(message) on any failure
  const settings = Object.assign({ credentials: "same-origin" }, options || {});
  if (settings.body !== undefined) {
    settings.headers = Object.assign({ "Content-Type": "application/json" }, settings.headers);
    settings.body = JSON.stringify(settings.body);
  }
  let response;
  try {
    response = await fetch(path, settings);
  } catch (networkError) {
    throw new Error("Cannot reach the server. Check your internet and try again.");
  }
  let data = null;
  try {
    data = await response.json();
  } catch (notJson) {
    data = null;
  }
  if (!response.ok) {
    throw new Error(errorText(data, response.status));
  }
  return data;
}

// ------------------------------------------------------------- slots
function selectedCourt() { return $("court-select").value; }

async function loadCourts() {
  const data = await api("/api/courts");
  const select = $("court-select");
  select.textContent = "";
  data.courts.forEach((court) => {
    const option = document.createElement("option");
    option.value = court.id;
    option.textContent = court.name + " (" + formatRupees(court.price_per_hour) + "/hour)";
    select.appendChild(option);
  });
}

async function loadSlots() {
  const box = $("slots");
  const courtId = selectedCourt();
  const day = $("date-input").value;
  selectedHour = null;
  $("quote").textContent = "";
  if (!courtId || !day) {
    box.textContent = "";
    return;
  }
  const myRequest = ++slotRequestId;
  box.textContent = "Loading…";
  try {
    const data = await api("/api/courts/" + encodeURIComponent(courtId) +
                           "/slots?date=" + encodeURIComponent(day));
    if (myRequest !== slotRequestId) return;
    box.textContent = "";
    data.slots.forEach((slot) => {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.hour = slot.hour;
      button.textContent = slotLabel(slot.hour);
      button.className = slot.available ? "available" : "booked";
      button.disabled = !slot.available;
      box.appendChild(button);
    });
  } catch (err) {
    if (myRequest !== slotRequestId) return;
    box.textContent = "";
    showMessage(err.message, true);
  }
}

function chooseSlot(button) {
  document.querySelectorAll("#slots button.selected").forEach((b) => b.classList.remove("selected"));
  button.classList.add("selected");
  selectedHour = Number(button.dataset.hour);
  loadQuote();
}

async function loadQuote() {
  const box = $("quote");
  if (selectedHour === null) {
    box.textContent = "";
    return;
  }
  const myRequest = ++quoteRequestId;
  box.textContent = "Loading…";
  try {
    const url = buildQuoteUrl(selectedCourt(), $("date-input").value, selectedHour,
                              $("hours-select").value);
    const quote = await api(url);
    if (myRequest !== quoteRequestId) return;
    box.textContent = quoteSummary(quote);
  } catch (err) {
    if (myRequest !== quoteRequestId) return;
    box.textContent = "";
    showMessage(err.message, true);
  }
}

// ------------------------------------------------------- bookings
function bookingTime(b) {
  return slotLabel(b.start_hour) + " to " + slotLabel(b.start_hour + b.hours);
}

async function loadMyBookings() {
  const list = $("my-bookings");
  list.textContent = "";
  if (!currentUser) return;
  try {
    const data = await api("/api/bookings/mine");
    if (data.bookings.length === 0) {
      const empty = document.createElement("li");
      empty.textContent = "No bookings yet.";
      list.appendChild(empty);
    }
    data.bookings.forEach((b) => {
      const item = document.createElement("li");
      item.dataset.id = b.id;
      if (b.status === "cancelled") item.className = "cancelled";
      item.textContent = "#" + b.id + " " + b.court_name + " · " + b.play_date + " · " +
        bookingTime(b) + " · " + formatRupees(b.amount) + " · " + b.status;
      if (b.status === "booked") {
        const cancel = document.createElement("button");
        cancel.type = "button";
        cancel.className = "cancel-btn";
        cancel.textContent = "Cancel";
        item.appendChild(document.createElement("br"));
        item.appendChild(cancel);
      }
      list.appendChild(item);
    });
  } catch (err) {
    showMessage(err.message, true);
  }
}

async function bookSelected() {
  if (!currentUser) return showMessage("Please log in to book.", true);
  if (selectedHour === null) return showMessage("Pick a start time first.", true);
  $("book-btn").disabled = true;
  try {
    // no amount is sent - the server works out the price
    const booking = await api("/api/bookings", {
      method: "POST",
      body: {
        court_id: Number(selectedCourt()),
        date: $("date-input").value,
        start_hour: selectedHour,
        hours: Number($("hours-select").value),
      },
    });
    showMessage("Booked! Booking #" + booking.id + " – " + formatRupees(booking.amount), false);
    await loadSlots();
    await loadMyBookings();
  } catch (err) {
    showMessage(err.message, true);
  } finally {
    $("book-btn").disabled = false;
  }
}

async function cancelBooking(id) {
  try {
    await api("/api/bookings/" + encodeURIComponent(id) + "/cancel", { method: "POST" });
    showMessage("Booking #" + id + " cancelled.", false);
    await loadSlots();
    await loadMyBookings();
  } catch (err) {
    showMessage(err.message, true);
  }
}

// ------------------------------------------------------------ auth
function showUser(user) {
  currentUser = user;
  $("user-box").hidden = !user;
  $("auth-forms").hidden = !!user;
  $("user-info").textContent = user ? "Logged in as " + user.name : "";
  loadMyBookings();
}

async function submitAuth(event, path, body) {
  event.preventDefault();
  try {
    const data = await api(path, { method: "POST", body: body });
    event.target.reset();
    $("message").textContent = "";
    showUser(data.user);
  } catch (err) {
    showMessage(err.message, true);
  }
}

async function logout() {
  try {
    await api("/api/auth/logout", { method: "POST" });
    showUser(null);
    $("message").textContent = "";
  } catch (err) {
    showMessage(err.message, true);
  }
}

async function checkLogin() {
  try {
    const data = await api("/api/auth/me");
    showUser(data.user);
  } catch (err) {
    showUser(null); // 401 just means nobody is logged in
  }
}

// ------------------------------------------------------------ start
async function init() {
  $("date-input").value = todayISO();
  $("court-select").addEventListener("change", loadSlots);
  $("date-input").addEventListener("change", loadSlots);
  $("hours-select").addEventListener("change", loadQuote);
  $("slots").addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (button && !button.disabled) chooseSlot(button);
  });
  $("book-btn").addEventListener("click", bookSelected);
  $("logout-btn").addEventListener("click", logout);
  $("my-bookings").addEventListener("click", (e) => {
    const button = e.target.closest(".cancel-btn");
    if (button) cancelBooking(button.closest("li").dataset.id);
  });
  $("login-form").addEventListener("submit", (e) =>
    submitAuth(e, "/api/auth/login", {
      email: $("login-email").value, password: $("login-password").value }));
  $("register-form").addEventListener("submit", (e) =>
    submitAuth(e, "/api/auth/register", {
      name: $("reg-name").value, email: $("reg-email").value, password: $("reg-password").value }));
  try {
    await loadCourts();
  } catch (err) {
    showMessage(err.message, true);
  }
  await loadSlots();
  await checkLogin();
}

init();
