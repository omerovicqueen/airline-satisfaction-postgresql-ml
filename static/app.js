const RATING_FIELDS = [
  { key: "inflight_wifi_service", label: "Uçak İçi Wi-Fi" },
  { key: "online_boarding", label: "Online Biniş (Boarding)" },
  { key: "seat_comfort", label: "Koltuk Konforu" },
  { key: "inflight_entertainment", label: "Uçak İçi Eğlence" },
  { key: "onboard_service", label: "Kabin İçi Hizmet" },
  { key: "leg_room_service", label: "Diz Mesafesi" },
  { key: "cleanliness", label: "Temizlik" },
  { key: "food_and_drink", label: "Yiyecek & İçecek" },
  { key: "baggage_handling", label: "Bagaj İşlemleri" },
  { key: "checkin_service", label: "Check-in Hizmeti" },
  { key: "inflight_service", label: "Uçuş İçi Servis" },
  { key: "ease_of_online_booking", label: "Online Rezervasyon" },
  { key: "departure_arrival_time_convenient", label: "Saat Uygunluğu" },
  { key: "gate_location", label: "Kapı Konumu" },
];

const PRESETS = {
  satisfied: {
    gender: "Female",
    customer_type: "Loyal Customer",
    age: 38,
    type_of_travel: "Business travel",
    travel_class: "Business",
    flight_distance: 2150,
    departure_delay_minutes: 0,
    arrival_delay_minutes: 0,
    ratings: {
      inflight_wifi_service: 5,
      online_boarding: 5,
      seat_comfort: 5,
      inflight_entertainment: 5,
      onboard_service: 5,
      leg_room_service: 5,
      cleanliness: 5,
      food_and_drink: 4,
      baggage_handling: 5,
      checkin_service: 5,
      inflight_service: 5,
      ease_of_online_booking: 5,
      departure_arrival_time_convenient: 4,
      gate_location: 4,
    },
  },
  dissatisfied: {
    gender: "Male",
    customer_type: "disloyal Customer",
    age: 24,
    type_of_travel: "Personal Travel",
    travel_class: "Eco",
    flight_distance: 420,
    departure_delay_minutes: 95,
    arrival_delay_minutes: 105,
    ratings: {
      inflight_wifi_service: 1,
      online_boarding: 1,
      seat_comfort: 2,
      inflight_entertainment: 1,
      onboard_service: 2,
      leg_room_service: 1,
      cleanliness: 2,
      food_and_drink: 2,
      baggage_handling: 2,
      checkin_service: 2,
      inflight_service: 2,
      ease_of_online_booking: 1,
      departure_arrival_time_convenient: 2,
      gate_location: 2,
    },
  },
};

