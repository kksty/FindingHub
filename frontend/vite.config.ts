import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
export default defineConfig({
  plugins: [vue()],
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            {
              name: "vue-runtime",
              test: /node_modules[\\/](@vue|vue)[\\/]/,
              priority: 20,
            },
            {
              name: "tables",
              test: /element-plus[\\/]es[\\/]components[\\/]table/,
              priority: 15,
            },
            {
              name: "controls",
              test: /element-plus[\\/]es[\\/]components[\\/](select|input|checkbox|tabs|button|dialog|drawer|tooltip|popper|overlay)/,
              priority: 10,
            },
          ],
        },
      },
    },
  },
});
