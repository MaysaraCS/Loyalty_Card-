function confetti(n) {
  n = n || 110;
  const colors = ["#f59e0b", "#ef4444", "#10b981", "#3b82f6", "#a855f7", "#fde047"];
  for (let i = 0; i < n; i++) {
    const d = document.createElement("div");
    d.className = "confetti";
    d.style.left = Math.random() * 100 + "vw";
    d.style.background = colors[i % colors.length];
    d.style.animationDuration = 2 + Math.random() * 2.5 + "s";
    d.style.animationDelay = Math.random() * 0.5 + "s";
    d.style.transform = "rotate(" + Math.random() * 360 + "deg)";
    document.body.appendChild(d);
    setTimeout(function () { d.remove(); }, 5500);
  }
}
