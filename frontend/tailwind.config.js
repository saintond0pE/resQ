/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        risk: {
          low: '#10B981',      // Emerald-500
          moderate: '#F59E0B', // Amber-500
          high: '#F97316',     // Orange-500
          veryhigh: '#E11D48', // Rose-600
          extreme: '#7C3AED',  // Violet-600 / Dark Red
        },
      },
    },
  },
  plugins: [],
}
