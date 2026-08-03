const modelRoot = document.getElementById("model-root");
const analysisId = modelRoot.dataset.analysisId;
const form = document.getElementById("model-form");
const modelMessage = document.getElementById("model-message");
let modelCapabilities = {speed: false, direction: false};

function updatePositionNote() {
  document.getElementById("position-note").textContent =
    modelCapabilities.speed || modelCapabilities.direction
      ? t("model.note.hasSpeed")
      : t("model.note.noSpeed");
}

async function initializeModel() {
  try {
    const status = await apiFetch(`/api/football/analyses/${analysisId}`);
    const params = status.model_parameters || {};
    const segment = status.segment || {};
    for (const [key, value] of Object.entries(params)) {
      if (form.elements[key] && value !== null) form.elements[key].value = value;
    }
    for (const [key, value] of Object.entries(segment)) {
      if (form.elements[key] && value !== null) form.elements[key].value = value;
    }
    modelCapabilities = {
      speed: Boolean(status.capabilities?.speed),
      direction: Boolean(status.capabilities?.orientation),
    };
    document.getElementById("speed-weight").disabled = !modelCapabilities.speed;
    document.getElementById("direction-weight").disabled = !modelCapabilities.direction;
    updatePositionNote();
  } catch (error) {
    modelMessage.textContent = error.message;
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  modelMessage.textContent = t("model.generating");
  const value = (name) => form.elements[name]?.value;
  const numberOrNull = (name) => value(name) === "" || form.elements[name]?.disabled ? null : Number(value(name));
  const payload = {
    segment: {
      preset: value("preset"),
      start_second: numberOrNull("start_second"),
      end_second: numberOrNull("end_second"),
      possession_id: numberOrNull("possession_id"),
    },
    interaction_field: {
      grid_x: numberOrNull("grid_x"),
      grid_y: numberOrNull("grid_y"),
      influence_radius: numberOrNull("influence_radius"),
      speed_weight: numberOrNull("speed_weight"),
      direction_weight: numberOrNull("direction_weight"),
      decay_exponent: numberOrNull("decay_exponent"),
      max_frames: numberOrNull("max_frames"),
    },
  };
  try {
    await apiFetch(`/api/football/analyses/${analysisId}/recalculate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    window.location.href = `/analyses/${analysisId}`;
  } catch (error) {
    modelMessage.textContent = error.message;
  }
});

window.addEventListener("i18n:changed", updatePositionNote);

initializeModel();
