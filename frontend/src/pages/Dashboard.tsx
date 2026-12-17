import { Link, useSearchParams } from "react-router-dom";
import { useLayoutEffect, useRef } from "react";
import { Spatial } from "../graphics/spatial";
import { VashaAnalysis } from "../graphics/analysis";
import { Icon } from "../components/Common";
import { useLanguage } from "../hooks/useLanguage";
const tabs: Record<string, [string, string]> = {
  overview: ["Tổng quan", "Phân tích hoạt động giao nhận"],
  trends: ["Thời gian", "Khối lượng giao nhận theo thời gian"],
  regions: ["Khu vực", "So sánh giữa các khu vực"],
  operations: ["Chi tiết vận hành", "Chi tiết vận hành"],
  quality: ["Chất lượng dịch vụ", "Chất lượng dịch vụ"],
};
function Module({ section }: { section: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const node = ref.current!;
    Spatial.moduleView(node, section);
    return () => node.replaceChildren();
  }, [section]);
  return <div ref={ref} style={{ display: "contents" }} />;
}
export function Map3D() {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const controller = new AbortController();
    const main = ref.current!;
    void Spatial.open({ main, signal: controller.signal });
    return () => {
      controller.abort();
      main.replaceChildren();
    };
  }, []);
  return <div style={{ display: "contents" }} ref={ref} />;
}
// Existing Canvas renderer accepts aggregated reports once a REST adapter is provided.
type ReportProvider = (filters: Record<string, unknown>) => Promise<unknown>;
function ReportCharts({ report }: { report: ReportProvider }) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    VashaAnalysis.render(ref.current, { preserveSection: true, report });
    return () => VashaAnalysis.close();
  }, [report]);
  return <div ref={ref} style={{ display: "contents" }} />;
}
export default function Dashboard({ report }: { report?: ReportProvider }) {
  const [params] = useSearchParams();
  const language = useLanguage();
  const id = params.get("section") || "overview";
  const module = Object.hasOwn(Spatial.sections, id);
  const section = module || Object.hasOwn(tabs, id) ? id : "overview";
  function target(next: string) {
    const search = new URLSearchParams(params);
    search.set("view", "analysis");
    if (next === "overview") search.delete("section");
    else search.set("section", next);
    return "?" + search;
  }
  if (report) return <ReportCharts report={report} />;
  return (
    <div
      className={
        "analysis-view" +
        (section === "overview" ? "" : " analysis-detail-view")
      }
    >
      <nav className="vx-tabs sp-modules">
        {Object.entries({ overview: "Vận hành", ...Spatial.sections }).map(
          ([key, label]) => (
            <Link
              key={key}
              to={target(key)}
              aria-current={
                key === (module ? section : "overview") ? "page" : undefined
              }
            >
              <Icon name={key} />
              {label}
            </Link>
          ),
        )}
      </nav>
      {module ? (
        <Module section={section} />
      ) : (
        <>
          <header className="analysis-heading">
            <h1>{tabs[section][1]}</h1>
          </header>
          <nav className="vx-tabs" aria-label="Phân tích hoạt động giao nhận">
            {Object.entries(tabs).map(([key, [label]]) => (
              <Link
                key={key}
                to={target(key)}
                aria-current={key === section ? "page" : undefined}
              >
                {label}
              </Link>
            ))}
          </nav>
          <p role="status" className="analysis-empty">
            {language === "en"
              ? "No data source connected."
              : "Chưa kết nối nguồn dữ liệu."}
          </p>
        </>
      )}
    </div>
  );
}
