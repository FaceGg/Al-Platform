import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import { LangProvider } from "./i18n";
import { ThemeProvider } from "./stores/themeContext";
import { disableBrowserFormAutocomplete } from "./utils/formAutocomplete";
import "./styles/global.css";
import "./styles/v2-shell.css";

// 平台级关闭浏览器输入历史下拉（任务名称等单行文本框不再弹以往记录）。
disableBrowserFormAutocomplete();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <LangProvider>
      <ThemeProvider>
        <App />
      </ThemeProvider>
    </LangProvider>
  </React.StrictMode>
);