import { defineConfig } from "vite";
import { navigation } from "./ui/navigation";

export default defineConfig({
  plugins: [
    {
      name: "obo-navigation",
      generateBundle() {
        this.emitFile({
          type: "asset",
          fileName: "navigation.json",
          source: JSON.stringify(navigation),
        });
      },
    },
  ],
  build: {
    target: "es2020",
    outDir: "obo/assets",
    emptyOutDir: true,
    lib: {
      entry: "ui/main.tsx",
      name: "Obo",
      formats: ["iife"],
      fileName: () => "app.js",
      cssFileName: "style",
    },
    cssCodeSplit: false,
  },
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
});
