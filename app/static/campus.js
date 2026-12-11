const root = document.documentElement;
const savedTheme = localStorage.getItem("campusfix-theme");
if (savedTheme) root.dataset.theme = savedTheme;
else if (matchMedia("(prefers-color-scheme: dark)").matches) root.dataset.theme = "dark";

document.querySelector(".theme")?.addEventListener("click", () => {
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem("campusfix-theme", root.dataset.theme);
});

document.querySelector(".hamburger")?.addEventListener("click", (event) => {
  const open = document.querySelector(".shell").classList.toggle("menu-open");
  event.currentTarget.setAttribute("aria-expanded", String(open));
});

for (const select of document.querySelectorAll("[data-category]")) {
  const fields = select.form.querySelectorAll("[data-fields]");
  function syncCategory() {
    for (const fieldset of fields) {
      const visible = fieldset.dataset.fields === select.value;
      fieldset.hidden = !visible;
      fieldset.disabled = !visible;
    }
  }
  select.addEventListener("change", syncCategory);
  syncCategory();
}

for (const button of document.querySelectorAll("[data-confirm]")) {
  button.addEventListener("click", (event) => {
    if (!window.confirm(button.dataset.confirm)) event.preventDefault();
  });
}
