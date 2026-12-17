import { createRoot } from "react-dom/client";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { lazy, Suspense, useLayoutEffect, type ReactNode } from "react";
import { initializePreferences } from "./utils/preferences";
import { initializeMascot } from "./utils/mascot";
import { accounts } from "./services/accounts";
const Home = lazy(() => import("./pages/Home"));
const Login = lazy(() => import("./pages/Login"));
const Workspace = lazy(() => import("./pages/Workspace"));
const Terms = lazy(() => import("./pages/Terms"));
const Privacy = lazy(() => import("./pages/Privacy"));
const Storage = lazy(() => import("./pages/Storage"));

function Page({
  children,
  policy = false,
}: {
  children: ReactNode;
  policy?: boolean;
}) {
  useLayoutEffect(() => {
    if (policy) {
      document.body.className = "policy";
      document.body.id = "dau-trang";
      void import("./utils/policy");
    }
    initializePreferences();
    initializeMascot();
    if (location.hash)
      document.getElementById(location.hash.slice(1))?.scrollIntoView();
  }, [policy]);
  return children;
}
const path = location.pathname;
const aliases: Record<string, string> = {
  "/login": "/login.html",
  "/workspace": "/vasha-user.html",
  "/density": "/vasha-user.html?view=map",
  "/admin/accounts": "/vasha-admin.html?view=accounts",
  "/vasha-home/index.html": "/",
};
const dashboard =
  /^\/dashboard(?:\/(trends|regions|operations|quality))?$/.exec(path);
if (dashboard) {
  const search = new URLSearchParams(location.search);
  search.set("view", "analysis");
  if (dashboard[1]) search.set("section", dashboard[1]);
  history.replaceState(null, "", "/vasha-user.html?" + search + location.hash);
} else if (Object.hasOwn(aliases, path)) {
  const url = new URL(aliases[path], location.origin);
  new URLSearchParams(location.search).forEach((value, key) => {
    if (!url.searchParams.has(key)) url.searchParams.set(key, value);
  });
  history.replaceState(null, "", url.pathname + url.search + location.hash);
}
if (location.pathname === "/login.html")
  document.documentElement.dataset.displayDock = "off";
function PrivatePage() {
  const user = accounts.current();
  if (!user || user.change) {
    location.replace(user ? "/login.html?change=1" : "/login.html");
    return null;
  }
  const expected =
    user.role === "ADMIN" ? "/vasha-admin.html" : "/vasha-user.html";
  if (location.pathname !== expected) {
    location.replace(expected + location.search + location.hash);
    return null;
  }
  return (
    <Page>
      <Workspace user={user} />
    </Page>
  );
}
createRoot(document.getElementById("root")!).render(
  <BrowserRouter>
    <Suspense fallback={null}>
      <Routes>
        <Route
          path="/"
          element={
            <Page>
              <Home />
            </Page>
          }
        />
        <Route
          path="/login.html"
          element={
            <Page>
              <Login />
            </Page>
          }
        />
        <Route path="/vasha-admin.html" element={<PrivatePage />} />
        <Route path="/vasha-user.html" element={<PrivatePage />} />
        <Route
          path="/dieu-khoan.html"
          element={
            <Page policy>
              <Terms />
            </Page>
          }
        />
        <Route
          path="/quyen-rieng-tu.html"
          element={
            <Page policy>
              <Privacy />
            </Page>
          }
        />
        <Route
          path="/luu-tru.html"
          element={
            <Page policy>
              <Storage />
            </Page>
          }
        />
        <Route path="*" element={<a href="/">Về trang chủ</a>} />
      </Routes>
    </Suspense>
  </BrowserRouter>,
);
