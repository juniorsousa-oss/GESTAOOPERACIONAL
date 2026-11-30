export default function render({ data, parentElement, setTriggerValue }) {
  const form = parentElement.querySelector(".gestao-native-login");
  const fields = form.querySelector("fieldset");
  const password = form.elements.namedItem("password");
  const submit = form.querySelector(".gestao-submit");
  const show = form.querySelector(".gestao-show-password");
  const error = form.querySelector(".gestao-login-error");

  function setPasswordVisible(visible) {
    password.type = visible ? "text" : "password";
    show.setAttribute("aria-pressed", String(visible));
    show.setAttribute("aria-label", visible ? "Ocultar senha" : "Mostrar senha");
  }

  // Do not reveal the password on submit. On rejection the same form stays
  // mounted and allows retry; on success the server removes it altogether.
  if (form.dataset.retry !== String(data.retry)) {
    form.dataset.retry = String(data.retry);
    password.value = "";
    setPasswordVisible(false);
    submit.disabled = false;
    form.removeAttribute("aria-busy");
    error.textContent = data.retry ? "Não foi possível entrar. Verifique usuário e senha." : "";
    if (data.retry) password.focus();
  }

  function onSubmit(event) {
    event.preventDefault();
    if (submit.disabled) return;
    // A browser password manager can populate the DOM without emitting an
    // input event. Read both values at native submit, not on each keystroke.
    setPasswordVisible(false);
    const values = new FormData(form);
    submit.disabled = true;
    form.setAttribute("aria-busy", "true");
    error.textContent = "";
    setTriggerValue("submit", {
      email: values.get("username"),
      password: values.get("password"),
    });
  }

  function onShow() {
    setPasswordVisible(password.type === "password");
  }

  form.addEventListener("submit", onSubmit);
  show.addEventListener("click", onShow);
  fields.disabled = false;
  return () => {
    fields.disabled = true;
    form.removeEventListener("submit", onSubmit);
    show.removeEventListener("click", onShow);
  };
}
