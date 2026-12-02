import js from '@eslint/js';
import tseslint from 'typescript-eslint';
import globals from 'globals';

export default tseslint.config(
  { ignores: ['.local/**', 'dist/**', 'test-results/**', 'playwright-report/**'] },
  { ...js.configs.recommended, languageOptions: { globals: globals.node } },
  ...tseslint.configs.recommended,
);
