/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{vue,js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        paper: {
          DEFAULT: '#F5F3EE',
          card: '#FDFCF9',
          muted: '#EAE6DD',
          border: '#18181B',
          subtle: '#D4CFC3'
        },
        ink: {
          DEFAULT: '#121316',
          muted: '#52555E',
          faint: '#858892'
        },
        signal: {
          orange: '#FF4F00',
          orangeHover: '#E04500',
          green: '#008A52',
          greenBg: '#E3F7ED',
          amber: '#C87A00',
          amberBg: '#FFF5E0',
          red: '#D92D20',
          redBg: '#FEECEB'
        }
      },
      fontFamily: {
        sans: ['"Space Grotesk"', '"IBM Plex Sans"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'monospace']
      },
      boxShadow: {
        'brutal': '3px 3px 0px 0px #121316',
        'brutal-sm': '2px 2px 0px 0px #121316',
        'brutal-orange': '3px 3px 0px 0px #FF4F00'
      }
    },
  },
  plugins: [],
}
