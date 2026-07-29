const modelRoot = document.getElementById("model-root");
const analysisId = modelRoot.dataset.analysisId;
const form = document.getElementById("model-form");
const modelMessage = document.getElementById("model-message");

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
    const hasSpeed = Boolean(status.capabilities?.speed);
    const hasDirection = Boolean(status.capabilities?.orientation);
    document.getElementById("speed-weight").disabled = !hasSpeed;
    document.getElementById("direction-weight").disabled = !hasDirection;
    document.getElementById("position-note").textContent =
      hasSpeed || hasDirection
        ? "Available position attributes will modify directional influence."
        : "This dataset has no speed or orientation observations; those weights remain inactive.";
  } catch (error) {
    modelMessage.textContent = error.message;
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  modelMessage.textContent = "Creating a new analysis revision…";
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

initializeModel();
