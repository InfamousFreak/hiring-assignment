"use strict";

const notice = document.getElementById("notice");

function say(text) {
  notice.textContent = text;
  notice.hidden = false;
}

async function post(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "X-Crashcat": "1" },
    body,
  });
  if (!response.ok) throw new Error(await response.text());
}

document.getElementById("files").addEventListener("change", async (event) => {
  // Weeks must be read oldest first; numbers in names sort by value.
  const files = [...event.target.files].sort((a, b) =>
    a.name.localeCompare(b.name, undefined, { numeric: true }));
  try {
    for (const [i, file] of files.entries()) {
      say(`Reading ${file.name} (${i + 1} of ${files.length})...`);
      await post("/add?name=" + encodeURIComponent(file.name), file);
    }
    location.assign("/");
  } catch (error) {
    say("Could not add the file: " + error.message);
    event.target.value = "";
  }
});

document.getElementById("reset").addEventListener("click", async () => {
  if (!confirm("Forget every file read so far?")) return;
  try {
    await post("/reset");
    location.assign("/");
  } catch (error) {
    say("Could not reset: " + error.message);
  }
});

for (const chip of document.querySelectorAll("[data-filter]")) {
  chip.addEventListener("click", () => {
    const wanted = chip.dataset.filter;
    for (const other of document.querySelectorAll("[data-filter]")) {
      other.classList.toggle("on", other === chip);
    }
    for (const row of document.querySelectorAll("[data-status]")) {
      row.hidden = wanted !== "" && row.dataset.status !== wanted;
    }
  });
}