let currentSource = "api_live";

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatDate(isoStr) {
  if (!isoStr) return "—";
  const d = new Date(isoStr);
  return d.toLocaleString("tr-TR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/* 14 Hizmet Puanı Slider'ını Oluştur */
function renderRatingSliders() {
  const container = document.getElementById("ratings-container");
  container.innerHTML = "";
  RATING_FIELDS.forEach(({ key, label }) => {
    const item = document.createElement("div");
    item.className = "rating-item";
    item.innerHTML = `
      <div class="rating-head">
        <label for="${key}">${escapeHtml(label)}</label>
        <output id="${key}_val" class="rating-val" for="${key}">3</output>
      </div>
      <input type="range" id="${key}" name="${key}" min="0" max="5" step="1" value="3">
    `;
    const slider = item.querySelector("input");
    const output = item.querySelector("output");
    slider.addEventListener("input", () => {
      output.textContent = slider.value;
    });
    container.appendChild(item);
  });
}

function applyPreset(presetKey) {
  const preset = PRESETS[presetKey];
  if (!preset) return;
  const form = document.getElementById("predict-form");
  [
    "gender",
    "customer_type",
    "age",
    "type_of_travel",
    "travel_class",
    "flight_distance",
    "departure_delay_minutes",
    "arrival_delay_minutes",
  ].forEach((field) => {
    form.elements[field].value = preset[field];
  });

  Object.entries(preset.ratings).forEach(([key, val]) => {
    const input = form.elements[key];
    const out = document.getElementById(`${key}_val`);
    if (input) input.value = val;
    if (out) out.textContent = val;
  });
}

/* :user-invalid ile ARIA Senkronizasyonu */
function setupAccessibleValidation(form) {
  const announcer = document.createElement("div");
  announcer.setAttribute("aria-live", "polite");
  announcer.classList.add("visually-hidden");
  document.body.append(announcer);

  const linkError = (el, shown) => {
    const errorId = el.dataset.error;
    if (!errorId) return;
    const ids = (el.getAttribute("aria-describedby") || "")
      .split(/\s+/)
      .filter((id) => id && id !== errorId);
    if (shown) ids.push(errorId);
    if (ids.length) el.setAttribute("aria-describedby", ids.join(" "));
    else el.removeAttribute("aria-describedby");
  };

  const syncAria = (el, announce = false) => {
    if (!el.matches?.("input, select")) return;
    const isInvalid = el.matches(":user-invalid");
    el.setAttribute("aria-invalid", isInvalid ? "true" : "false");
    linkError(el, isInvalid);
    if (isInvalid && announce && el.dataset.error) {
      const errEl = document.getElementById(el.dataset.error);
      if (errEl) announcer.textContent = errEl.textContent.trim();
    }
  };

  form.querySelectorAll("input, select").forEach((el) => syncAria(el));
  form.addEventListener("blur", (e) => syncAria(e.target, true), true);
  form.addEventListener("input", (e) => syncAria(e.target));
  form.addEventListener("reset", () => {
    setTimeout(() => {
      form.querySelectorAll("input, select").forEach((el) => syncAria(el));
      RATING_FIELDS.forEach(({ key }) => {
        const slider = form.elements[key];
        const out = document.getElementById(`${key}_val`);
        if (slider && out) out.textContent = slider.value;
      });
    });
  });
}

/* API Çağrıları */
async function loadHealth() {
  const badge = document.getElementById("health-badge");
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    if (res.ok && data.status === "healthy") {
      badge.className = "badge badge-success";
      badge.textContent = "PostgreSQL & ML Aktif";
    } else {
      badge.className = "badge badge-danger";
      badge.textContent = "Bağlantı Sorunu";
    }
  } catch {
    badge.className = "badge badge-danger";
    badge.textContent = "API Erişilemiyor";
  }
}

async function loadStats() {
  const res = await fetch("/api/stats");
  if (!res.ok) return;
  const data = await res.json();

  document.getElementById("kpi-total-records").textContent =
    data.total_records.toLocaleString("tr-TR");
  const splits = data.dataset_splits || {};
  document.getElementById("kpi-splits").textContent =
    `Train: ${(splits.train || 0).toLocaleString("tr-TR")} · Test: ${(splits.test || 0).toLocaleString("tr-TR")} · Live: ${splits.live || 0}`;

  const live = data.live_predictions || {};
  document.getElementById("kpi-live-count").textContent = live.total || 0;
  document.getElementById("kpi-live-split").textContent =
    `Memnun: ${live.satisfied || 0} · Memnun Değil: ${live.neutral_or_dissatisfied || 0}`;
}

async function loadModels() {
  const res = await fetch("/api/models");
  if (!res.ok) return;
  const data = await res.json();

  const models = data.models || [];
  const active = models.find((m) => m.is_active) || models[0];
  if (active) {
    document.getElementById("kpi-active-model").textContent = active.model_name;
    document.getElementById("kpi-accuracy").textContent =
      `Accuracy: %${(active.accuracy * 100).toFixed(2)}`;
    document.getElementById("kpi-f1-auc").textContent =
      `${(active.f1_score * 100).toFixed(2)}% / ${active.roc_auc.toFixed(4)}`;
    document.getElementById("kpi-db-fetch").textContent =
      `DB Çekme: ${active.db_fetch_time_ms.toFixed(1)} ms · Eğitim: ${active.train_time_sec.toFixed(2)} sn`;
  }

  const tbody = document.getElementById("models-tbody");
  if (!models.length) {
    tbody.innerHTML = '<tr><td colspan="8" class="empty-cell">Kayıtlı model bulunamadı.</td></tr>';
  } else {
    tbody.innerHTML = models
      .map(
        (m) => `
      <tr>
        <th scope="row">${escapeHtml(m.model_name)} (#${m.run_id})</th>
        <td>%${(m.accuracy * 100).toFixed(2)}</td>
        <td>%${(m.precision * 100).toFixed(2)}</td>
        <td>%${(m.recall * 100).toFixed(2)}</td>
        <td>%${(m.f1_score * 100).toFixed(2)}</td>
        <td>${m.roc_auc.toFixed(4)}</td>
        <td>${m.db_fetch_time_ms.toFixed(1)} ms</td>
        <td>
          ${
            m.is_active
              ? '<span class="badge badge-success">Aktif Model</span>'
              : '<span class="badge badge-neutral">Karşılaştırma</span>'
          }
        </td>
      </tr>
    `
      )
      .join("");
  }

  const bars = document.getElementById("feature-bars");
  const topFeatures = (data.top_features || []).slice(0, 8);
  if (!topFeatures.length) {
    bars.textContent = "Özellik önemi verisi bulunamadı.";
    return;
  }
  const maxImp = Math.max(...topFeatures.map((f) => f.importance), 0.01);
  bars.innerHTML = topFeatures
    .map((f) => {
      const pct = (f.importance * 100).toFixed(1);
      const width = Math.max(6, Math.round((f.importance / maxImp) * 100));
      return `
        <div>
          <div class="feature-row-head">
            <span>${escapeHtml(f.feature.replaceAll("_", " "))}</span>
            <span>%${pct}</span>
          </div>
          <div class="feature-track">
            <div class="feature-fill" style="width: ${width}%"></div>
          </div>
        </div>
      `;
    })
    .join("");
}

async function loadPredictions(source = currentSource) {
  currentSource = source;
  const tbody = document.getElementById("predictions-tbody");
  tbody.innerHTML = '<tr><td colspan="8" class="empty-cell">Yükleniyor...</td></tr>';

  const res = await fetch(`/api/predictions?source=${encodeURIComponent(source)}&limit=25`);
  if (!res.ok) {
    tbody.innerHTML = '<tr><td colspan="8" class="empty-cell">Tahminler yüklenemedi.</td></tr>';
    return;
  }
  const data = await res.json();
  const items = data.predictions || [];

  if (!items.length) {
    tbody.innerHTML =
      '<tr><td colspan="8" class="empty-cell">Bu kategoride henüz tahmin kaydı yok.</td></tr>';
    return;
  }

  tbody.innerHTML = items
    .map((item) => {
      const isSat = item.predicted_satisfaction === "satisfied";
      const badgeClass = isSat ? "badge-success" : "badge-danger";
      const labelTr = isSat ? "Memnun (satisfied)" : "Memnun Değil";
      const deleteBtn =
        item.prediction_source === "api_live"
          ? `<button type="button" class="btn btn-sm btn-danger-soft delete-btn" data-id="${item.prediction_id}">Sil</button>`
          : '<span class="muted">Test Kaydı</span>';

      return `
        <tr>
          <th scope="row">#${item.prediction_id}</th>
          <td>${escapeHtml(item.gender)}, ${item.age} yaş (${escapeHtml(item.customer_type)})</td>
          <td>${escapeHtml(item.travel_class)} · ${escapeHtml(item.type_of_travel)}</td>
          <td>${item.flight_distance} mil / ${item.departure_delay_minutes} dk</td>
          <td><span class="badge ${badgeClass}">${labelTr}</span></td>
          <td>%${(item.confidence_score * 100).toFixed(1)}</td>
          <td>${formatDate(item.predicted_at)}</td>
          <td>${deleteBtn}</td>
        </tr>
      `;
    })
    .join("");
}

async function handleDelete(predictionId) {
  const res = await fetch(`/api/predictions/${predictionId}`, { method: "DELETE" });
  if (res.ok) {
    await Promise.all([loadStats(), loadPredictions(currentSource)]);
  }
}

function renderPredictionResult(data) {
  const box = document.getElementById("prediction-result");
  const isSat = data.predicted_satisfaction === "satisfied";
  const pct = (data.confidence_score * 100).toFixed(2);
  const satPct = (data.satisfied_probability * 100).toFixed(2);

  box.className = `result-box ${isSat ? "is-satisfied" : "is-dissatisfied"}`;
  box.innerHTML = `
    <span class="badge ${isSat ? "badge-success" : "badge-danger"}">
      ${isSat ? "MEMNUN (satisfied)" : "NÖTR / MEMNUN DEĞİL"}
    </span>
    <p class="result-title">Güven Skoru: %${pct}</p>
    <div class="progress-track" aria-hidden="true">
      <div class="progress-fill" style="width: ${Math.min(100, Number(pct))}%"></div>
    </div>
    <p class="muted" style="margin-bottom: 0.75rem;">
      Memnuniyet Olasılığı: <strong>%${satPct}</strong> · Model: <strong>${escapeHtml(data.model_name)}</strong>
    </p>
    <div class="result-meta">
      <div><strong>Prediction ID:</strong> #${data.prediction_id}</div>
      <div><strong>Passenger ID:</strong> #${data.passenger_id}</div>
      <div><strong>Flight ID:</strong> #${data.flight_id}</div>
      <div><strong>PostgreSQL:</strong> Kaydedildi ✓</div>
    </div>
  `;
}

async function handleSubmit(event) {
  event.preventDefault();
  const form = event.currentTarget;

  if (!form.checkValidity()) {
    const firstInvalid = form.querySelector(":invalid");
    if (firstInvalid) {
      firstInvalid.focus();
      firstInvalid.reportValidity();
    }
    return;
  }

  const submitBtn = document.getElementById("submit-btn");
  submitBtn.disabled = true;
  submitBtn.textContent = "Tahmin hesaplanıyor...";

  const formData = new FormData(form);
  const rawArr = formData.get("arrival_delay_minutes");
  const payload = {
    gender: formData.get("gender"),
    customer_type: formData.get("customer_type"),
    age: Number(formData.get("age")),
    type_of_travel: formData.get("type_of_travel"),
    travel_class: formData.get("travel_class"),
    flight_distance: Number(formData.get("flight_distance")),
    departure_delay_minutes: Number(formData.get("departure_delay_minutes")),
    arrival_delay_minutes: rawArr === "" || rawArr === null ? null : Number(rawArr),
  };

  RATING_FIELDS.forEach(({ key }) => {
    payload[key] = Number(formData.get(key));
  });

  try {
    const res = await fetch("/api/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();

    if (!res.ok) {
      const box = document.getElementById("prediction-result");
      box.className = "result-box is-dissatisfied";
      box.textContent = `Hata: ${data.error || "Tahmin yapılamadı."}`;
      return;
    }

    renderPredictionResult(data);
    await Promise.all([loadStats(), loadPredictions("api_live")]);
    document.querySelectorAll(".filter-btn").forEach((btn) => {
      const active = btn.dataset.source === "api_live";
      btn.className = `btn btn-sm ${active ? "btn-primary" : "btn-outline"} filter-btn`;
    });
  } catch (err) {
    const box = document.getElementById("prediction-result");
    box.className = "result-box is-dissatisfied";
    box.textContent = `Sunucuya bağlanılamadı: ${err.message}`;
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Tahmin Et ve PostgreSQL'e Kaydet";
  }
}

/* Başlatma */
document.addEventListener("DOMContentLoaded", () => {
  renderRatingSliders();

  const form = document.getElementById("predict-form");
  setupAccessibleValidation(form);
  form.addEventListener("submit", handleSubmit);

  document
    .getElementById("preset-satisfied")
    .addEventListener("click", () => applyPreset("satisfied"));
  document
    .getElementById("preset-dissatisfied")
    .addEventListener("click", () => applyPreset("dissatisfied"));

  document.querySelectorAll(".filter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".filter-btn").forEach((b) => {
        b.className = "btn btn-sm btn-outline filter-btn";
      });
      btn.className = "btn btn-sm btn-primary filter-btn";
      loadPredictions(btn.dataset.source);
    });
  });

  document.getElementById("refresh-btn").addEventListener("click", () => {
    loadStats();
    loadPredictions(currentSource);
  });

  document.getElementById("predictions-tbody").addEventListener("click", (e) => {
    const btn = e.target.closest(".delete-btn");
    if (btn) handleDelete(btn.dataset.id);
  });

  loadHealth();
  loadStats();
  loadModels();
  loadPredictions("api_live");
});