import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import jsxA11y from 'eslint-plugin-jsx-a11y'
import tseslint from 'typescript-eslint'

// src/apps/{parent,child,admin} 사이 import 금지(나중에 따로 떼어낼 수 있게 경계 유지)
const appBoundary = (self, others) => ({
  files: [`src/apps/${self}/**/*.{ts,tsx}`],
  rules: {
    'no-restricted-imports': [
      'error',
      {
        patterns: others.map((o) => ({
          group: [`@/apps/${o}`, `@/apps/${o}/*`, `**/apps/${o}`, `**/apps/${o}/*`],
          message: `src/apps/${self} 에서 src/apps/${o} 를 가져오지 않음. 공통 코드는 src/components · services · store 로 옮김`,
        })),
      },
    ],
  },
})

export default tseslint.config(
  { ignores: ['dist', 'public/runtime-env.js'] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    files: ['**/*.{ts,tsx}'],
    languageOptions: { ecmaVersion: 2022, globals: globals.browser },
    plugins: {
      'react-hooks': reactHooks,
      'react-refresh': reactRefresh,
      'jsx-a11y': jsxA11y,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      ...jsxA11y.flatConfigs.recommended.rules,
      'react-refresh/only-export-components': ['warn', { allowConstantExport: true }],
    },
  },
  appBoundary('parent', ['child', 'admin']),
  appBoundary('child', ['parent', 'admin']),
  appBoundary('admin', ['parent', 'child']),
)
