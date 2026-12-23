import { createApp, defineAsyncComponent } from "vue";
import {
  ElAlert,
  ElButton,
  ElCheckbox,
  ElCollapse,
  ElCollapseItem,
  ElDialog,
  ElDrawer,
  ElEmpty,
  ElIcon,
  ElInput,
  ElInputNumber,
  ElLoading,
  ElMessage,
  ElOption,
  ElProgress,
  ElSelect,
  ElTabPane,
  ElTable,
  ElTableColumn,
  ElTabs,
  ElTag,
} from "element-plus";
import "element-plus/dist/index.css";
import App from "./App.vue";
const app = createApp(App);
for (const component of [
  ElAlert,
  ElButton,
  ElCheckbox,
  ElCollapse,
  ElCollapseItem,
  ElDialog,
  ElDrawer,
  ElEmpty,
  ElIcon,
  ElInput,
  ElInputNumber,
  ElOption,
  ElProgress,
  ElSelect,
  ElTabPane,
  ElTable,
  ElTableColumn,
  ElTabs,
  ElTag,
])
  app.use(component);
app.use(ElLoading);
app.component(
  "ElDatePicker",
  defineAsyncComponent(() =>
    import("element-plus/es/components/date-picker/index").then(
      (x) => x.ElDatePicker,
    ),
  ),
);
app.config.errorHandler = (e: any) => ElMessage.error(e.message || "操作失败");
app.mount("#app");
