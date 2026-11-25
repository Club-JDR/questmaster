/** Lint of the Vue fronts and the browser tests (`npm run lint:front`); formatting is not its job. */
import js from "@eslint/js";
import vue from "eslint-plugin-vue";
import { defineConfig } from "eslint/config";
import globals from "globals";
import ts from "typescript-eslint";

export default defineConfig(
  {
    ignores: [
      "**/dist/**",
      "**/.nuxt/**",
      "**/.output/**",
      "front/shared/api/schema.d.ts", // generated
    ],
  },
  js.configs.recommended,
  ...ts.configs.recommended,
  ...vue.configs["flat/essential"],
  {
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
  },
  {
    files: ["**/*.ts", "**/*.vue"],
    rules: {
      "no-undef": "off", // TypeScript's job, which knows Nuxt's auto-imports
      "vue/multi-word-component-names": "off", // pages and layouts are named by their route
      "vue/no-v-html": "error",
      "@typescript-eslint/no-unused-vars": ["error", { varsIgnorePattern: "^_", argsIgnorePattern: "^_" }],
    },
  },
  {
    files: ["**/*.vue"],
    languageOptions: { parserOptions: { parser: ts.parser } },
  },
);
