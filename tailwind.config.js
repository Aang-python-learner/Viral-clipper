/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./app/**/*.{js,jsx}", "./components/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#14161F",
        panel: "#1C1F2B",
        raised: "#242838",
        line: "#2E3245",
        text: "#EEEAF6",
        mute: "#9A9DB3",
        hot: "#FF5470",
        gold: "#FFC83D",
      },
      fontFamily: {
        display: ["var(--font-display)", "system-ui", "sans-serif"],
        body: ["var(--font-body)", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
