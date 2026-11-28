import { createBrowserRouter } from "react-router";
import { Root } from "./Root";
import { Home } from "./pages/Home";
import { Module1 } from "./pages/Module1";
import { Module2 } from "./pages/Module2";
import { Module3 } from "./pages/Module3";
import { Module4 } from "./pages/Module4";
import { Module5 } from "./pages/Module5";

export const router = createBrowserRouter([
  {
    path: "/",
    Component: Root,
    children: [
      { index: true, Component: Home },
      { path: "module1", Component: Module1 },
      { path: "module2", Component: Module2 },
      { path: "module3", Component: Module3 },
      { path: "module4", Component: Module4 },
      { path: "module5", Component: Module5 },
    ],
  },
]);
