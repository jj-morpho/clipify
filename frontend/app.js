const state = {
  jobId: null,
  candidates: [],
  selected: new Set(),
};

const $ = (id) => document.getElementById(id);
const setActive = (id) => $(id).classList.add("active");

// ---------- Upload ----------

const fileInput = $("file");
const fileLabel = $("file-label");
const uploadProgress = $("upload-progress");

document.querySelector(".dropzone").addEventListener("dragover", (e) => {
  e.preventDefault();
});
document.querySelector(".dropzone").addEventListener("drop", (e) => {
  e.preventDefault();
  if (e.dataTransfer.files.length) {
    fileInput.files = e.dataTransfer.files;
    upload(e.dataTransfer.files[0]);
  }
});

fileInput.addEventListener("change", () => {
  if (fileInput.files.length) upload(fileInput.files[0]);
});

function upload(file) {
  fileLabel.textContent = `Uploading ${file.name}…`;
  uploadProgress.hidden = false;
  const xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/upload");
  xhr.upload.onprogress = (e) => {
    if (e.lengthComputable) uploadProgress.value = (e.loaded / e.total) * 100;
  };
  xhr.onload = () => {
    if (xhr.status !== 200) {
      fileLabel.textContent = `Upload failed: ${xhr.responseText}`;
      return;
    }
    const data = JSON.parse(xhr.responseText);
    state.jobId = data.job_id;
    fileLabel.textContent = `${file.name} uploaded ✓`;
    uploadProgress.hidden = true;
    setActive("step-prompt");
  };
  const fd = new FormData();
  fd.append("file", file);
  xhr.send(fd);
}

// ---------- Analyze ----------

$("analyze-btn").addEventListener("click", async () => {
  const prompt = $("prompt").value.trim();
  if (!prompt) return;
  $("analyze-btn").disabled = true;
  $("analyze-status").textContent = "Starting…";

  await fetch("/api/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ job_id: state.jobId, prompt }),
  });

  pollStatus(
    (s) => {
      $("analyze-status").textContent = s.progress || "";
      if (s.error) {
        $("analyze-status").textContent = "Error: " + s.error.split("\n")[0];
        $("analyze-status").classList.add("error");
        $("analyze-btn").disabled = false;
        return true;
      }
      if (s.candidates) {
        renderCandidates(s.candidates);
        return true;
      }
      return false;
    }
  );
});

function pollStatus(cb) {
  const tick = async () => {
    const r = await fetch(`/api/status/${state.jobId}`);
    const s = await r.json();
    const done = cb(s);
    if (!done) setTimeout(tick, 1500);
  };
  tick();
}

function renderCandidates(candidates) {
  state.candidates = candidates;
  state.selected = new Set(candidates.map((_, i) => i));
  const wrap = $("candidates");
  wrap.innerHTML = "";
  candidates.forEach((c, i) => {
    const div = document.createElement("div");
    div.className = "candidate";
    div.innerHTML = `
      <input type="checkbox" id="c${i}" checked />
      <div class="meta">
        <div class="title">${escapeHtml(c.title || `Clip ${i + 1}`)}</div>
        <div class="why">${escapeHtml(c.why || "")}</div>
        <div class="span">${fmt(c.start)} → ${fmt(c.end)}  (${(c.end - c.start).toFixed(1)}s)</div>
      </div>
    `;
    div.querySelector("input").addEventListener("change", (e) => {
      if (e.target.checked) state.selected.add(i);
      else state.selected.delete(i);
    });
    wrap.appendChild(div);
  });
  $("analyze-status").textContent = `Found ${candidates.length} candidates`;
  setActive("step-clips");
  setActive("step-style");
}

function fmt(t) {
  const m = Math.floor(t / 60);
  const s = (t % 60).toFixed(1).padStart(4, "0");
  return `${m}:${s}`;
}
function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// ---------- Render ----------

$("render-btn").addEventListener("click", async () => {
  const style = collectStyle();
  const removeFillers = $("removeFillers").checked;
  $("render-btn").disabled = true;
  $("render-status").textContent = "Rendering…";
  setActive("step-output");
  $("outputs").innerHTML = "";

  const indices = [...state.selected].sort((a, b) => a - b);
  for (const i of indices) {
    const c = state.candidates[i];
    const row = document.createElement("div");
    row.className = "output";
    row.innerHTML = `<span>${escapeHtml(c.title || `Clip ${i + 1}`)}</span><span class="status">queued…</span>`;
    $("outputs").appendChild(row);

    await fetch("/api/render", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: state.jobId,
        clip_index: i,
        start: c.start,
        end: c.end,
        title: c.title || `clip_${i + 1}`,
        remove_fillers: removeFillers,
        caption_style: style,
      }),
    });

    await new Promise((resolve) => {
      pollStatus((s) => {
        const out = (s.outputs || {})[String(i)];
        const statusEl = row.querySelector(".status");
        if (s.error) {
          statusEl.textContent = "error: " + s.error.split("\n")[0];
          statusEl.classList.add("error");
          resolve();
          return true;
        }
        if (out) {
          statusEl.innerHTML = `<a href="/api/download/${state.jobId}/${out.filename}" download>Download</a>`;
          resolve();
          return true;
        }
        statusEl.textContent = s.progress || "working…";
        return false;
      });
    });
  }

  $("render-btn").disabled = false;
  $("render-status").textContent = "All done";
});

function collectStyle() {
  return {
    fontName: $("fontName").value,
    fontSize: parseInt($("fontSize").value, 10),
    wordsPerLine: parseInt($("wordsPerLine").value, 10),
    marginV: parseInt($("marginV").value, 10),
    primaryColor: $("primaryColor").value,
    outlineColor: $("outlineColor").value,
    highlightColor: $("highlightColor").value,
    outlineWidth: parseFloat($("outlineWidth").value),
    shadow: parseFloat($("shadow").value),
    alignment: parseInt($("alignment").value, 10),
    bold: $("bold").checked,
    italic: $("italic").checked,
    uppercase: $("uppercase").checked,
    highlightActive: $("highlightActive").checked,
    popScale: $("popScale").checked,
    fadeIn: $("fadeIn").checked,
  };
}
