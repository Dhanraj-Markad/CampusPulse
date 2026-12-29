// menu and dark mode
document.getElementById("menu").onclick = () => document.body.classList.toggle("open");
document.getElementById("theme").onclick = () => {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  try { localStorage.setItem("look", root.dataset.theme); } catch (e) {}
  document.dispatchEvent(new Event("themechange"));
};
// numbers that count up
document.querySelectorAll("[data-count]").forEach(el => {
  const end = Number(el.dataset.count); let step = 0;
  const timer = setInterval(() => {
    el.textContent = Math.round(end * ++step / 30);
    if (step >= 30) clearInterval(timer);
  }, 25);
});
// cards slide in
if ("IntersectionObserver" in window) {
  const seen = new IntersectionObserver(items => items.forEach(i => {
    if (i.isIntersecting) { i.target.classList.add("show"); seen.unobserve(i.target); }
  }), {threshold: 0.05});
  document.querySelectorAll(".reveal").forEach(el => { el.classList.add("waiting"); seen.observe(el); });
}
// countdown to each event
function countdowns() {
  document.querySelectorAll("[data-when]").forEach(el => {
    const left = new Date(el.dataset.when) - Date.now();
    if (left <= 0) { el.textContent = "🔴 Started"; return; }
    const d = Math.floor(left / 864e5), h = Math.floor(left / 36e5) % 24, m = Math.floor(left / 6e4) % 60;
    el.textContent = `⏳ ${d}d ${h}h ${m}m to go`;
  });
}
countdowns(); setInterval(countdowns, 30000);
// confetti after a successful registration
if (document.querySelector(".ticket") && document.querySelector(".flash.success")) {
  for (let i = 0; i < 80; i++) {
    const bit = document.createElement("i");
    bit.className = "confetti";
    bit.style.left = Math.random() * 100 + "vw";
    bit.style.background = `hsl(${Math.random() * 360} 90% 60%)`;
    bit.style.animationDelay = Math.random() + "s";
    document.body.append(bit);
    setTimeout(() => bit.remove(), 4000);
  }
}
