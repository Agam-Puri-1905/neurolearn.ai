// Tailwind settings. Colours come from the Sunny Pop palette in static/css/styles.css,
// so light, dark and high-contrast themes all work. Rebuild after changing templates:
//   tools/tailwindcss.exe -i static/css/tailwind.input.css -o static/css/tailwind.css --minify
const c = (name) => `rgb(var(--rgb-${name}) / <alpha-value>)`;

module.exports = {
  content: ["./templates/**/*.html", "./static/js/**/*.js"],
  theme: {
    extend: {
      colors: {
        primary: c("primary"), accent: c("accent"), reward: c("reward"),
        "brand-coral": "var(--brand-coral)", "brand-teal": "var(--brand-teal)", "brand-sun": "var(--brand-sun)",
        "on-bright": "var(--on-bright)", "accent-soft": "var(--accent-soft)", success: c("success"), error: c("error"), info: c("info"), ink: c("ink"), paper: c("paper"),
        // Plain token colours (no opacity variants needed)
        "ink-2": "var(--ink-2)", "ink-3": "var(--ink-3)", surface: "var(--surface)",
        "surface-2": "var(--surface-2)", line: "var(--border)", "primary-strong": "var(--primary-strong)",
        "primary-soft": "var(--primary-soft)", "reward-soft": "var(--reward-soft)", "success-soft": "var(--success-soft)",
        "error-soft": "var(--error-soft)", "info-soft": "var(--info-soft)", "on-primary": "var(--on-primary)",
        // Older names used in the pages, mapped onto the new palette
        indigo: c("primary"), violet: c("primary"), teal: c("accent"), cyan: c("accent"),
        coral: c("error"), rose: c("error"), amber: c("reward"), gold: c("reward"),
        emerald: c("success"), lavender: c("info"),
      },
      fontFamily: {
        heading: ["var(--font-heading)"],
        ui: ["var(--font-ui)"],
      },
    },
  },
};
