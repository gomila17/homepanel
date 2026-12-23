// Each palette has light and dark values in the order specified by vars.
const palettes = {
  Grafito: [
    "f3f3f3 ffffff dedede dcdcdc 1f1f1f 5c5c5c 1a5fd0 b42318 865000 137043",
    "171717 262626 363636 333333 ececec a3a3a3 7aa7f0 ff837a f7c566 76dba0",
  ],
  Azul: [
    "f4f7fc ffffff dce4ef e3eafe 182642 52647e 3759cb af243b 835008 006847",
    "101522 1a2131 323c52 29385b f3f6ff b3bed1 a9bcff ffacb2 f7c566 76dba0",
  ],
  Bosque: [
    "f3f6f2 ffffff d4e1dc d3f5e9 162c25 48655c 006852 aa2330 804b00 086137",
    "101918 192624 2c3c39 22443a f3f6ff acc3bc 80e7bd ffa3ac ffcc7e 96eea8",
  ],
  Terracota: [
    "f9f6f1 ffffff e4dbd1 f6e5d6 332a26 746057 834221 af243b 825000 176542",
    "201b19 302823 514037 584038 fff6ec d2bfb3 ffbe91 ff9f9e ffd276 8ee0ad",
  ],
};
const vars = "bg paper line soft ink muted accent red caution ok".split(" "),
  root = document.documentElement,
  system = matchMedia("(prefers-color-scheme: dark)"),
  modes = ["Claro", "Oscuro", "Según el sistema"];
let palette = "Grafito",
  choice = 1,
  dark;
try {
  let [p, c] = JSON.parse(localStorage.getItem("orbita.apariencia"));
  if (Object.hasOwn(palettes, p) && [0, 1, 2].includes(c)) {
    palette = p;
    choice = c;
  }
} catch {}
function apply() {
  dark = choice === 2 ? system.matches : choice === 1;
  const values = palettes[palette][+dark].split(" ");
  vars.forEach((v, i) => root.style.setProperty("--" + v, "#" + values[i]));
  root.style.colorScheme = dark ? "dark" : "light";
  root.style.backgroundColor = "var(--bg)";
}
apply();
