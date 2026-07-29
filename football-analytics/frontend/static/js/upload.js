const uploadForm = document.getElementById("upload-form");
const uploadMessage = document.getElementById("upload-message");

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  uploadMessage.textContent = "Uploading and validating data…";
  const form = new FormData(uploadForm);
  for (const key of ["match_id", "start_second", "end_second", "possession_id"]) {
    if (!form.get(key)) form.delete(key);
  }
  try {
    const payload = await apiFetch("/api/football/analyses", { method: "POST", body: form });
    window.location.href = payload.links.detail_page;
  } catch (error) {
    uploadMessage.textContent = error.message;
  }
});
