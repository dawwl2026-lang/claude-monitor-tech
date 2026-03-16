/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{vue,js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // 深色主题
        dark: {
          bg: '#0d1117',
          surface: '#161b22',
          'surface-hover': '#1c2128',
          inset: '#21262d',
          border: '#30363d',
          'border-muted': '#21262d',
        },
        // 浅色主题
        light: {
          bg: '#f8fafc',
          surface: '#ffffff',
          'surface-hover': '#f1f5f9',
          inset: '#e2e8f0',
          border: '#e2e8f0',
          'border-muted': '#f1f5f9',
        },
        // 强调色
        accent: {
          blue: '#58a6ff',
          green: '#3fb950',
          gold: '#e3b341',
          purple: '#bc8cff',
          red: '#f85149',
          orange: '#f0883e',
        }
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'monospace'],
      },
      animation: {
        'fade-in': 'fadeIn 0.3s ease-in-out',
        'slide-in': 'slideIn 0.3s ease-out',
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
      },
      keyframes: {
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        slideIn: {
          '0%': { transform: 'translateX(-10px)', opacity: '0' },
          '100%': { transform: 'translateX(0)', opacity: '1' },
        },
      },
    },
  },
  plugins: [],
}
